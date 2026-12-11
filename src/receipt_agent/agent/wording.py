"""Text of the justificativa and the resposta_rascunho, by template, no LLM (Arquitetura).

justificativa reuses the training-set phrase of each Reason, adding detail only where the training
set does (area and CC on ESCALATE_AREA). resposta_rascunho: one paragraph, up to 5 short sentences;
SEND cites supplier, date and amount; account shown only as its last 4 digits; no barcode; never data
of other payments (ASK_MULTIPLE says what is missing, without listing amounts or dates).
"""
from __future__ import annotations

from receipt_agent.models import Decision, Reason, Request

JUSTIFICATION: dict[Reason, str] = {}  # Reason -> training-set phrase


def justification(decision: Decision) -> str:
    raise NotImplementedError


def draft_reply(decision: Decision, request: Request) -> str:
    raise NotImplementedError


def mask_account(account: str | None) -> str:
    """'341/1234/56789-0' -> 'final 7890'."""
    raise NotImplementedError
