"""Paths and the few tunable constants, each one tied to the decision that set it."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

PAYROLL_COST_CENTER = "CC-RH-02"  # policy rule 1
PAYROLL_AREAS = frozenset({"RH", "Finanças"})  # policy rule 1
DEFAULT_YEAR = 2026  # Matching: dates without a year
FUZZY_MIN_SCORE = 85  # Matching: typo in the supplier name, only when no identical name exists
APPROX_AMOUNT_TOLERANCE = Decimal("60")  # Matching: "uns R$ 8,2 mil" -> +-R$ 60
APPROX_DATE_TOLERANCE_DAYS = 1  # Matching: +-1 day only with an approximate amount
CANDIDATE_LIST_MAX = 6  # predicoes.csv contract: up to 6 protocols, then " | ..."


@dataclass(frozen=True)
class Paths:
    """Every file the run reads or writes. Defaults follow the repo layout decided in
    "Estrutura do repositório"; tests point them at tmp_path."""

    base: Path = Path("data/base_candidato")
    outputs: Path = Path("outputs")
    predictions: Path = Path("outputs/predicoes.csv")  # results folder (site: separate dir), in git (7.800 rows)
    training_predictions: Path = Path("outputs/predicoes_treino.csv")  # in git (200 rows)
    clean_base: Path = Path("outputs/base_limpa")  # comprovantes.csv, pedidos.csv; gitignored
    review_queue: Path = Path("outputs/fila_revisao.csv")  # gitignored (account, payee, request text)
    run_summary: Path = Path("outputs/run_summary.json")  # counts only; gitignored
    quality_report: Path = Path("docs/relatorio_qualidade.md")  # generated, in git
    divergences: Path = Path("docs/divergencias.csv")  # written by hand, in git
