"""Write the run outputs following the predicoes.csv contract (UTF-8 without BOM, comma, CRLF)."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.models import Decision, PredictionRow, Request

COLUMNS = ("id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho")


def to_row(decision: Decision, request: Request) -> PredictionRow:
    """protocolo/arquivo per case: SEND and escalate-by-permission -> one protocol and the chosen file;
    ASK_MULTIPLE -> up to 6 protocols joined by ' | ' plus ' | ...', no file; others -> both empty."""
    raise NotImplementedError


def write_predictions(rows: list[PredictionRow], path: Path) -> None:
    """Sorted by id_pedido."""
    raise NotImplementedError


def write_review_queue(decisions: list[Decision], requests: dict[str, Request], path: Path) -> None:
    """SENDs with weak signals and everything the approver needs (gitignored)."""
    raise NotImplementedError


def write_run_summary(summary: dict, path: Path) -> None:
    """Counts only (per action, per reason, demoted, llm calls and cost). Read by evaluate."""
    raise NotImplementedError
