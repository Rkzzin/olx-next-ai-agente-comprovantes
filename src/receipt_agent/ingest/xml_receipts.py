"""XML receipts, layouts v1 (<pagamento>) and v2 (<Registro>), sometimes in the same file.

D3: bytes are decoded as UTF-8 regardless of the declared encoding (5 files lie about it).
D1: on a syntax error, fall back to reading record by record (one <pagamento>/<Registro> block at a
time), so an unclosed tag loses at most its own record instead of the 1.422 the lxml recover loses.
Each record read this way carries Flag.XML_RECOVERED.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import RawReceipt


def read_xml_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    raise NotImplementedError


def _recover_records(raw: str, file: str, log: QualityLog) -> Iterator[RawReceipt]:
    """Per-record tolerant parse used only when the whole document does not parse."""
    raise NotImplementedError
