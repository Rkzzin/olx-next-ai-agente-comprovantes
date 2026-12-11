"""TXT receipts: ';' with header, '|' without header, fixed width (103 chars). Layout is detected per line.

D2: UTF-8 first, cp1252 on failure. D4: ';' line with a glued pair of fields, split only when
unambiguous, else Discard. D5: '||' extra empty field removed. D6: fixed width shorter than 103
without a full protocol -> Discard. D7: TOTAL lines -> Discard.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import RawReceipt


def read_txt_file(path: Path, log: QualityLog) -> Iterator[RawReceipt]:
    raise NotImplementedError


def parse_line(line: str, file: str, lineno: int, log: QualityLog) -> RawReceipt | None:
    """One line -> record, or None for header, blank and discarded lines."""
    raise NotImplementedError
