"""RawReceipt -> Receipt, adding the flags a reader of the clean base must know."""
from __future__ import annotations

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import RawReceipt, Receipt, Registry


def clean_receipt(raw: RawReceipt, registry: Registry, log: QualityLog) -> Receipt | None:
    """None (and a Discard in the log) only when there is no valid protocol."""
    raise NotImplementedError
