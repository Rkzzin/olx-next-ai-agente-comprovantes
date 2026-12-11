"""Counts and examples of every defect met while reading and cleaning, for the quality report."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from receipt_agent.models import Discard, Flag, SourceRef


@dataclass
class QualityLog:
    """Mutable on purpose: one instance is threaded through ingest and cleaning.
    Examples keep only file and line, never field values (AGENTS.md: no base data in docs)."""

    counts: Counter = field(default_factory=Counter)  # Flag -> occurrences
    examples: dict = field(default_factory=dict)  # Flag -> list[SourceRef], up to 3
    discards: list[Discard] = field(default_factory=list)

    def note(self, flag: Flag, source: SourceRef) -> None:
        raise NotImplementedError

    def discard(self, item: Discard) -> None:
        raise NotImplementedError
