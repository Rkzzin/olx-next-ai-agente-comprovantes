"""Score the 200 training rows against respostas_treino.csv."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TrainingScore:
    action_hits: int  # what the grader scores
    complete_hits: int  # action + protocol + file + list
    total: int
    grave: int  # enviar when the key is not enviar, or enviar of another protocol
    by_class: dict[str, list[str]]  # grave / contrato / seguro / outro -> ids
    confusion: dict[tuple[str, str], int]
    action_hits_without_divergences: int


def score_training(predictions: Path, key: Path, divergences: Path) -> TrainingScore:
    raise NotImplementedError
