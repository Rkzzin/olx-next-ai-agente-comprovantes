"""Validate predicoes.csv / predicoes_treino.csv against the contract."""
from __future__ import annotations

from pathlib import Path


def validate_file(path: Path, expected_ids: set[str]) -> list[str]:
    """Violations: column order, acao enum, protocolo/arquivo shape per action, ids (7.800 without
    the training ids), UTF-8 without BOM, CRLF, one-line reply with up to 5 sentences."""
    raise NotImplementedError
