"""Entry point for all receipt sources."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.txt_receipts import read_txt_file
from receipt_agent.ingest.xlsx_receipts import read_xlsx_file
from receipt_agent.ingest.xml_receipts import read_xml_file
from receipt_agent.models import RawReceipt

SOURCES = (("xml", "*.xml", read_xml_file), ("txt", "*.txt", read_txt_file), ("excel", "*.xlsx", read_xlsx_file))


def read_all_receipts(base: Path, log: QualityLog) -> list[RawReceipt]:
    """comprovantes/xml, comprovantes/txt and comprovantes/excel, files in sorted order (deterministic).
    This order is also the tie-break between identical copies of a protocol (payments.group_payments)."""
    records: list[RawReceipt] = []
    for folder, pattern, reader in SOURCES:
        for path in sorted((base / "comprovantes" / folder).glob(pattern)):
            records.extend(reader(path, log))
    return records
