"""Excel receipts: every sheet, header found in rows 1-15 by aliases (D8), TOTAL rows discarded (D7)."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import RawReceipt

HEADER_ALIASES: dict[str, frozenset[str]] = {}  # field -> accepted header spellings (17 variants seen)


def read_xlsx_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    raise NotImplementedError
