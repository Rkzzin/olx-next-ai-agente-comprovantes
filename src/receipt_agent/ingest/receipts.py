"""Entry point for all receipt sources."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import RawReceipt


def read_all_receipts(base: Path, log: QualityLog) -> list[RawReceipt]:
    """comprovantes/xml, comprovantes/txt and comprovantes/excel, files in sorted order (deterministic)."""
    raise NotImplementedError
