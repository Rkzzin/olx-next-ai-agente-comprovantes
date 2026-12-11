"""Paths and the few tunable constants, each one tied to the decision that set it."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

PAYROLL_COST_CENTER = "CC-RH-02"  # policy rule 1
PAYROLL_AREAS = frozenset({"RH", "Finanças"})  # policy rule 1
FUZZY_MIN_SCORE = 85  # Matching: typo in the supplier name, only when no identical name exists
APPROX_AMOUNT_TOLERANCE = Decimal("60")  # Matching: "uns R$ 8,2 mil" -> +-R$ 60
APPROX_DATE_TOLERANCE_DAYS = 1  # Matching: +-1 day only with an approximate amount
# D10 if a date is after the latest request or older than this. 5 years follows the retention of payment
# receipts: kept until the tax claim prescribes (CTN art. 195 sole paragraph), 5 years (CTN art. 174).
# The case base does not test it: any value from 1 to 10 gives the same 460 flags and the same decisions.
DATE_WINDOW_YEARS = 5
CANDIDATE_LIST_MAX = 6  # predicoes.csv contract: up to 6 protocols, then " | ..."


@dataclass(frozen=True)
class Paths:
    """Every file the run reads or writes. Defaults follow the repo layout decided in
    "Estrutura do repositório"; tests point them at tmp_path."""

    base: Path = Path("data/base_candidato")
    outputs: Path = Path("outputs")
    clean_base: Path = Path("outputs/base_limpa")  # comprovantes.csv, pedidos.csv; gitignored
    quality_report: Path = Path("docs/relatorio_qualidade.md")  # generated, in git
    divergences: Path = Path("docs/divergencias.csv")  # written by hand, in git
    drift_reference: Path = Path("docs/taxas_referencia.json")  # case-base counts, `evaluate --save-reference`; in git

    # The run's result files follow `outputs`, so a test that moves it moves all of them.
    @property
    def predictions(self) -> Path:
        return self.outputs / "predicoes.csv"  # results folder (site: separate dir), in git (7.800 rows)

    @property
    def training_predictions(self) -> Path:
        return self.outputs / "predicoes_treino.csv"  # in git (200 rows)

    @property
    def review_queue(self) -> Path:
        return self.outputs / "fila_revisao.csv"  # gitignored (account last 4 digits, payee, request text)

    @property
    def run_summary(self) -> Path:
        return self.outputs / "run_summary.json"  # counts only; gitignored

    @property
    def quality_summary(self) -> Path:
        return self.outputs / "qualidade.json"  # counts for the drift check; gitignored
