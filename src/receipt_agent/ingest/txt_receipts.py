"""TXT receipts: ';' with header, '|' without header, fixed width (103 chars). Layout is detected per line.

D2: UTF-8 first, cp1252 on failure. D4: ';' line with a glued pair of fields, split only when
unambiguous, else Discard. D5: '||' extra empty field removed when only one removal fits the layout.
D6: fixed width shorter than 103 without a full protocol -> Discard. D7: TOTAL lines -> Discard.
D4 and D5 are representation fixes ("Política de defeitos de dados"): counted, no flag on the record.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Discard, Flag, RawReceipt, SourceRef

SEMI_FIELDS = ("protocolo", "data", "valor", "favorecido", "cnpj", "centro_custo", "forma", "conta_destino", "via")
PIPE_FIELDS = ("data", "favorecido", "cnpj", "valor", "forma", "centro_custo", "protocolo", "via", "conta_destino")
FIXED_WIDTH = 103
# (start, end) per field, from dicionario_layouts.md
FIXED_SLICES = {"data": (0, 8), "valor": (8, 21), "cnpj": (21, 35), "favorecido": (35, 75),
                "centro_custo": (75, 85), "protocolo": (85, 99), "forma": (99, 102), "via": (102, 103)}

# Shape of each field as it appears in the files (format only, never content). Used to decide where
# a missing delimiter was: a split is accepted only when exactly one position gives a valid row.
_SHAPES = {
    "protocolo": r"(PAG-?\d{4}-?\d{6})?",
    "data": r"(\d{1,2}/\d{1,2}/(\d{4}|\d{2})|\d{4}-\d{2}-\d{2}|\d{1,2}-[^\W\d_]{3}-\d{4}|\d{8})?",
    "valor": r"((R\$ ?)?-?(\d{1,3}(\.\d{3})+|\d+)([,.]\d{1,2})?)?",
    "favorecido": r"[^\W\d_][^\d]*",  # names carry no digits; a digit means a glued neighbour
    "cnpj": r"([\dO]{2}\.?[\dO]{3}\.?[\dO]{3}/? ?[\dO]{4}-?[\dO]{0,2}|[\dO]{11,15})?",
    "centro_custo": r"((CC|cc)?-?[A-Za-z]{2,3}-?\d{0,2})?",
    "forma": r"[^\d]*",
    "conta_destino": r"(\d{3}/\d{4}/[\d-]+|BOL:\d+)?",
    "via": r"([12](\S* via)?)?",
}
_SHAPE_RE = {k: re.compile(v) for k, v in _SHAPES.items()}
_PROTOCOL_ANYWHERE = re.compile(r"PAG-?\d{4}-?\d{6}")
_FIXED_START = re.compile(r"^(\d{8}| {8})[-\d ]")


def _valid_row(parts: list[str], fields: tuple[str, ...]) -> bool:
    return len(parts) == len(fields) and all(_SHAPE_RE[f].fullmatch(p.strip()) for p, f in zip(parts, fields))


def _split_glued(parts: list[str], fields: tuple[str, ...]) -> list[list[str]]:
    """All distinct rows obtained by splitting one part in two (one missing delimiter)."""
    found: dict[tuple[str, ...], list[str]] = {}
    for i, part in enumerate(parts):
        for k in range(1, len(part)):
            row = parts[:i] + [part[:k], part[k:]] + parts[i + 1:]
            if _valid_row(row, fields):
                found.setdefault(tuple(p.strip() for p in row), row)
    return list(found.values())


def _drop_extra_empty(parts: list[str], fields: tuple[str, ...]) -> list[list[str]]:
    """All distinct rows obtained by removing one empty part (one extra delimiter)."""
    found: dict[tuple[str, ...], list[str]] = {}
    for i, part in enumerate(parts):
        if part.strip() == "":
            row = parts[:i] + parts[i + 1:]
            if _valid_row(row, fields):
                found.setdefault(tuple(p.strip() for p in row), row)
    return list(found.values())


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _from_fields(values: dict[str, str], layout, source: SourceRef) -> RawReceipt:
    account = _clean(values.get("conta_destino"))
    barcode = None
    if account and account.upper().startswith("BOL:"):
        account, barcode = None, account[4:].strip() or None
    return RawReceipt(
        layout=layout, source=source, protocol=_clean(values.get("protocolo")), date=_clean(values.get("data")),
        amount=_clean(values.get("valor")), payee_name=_clean(values.get("favorecido")),
        cnpj=_clean(values.get("cnpj")), cost_center=_clean(values.get("centro_custo")),
        payment_method=_clean(values.get("forma")), account=account, barcode=barcode,
        via=_clean(values.get("via")),
    )


def read_txt_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    raw = path.read_bytes()
    try:
        text, cp1252 = raw.decode("utf-8"), False
    except UnicodeDecodeError:
        text, cp1252 = raw.decode("cp1252", errors="replace"), True
    text = text.removeprefix("\ufeff")
    for lineno, line in enumerate(text.split("\n"), start=1):
        rec = parse_line(line, path.name, lineno, log)
        if rec is None:
            continue
        if cp1252:
            log.note(Flag.TXT_CP1252, rec.source, "registro_em_txt_cp1252")
        log.read(rec.source)
        yield rec


def parse_line(line: str, file: str, lineno: int, log: QualityLog) -> RawReceipt | None:
    """One line -> record, or None for header, blank and discarded lines."""
    s = line.rstrip("\r\n")
    if not s.strip():
        return None
    source = SourceRef(file=file, line=lineno)
    if s.strip().lower().startswith("protocolo;"):
        return None
    if "TOTAL" in s.upper() and not _PROTOCOL_ANYWHERE.search(s):
        log.discard(Discard(source=source, flag=Flag.TOTAL_LINE))
        return None
    if ";" in s:
        return _delimited(s.split(";"), SEMI_FIELDS, "txt_semi", source, log)
    if "|" in s:
        return _delimited(s.split("|"), PIPE_FIELDS, "txt_pipe", source, log)
    if _FIXED_START.match(s):
        return _fixed(s, source, log)
    log.discard(Discard(source=source, flag=Flag.PROTOCOL_MALFORMED), "linha_nao_reconhecida")
    return None


def _delimited(parts, fields, layout, source, log) -> RawReceipt | None:
    n = len(fields)
    if len(parts) == n:
        return _from_fields(dict(zip(fields, parts)), layout, source)
    if len(parts) == n - 1:
        flag, rows = Flag.TXT_FIELDS_GLUED, _split_glued(parts, fields)
        ok_detail = "separado"
    elif len(parts) == n + 1:
        flag, rows = Flag.TXT_EXTRA_EMPTY_FIELD, _drop_extra_empty(parts, fields)
        ok_detail = "removido"
    else:
        flag = Flag.TXT_FIELDS_GLUED if len(parts) < n else Flag.TXT_EXTRA_EMPTY_FIELD
        rows = []
        ok_detail = ""
    if len(rows) == 1:
        log.note(flag, source, ok_detail)
        return _from_fields(dict(zip(fields, rows[0])), layout, source)
    if len(rows) > 1:
        # Several splits fit. If they disagree only on one adjacent pair of fields (e.g. "22/07/20" +
        # "263.259,25" vs "22/07/2026" + "3.259,25"), the rest of the row is certain: keep the record
        # with that pair empty and flagged, instead of choosing a split (that would be a guess).
        unsure = sorted({i for i in range(n) if len({r[i].strip() for r in rows}) > 1})
        if len(unsure) == 2 and unsure[1] == unsure[0] + 1:
            values = dict(zip(fields, rows[0]))
            for i in unsure:
                values[fields[i]] = ""
            log.note(flag, source, "ambiguo_par_esvaziado")
            rec = _from_fields(values, layout, source)
            return replace(rec, flags=rec.flags | {flag})
    log.discard(Discard(source=source, flag=flag), "ambiguo_descartado")
    return None


def _fixed(s: str, source: SourceRef, log: QualityLog) -> RawReceipt | None:
    values = {f: s[a:b] for f, (a, b) in FIXED_SLICES.items()}
    if len(s) < FIXED_WIDTH and not re.fullmatch(r"PAG-?\d{4}-?\d{6}", values["protocolo"].strip()):
        log.discard(Discard(source=source, flag=Flag.FIXED_WIDTH_TRUNCATED))
        return None
    if len(s) != FIXED_WIDTH:
        log.note(Flag.FIXED_WIDTH_TRUNCATED, source, f"largura_{'menor' if len(s) < FIXED_WIDTH else 'maior'}_mantida")
    return _from_fields(values, "txt_fixed", source)
