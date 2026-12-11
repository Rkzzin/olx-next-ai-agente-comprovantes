"""Counts and examples of every defect met while reading and cleaning, for the quality report."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from receipt_agent.models import Discard, Flag, SourceRef

MAX_EXAMPLES = 3


@dataclass
class QualityLog:
    """Mutable on purpose: one instance is threaded through ingest and cleaning.
    Examples keep only file and line, never field values (AGENTS.md: no base data in docs).

    counts     Flag -> occurrences (flagged on the record or only counted)
    details    (Flag, detail) -> occurrences, e.g. (D10, "ausente"), (D13, "letra_O")
    files      (file, kind) -> records; kind in {"lidos", "recuperados", "descartados"}
    date_swap  impossible dates that would be valid with day and month swapped (listed, never swapped)
    """

    counts: Counter = field(default_factory=Counter)
    examples: dict = field(default_factory=dict)  # Flag -> list[SourceRef], up to MAX_EXAMPLES
    discards: list[Discard] = field(default_factory=list)
    details: Counter = field(default_factory=Counter)
    files: Counter = field(default_factory=Counter)
    date_swap: list[SourceRef] = field(default_factory=list)

    def note(self, flag: Flag, source: SourceRef, detail: str | None = None) -> None:
        self.counts[flag] += 1
        if detail:
            self.details[(flag, detail)] += 1
        seen = self.examples.setdefault(flag, [])
        if len(seen) < MAX_EXAMPLES:
            seen.append(source)

    def discard(self, item: Discard, detail: str | None = None) -> None:
        self.discards.append(item)
        self.files[(item.source.file, "descartados")] += 1
        self.note(item.flag, item.source, detail or "descartado")

    def read(self, source: SourceRef, recovered: bool = False) -> None:
        """One record left the reader (recovered = read by the per-record XML fallback)."""
        self.files[(source.file, "lidos")] += 1
        if recovered:
            self.files[(source.file, "recuperados")] += 1
