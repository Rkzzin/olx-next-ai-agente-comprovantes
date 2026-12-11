"""XML receipts, layouts v1 (<pagamento>) and v2 (<Registro>), sometimes in the same file.

D3: bytes are decoded as UTF-8 regardless of the declared encoding (5 files lie about it).
D1: on a syntax error, fall back to reading record by record (one <pagamento>/<Registro> block at a
time), so an unclosed tag loses at most its own record instead of the 1.422 the lxml recover loses.
A bare "&" is escaped (representation, counted only). A record whose own block is still broken
(unclosed tag, truncated file) is read with lxml recover and carries Flag.XML_RECOVERED; a block
without a protocol is a Discard.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from lxml import etree

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Discard, Flag, RawReceipt, SourceRef

_DECLARATION = re.compile(r"^\s*<\?xml[^>]*\?>")
_DECLARED_ENCODING = re.compile(rb"encoding=[\"']([^\"']+)[\"']")
_RECORD_START = re.compile(r"<pagamento\b|<Registro\b")
_BARE_AMP = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")
_ROOT_CLOSE_TAIL = re.compile(r"\s*</\w+>\s*$")


def _text(el, path: str) -> str | None:
    found = el.find(path)
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def _account(el, tag: str, keys: tuple[str, str, str]) -> str | None:
    found = el.find(f".//{tag}")
    if found is None:
        return None
    parts = [found.get(k, "").strip() for k in keys]
    return "/".join(parts) if any(parts) else None


def _record(el, file: str, line: int, flags: frozenset[Flag]) -> RawReceipt | None:
    source = SourceRef(file=file, line=line)
    if el.tag == "pagamento":
        return RawReceipt(
            layout="xml_v1", source=source,
            protocol=_text(el, ".//protocolo"), date=_text(el, ".//dataPagamento"),
            amount=_text(el, ".//valor"), payee_name=_text(el, ".//favorecido/nome"),
            cnpj=_text(el, ".//favorecido/cnpj"), cost_center=_text(el, ".//centroCusto"),
            payment_method=_text(el, ".//tipo"),
            account=_account(el, "contaDestino", ("banco", "agencia", "conta")),
            barcode=_text(el, ".//codigoBarras"),
            via="2" if el.find(".//segundaVia") is not None else "1",
            flags=flags,
        )
    if el.tag == "Registro":
        fav = el.find(".//Fav")
        name = cnpj = None
        if fav is not None:
            name = fav.get("nome") or (fav.text or "").strip() or _text(fav, "nome")
            cnpj = fav.get("cnpj") or _text(fav, "cnpj")
        return RawReceipt(
            layout="xml_v2", source=source,
            protocol=el.get("protocolo"), date=el.get("data"), amount=el.get("vlr"),
            payee_name=name or None, cnpj=cnpj, cost_center=_text(el, ".//CC"),
            payment_method=el.get("forma"), account=_account(el, "Conta", ("b", "a", "c")),
            barcode=_text(el, ".//CodBarras"), via=el.get("via") or "1", flags=flags,
        )
    return None


def read_xml_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    raw = path.read_bytes()
    file = path.name
    declared = _DECLARED_ENCODING.search(raw[:200])
    wrong_decl = bool(declared) and declared.group(1).decode().lower().replace("_", "-") not in ("utf-8", "utf8")
    text = raw.decode("utf-8", errors="replace")
    body = _DECLARATION.sub("", text, count=1)  # keeps the newline, so line numbers stay right
    try:
        root = etree.fromstring(body.encode("utf-8"))
        records = (_record(el, file, el.sourceline, frozenset()) for el in root if isinstance(el.tag, str))
        per_record = False
    except etree.XMLSyntaxError:
        log.note(Flag.XML_RECOVERED, SourceRef(file=file), "arquivo_malformado")
        records = _recover_records(text, file, log)
        per_record = True
    for rec in records:
        if rec is None:
            continue
        if wrong_decl:
            log.note(Flag.XML_WRONG_ENCODING_DECL, rec.source)
        # "recuperados": read by the per-record fallback, i.e. lost to a whole-document parser
        log.read(rec.source, recovered=per_record)
        yield rec


def _recover_records(raw: str, file: str, log: QualityLog) -> Iterator[RawReceipt]:
    """Per-record tolerant parse used only when the whole document does not parse."""
    starts = [m.start() for m in _RECORD_START.finditer(raw)]
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(raw)
        block = raw[start:end]
        close = "</pagamento>" if block.startswith("<pagamento") else "</Registro>"
        k = block.rfind(close)
        complete = k >= 0
        block = block[: k + len(close)] if complete else _ROOT_CLOSE_TAIL.sub("", block)
        source = SourceRef(file=file, line=raw.count("\n", 0, start) + 1)

        escaped = _BARE_AMP.sub("&amp;", block)
        if escaped != block:
            log.note(Flag.XML_RECOVERED, source, "e_comercial_sem_escape")
        try:
            el = etree.fromstring(escaped.encode("utf-8"))
            flags: frozenset[Flag] = frozenset()
        except etree.XMLSyntaxError:
            el = etree.fromstring(escaped.encode("utf-8"), etree.XMLParser(recover=True))
            flags = frozenset({Flag.XML_RECOVERED})
        rec = _record(el, file, source.line, flags) if el is not None else None
        if rec is None or (flags and not rec.protocol):
            # broken beyond the protocol: nothing identifies it. A well-formed record that simply has
            # no protocol goes on, and cleaning discards it as D9 like in any other source.
            log.discard(Discard(source=source, flag=Flag.XML_RECOVERED), "registro_truncado_sem_protocolo")
            continue
        if flags:
            log.note(Flag.XML_RECOVERED, source, "tag_nao_fechada" if complete else "registro_truncado")
        yield rec
