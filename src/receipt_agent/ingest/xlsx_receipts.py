"""Excel receipts: every sheet, header found in rows 1-15 by aliases (D8), TOTAL rows discarded (D7).

Header names, order and row vary per file and sheet (17 variants seen); sheets whose title ends in "'"
are continuations and are read like any other. A sheet without a recognizable header (the "aux"
lookup sheets) is skipped and counted, but only if no cell looks like a protocol: a sheet with protocols
and an unknown header stops the run (UnrecognisedHeaderError), because skipping it would drop its records
almost silently. Cell values are passed on as read (datetime, Excel serial,
float, string): cleaning interprets them.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import re

import openpyxl

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Discard, Flag, RawReceipt, SourceRef

HEADER_ALIASES: dict[str, frozenset[str]] = {  # field -> accepted header spellings (17 variants seen)
    "protocolo": frozenset({"protocolo", "id", "id pagamento", "nº protocolo", "n protocolo", "cod. pagamento"}),
    "data": frozenset({"data", "data_pgto", "dt. pagamento", "data pagamento", "dt pagamento", "data do pagamento"}),
    "valor": frozenset({"valor", "valor (r$)", "vlr", "valor pago"}),
    "favorecido": frozenset({"favorecido", "razao_social", "fornecedor", "beneficiário", "beneficiario",
                             "razão social"}),
    "cnpj": frozenset({"cnpj", "cnpj/cpf", "documento"}),
    "centro_custo": frozenset({"centro de custo", "c. custo", "cc", "centro custo", "centro_custo"}),
    "forma": frozenset({"forma", "meio de pagamento", "tipo", "forma de pagamento"}),
    "conta_destino": frozenset({"conta destino", "dados bancários", "dados bancarios", "destino",
                                "conta de destino", "conta_destino"}),
    "via": frozenset({"via", "emissão", "emissao"}),
}
_ALIAS = {alias: name for name, aliases in HEADER_ALIASES.items() for alias in aliases}
HEADER_SEARCH_ROWS = 15
HEADER_MIN_FIELDS = 7
_PROTOCOL_LIKE = re.compile(r"PAG-?\d{4}-?\d{6}")


class UnrecognisedHeaderError(ValueError):
    """A sheet holds protocol-like cells but no header row matches HEADER_ALIASES."""


def _has_protocols(rows: list[tuple]) -> bool:
    return any(isinstance(c, str) and _PROTOCOL_LIKE.search(c) for row in rows for c in row)


def _find_header(rows: list[tuple]) -> tuple[int, dict[str, int]] | None:
    for i, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        cols: dict[str, int] = {}
        for j, cell in enumerate(row):
            name = _ALIAS.get(str(cell).strip().lower()) if cell is not None else None
            if name and name not in cols:
                cols[name] = j
        if len(cols) >= HEADER_MIN_FIELDS:
            return i, cols
    return None


def _str(value) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _is_total(row: tuple) -> bool:
    return any(isinstance(c, str) and c.strip().upper() == "TOTAL" for c in row)


def read_xlsx_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            found = _find_header(rows)
            if found is None:
                if _has_protocols(rows):
                    raise UnrecognisedHeaderError(
                        f"{path.name}, aba {ws.title!r}: cabeçalho não reconhecido numa aba com protocolos; "
                        "adicione o sinônimo da coluna em HEADER_ALIASES (ingest/xlsx_receipts.py) e um teste")
                log.note(Flag.XLSX_HEADER_VARIANT, SourceRef(file=path.name, sheet=ws.title), "aba_sem_cabecalho")
                continue
            header_idx, cols = found
            log.note(Flag.XLSX_HEADER_VARIANT, SourceRef(file=path.name, sheet=ws.title, line=header_idx + 1),
                     f"cabecalho_linha_{header_idx + 1}")
            for i in range(header_idx + 1, len(rows)):
                row = rows[i]
                source = SourceRef(file=path.name, sheet=ws.title, line=i + 1)
                if row is None or all(c is None or str(c).strip() == "" for c in row):
                    log.note(Flag.XLSX_HEADER_VARIANT, source, "linha_em_branco")
                    continue
                if _is_total(row):
                    log.discard(Discard(source=source, flag=Flag.TOTAL_LINE))
                    continue

                def get(name: str):
                    j = cols.get(name)
                    return row[j] if j is not None and j < len(row) else None

                account = _str(get("conta_destino"))
                barcode = None
                if account and account.upper().startswith("BOL:"):
                    account, barcode = None, account[4:].strip() or None
                amount = get("valor")
                date = get("data")
                rec = RawReceipt(
                    layout="xlsx", source=source, protocol=_str(get("protocolo")),
                    date=date.strip() or None if isinstance(date, str) else date,
                    amount=amount.strip() or None if isinstance(amount, str) else amount,
                    payee_name=_str(get("favorecido")), cnpj=_str(get("cnpj")),
                    cost_center=_str(get("centro_custo")), payment_method=_str(get("forma")),
                    account=account, barcode=barcode, via=_str(get("via")),
                )
                log.read(source)
                yield rec
    finally:
        wb.close()
