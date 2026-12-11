"""Score the 200 training rows against respostas_treino.csv (ticket "Harness de avaliação e critério de aceite").

Classes of a miss (only `grave` must be 0):
  grave     predicted enviar when the key is not enviar, or enviar of another protocol
  contrato  right action, but another file for the same protocol or another list of candidates
  seguro    escalar / pedir_informacao when the key is enviar
  outro     pedir_informacao <-> escalar
  ausente   the key id has no predicted row
"""
from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from receipt_agent.evaluation.contract import read_rows

CLASSES = ("grave", "contrato", "seguro", "outro", "ausente")
DIVERGENCE_COLUMNS = ("id_pedido", "gabarito", "nosso", "motivo")


@dataclass(frozen=True)
class TrainingScore:
    action_hits: int  # what the grader scores
    complete_hits: int  # action + protocol + file + list
    total: int
    grave: int  # enviar when the key is not enviar, or enviar of another protocol
    by_class: dict[str, list[str]]  # grave / contrato / seguro / outro / ausente -> ids
    confusion: dict[tuple[str, str], int]  # (key action, predicted action) -> count
    action_hits_without_divergences: int
    complete_hits_without_divergences: int = 0
    total_without_divergences: int = 0
    divergences: tuple[str, ...] = ()  # ids listed in docs/divergencias.csv


def classify(key: dict[str, str], pred: dict[str, str] | None) -> str | None:
    """None when the row is a complete hit, else its class."""
    if pred is None:
        return "ausente"
    ka, pa = key["acao"], pred["acao"]
    if pa == "enviar" and (ka != "enviar" or pred["protocolo"] != key["protocolo"]):
        return "grave"
    if ka == pa:
        same = (pred["protocolo"], pred["arquivo"]) == (key["protocolo"], key["arquivo"])
        return None if same else "contrato"
    if ka == "enviar":
        return "seguro"
    return "outro"


def read_divergences(path: Path) -> dict[str, dict[str, str]]:
    """docs/divergencias.csv: id_pedido, gabarito, nosso, motivo. Missing file = no divergences."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if rows and tuple(rows[0]) != DIVERGENCE_COLUMNS:
        raise ValueError(f"{path}: colunas {list(rows[0])} diferem de {list(DIVERGENCE_COLUMNS)}")
    return {r["id_pedido"]: r for r in rows}


def score_training(predictions: Path, key: Path, divergences: Path) -> TrainingScore:
    preds = {r["id_pedido"]: r for r in read_rows(predictions)}
    keys = read_rows(key)
    diverging = read_divergences(divergences)

    by_class: dict[str, list[str]] = {c: [] for c in CLASSES}
    confusion: Counter = Counter()
    action_hits = complete_hits = action_wo = complete_wo = 0
    for k in keys:
        rid = k["id_pedido"]
        pred = preds.get(rid)
        cls = classify(k, pred)
        action_hit = pred is not None and pred["acao"] == k["acao"]
        confusion[(k["acao"], pred["acao"] if pred else "(ausente)")] += 1
        action_hits += action_hit
        complete_hits += cls is None
        if rid not in diverging:
            action_wo += action_hit
            complete_wo += cls is None
        if cls:
            by_class[cls].append(rid)
    return TrainingScore(
        action_hits=action_hits, complete_hits=complete_hits, total=len(keys), grave=len(by_class["grave"]),
        by_class=by_class, confusion=dict(confusion), action_hits_without_divergences=action_wo,
        complete_hits_without_divergences=complete_wo,
        total_without_divergences=sum(k["id_pedido"] not in diverging for k in keys),
        divergences=tuple(sorted(i for i in diverging if i in {k["id_pedido"] for k in keys})),
    )
