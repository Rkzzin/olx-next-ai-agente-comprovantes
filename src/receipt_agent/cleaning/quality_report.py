"""Generate docs/relatorio_qualidade.md from the QualityLog: one table row per defect
(code, description, count, treatment, example file:line) and recovered/discarded per file."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog


def render_quality_report(log: QualityLog, totals: dict[str, int]) -> str:
    raise NotImplementedError


def write_quality_report(log: QualityLog, totals: dict[str, int], path: Path) -> None:
    raise NotImplementedError
