"""Decisions that changed against the last committed predicoes.csv (`git show HEAD:outputs/predicoes.csv`)."""
from __future__ import annotations

from pathlib import Path


def diff_against_head(predictions: Path) -> dict[tuple[str, str], list[str]]:
    """(old action, new action) -> ids. Empty when there is no committed version yet."""
    raise NotImplementedError
