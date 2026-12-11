"""Write the run outputs following the predicoes.csv contract (UTF-8 without BOM, comma, CRLF)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from receipt_agent.agent.wording import draft_reply, format_amount, justification, mask_account
from receipt_agent.config import CANDIDATE_LIST_MAX
from receipt_agent.models import Action, Decision, PredictionRow, Reason, Request, WeakSignal

COLUMNS = ("id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho")
REVIEW_COLUMNS = ("id_pedido", "canal", "solicitante", "area_solicitante", "texto_pedido", "protocolo", "arquivo",
                  "fornecedor", "favorecido_no_comprovante", "data", "valor", "forma", "conta", "centro_custo",
                  "area_dona_cc", "cc_padrao_do_fornecedor", "sinais_fracos", "justificativa", "resposta_rascunho")
WEAK_SIGNAL_TEXT = {  # order of the review queue column
    WeakSignal.NAME_TYPO: "erro de grafia no nome",
    WeakSignal.NAME_PARTIAL: "nome parcial",
    WeakSignal.APPROX_AMOUNT: "valor aproximado",
    WeakSignal.DEFAULT_COST_CENTER: "CC padrão do fornecedor",
    WeakSignal.PAYEE_DIFFERS: "favorecido diferente do cadastro",
}
# escalar with one payment: the finance team sees which payment it was (protocol and file filled)
_ONE_PAYMENT_ESCALATIONS = frozenset({Reason.ESCALATE_AREA, Reason.ESCALATE_PAYROLL, Reason.ESCALATE_SECOND_LOCK})


def to_row(decision: Decision, request: Request) -> PredictionRow:
    """protocolo/arquivo per case: SEND and escalate-by-permission -> one protocol and the chosen file;
    ASK_MULTIPLE -> up to 6 protocols joined by ' | ' plus ' | ...', no file; others -> both empty."""
    protocol = file = ""
    if decision.payment is not None and (decision.action == Action.SEND or decision.reason in _ONE_PAYMENT_ESCALATIONS):
        protocol, file = decision.payment.protocol, decision.payment.chosen.source.file
    elif decision.reason == Reason.ASK_MULTIPLE:
        shown = list(decision.candidates[:CANDIDATE_LIST_MAX])
        protocol = " | ".join(shown + (["..."] if len(decision.candidates) > CANDIDATE_LIST_MAX else []))
    return PredictionRow(id_pedido=decision.request_id, acao=decision.action.value, protocolo=protocol, arquivo=file,
                         justificativa=justification(decision), resposta_rascunho=draft_reply(decision, request))


def _write_csv(path: Path, header: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    for row in rows:
        if any("\n" in v or "\r" in v for v in row):
            raise ValueError(f"quebra de linha num campo de {row[0]}: o contrato pede uma linha por pedido")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(header)
        writer.writerows(rows)


def write_predictions(rows: list[PredictionRow], path: Path) -> None:
    """Sorted by id_pedido."""
    ordered = sorted(rows, key=lambda r: r.id_pedido)
    _write_csv(path, COLUMNS, [tuple(getattr(r, c) for c in COLUMNS) for r in ordered])


def write_review_queue(decisions: list[Decision], requests: dict[str, Request], rows: dict[str, PredictionRow],
                       path: Path) -> int:
    """SENDs with weak signals and everything the approver needs (gitignored). Returns the row count.
    The account is masked here too: the approver needs to recognise it, not to copy it."""
    out: list[tuple[str, ...]] = []
    for d in sorted(decisions, key=lambda x: x.request_id):
        if d.action != Action.SEND or not d.weak_signals or d.payment is None:
            continue
        q, p, row = requests[d.request_id], d.payment, rows[d.request_id]
        out.append((
            d.request_id, q.channel, q.requester.name if q.requester else "", d.requester_area or "", q.text,
            row.protocolo, row.arquivo, p.supplier.name if p.supplier else "", p.chosen.payee_name,
            p.date.strftime("%d/%m/%Y") if p.date else "", format_amount(p.amount) if p.amount is not None else "",
            p.chosen.payment_method or "", mask_account(p.chosen.account), d.cost_center or "",
            d.cost_center_owner or "", "sim" if p.cost_center_defaulted else "não",
            "; ".join(text for signal, text in WEAK_SIGNAL_TEXT.items() if signal in d.weak_signals),
            row.justificativa, row.resposta_rascunho,
        ))
    _write_csv(path, REVIEW_COLUMNS, out)
    return len(out)


def write_run_summary(summary: dict, path: Path) -> None:
    """Counts only (per action, per reason, demoted, llm calls and cost). Read by evaluate."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
