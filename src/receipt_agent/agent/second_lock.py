"""Second lock (glossary: segunda trava): an independent re-check of every SEND before it is written.

Written without calling policy.py: it re-derives permission from the payment and the registry.
Checks: requester area (registry) owns the effective CC; payroll only for RH/Finanças; the protocol
exists in the index and is unique; the drafted reply has no full account, no barcode and no other
protocol. On any failure the decision becomes ESCALATE_SECOND_LOCK with demoted=True.
"""
from __future__ import annotations

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.models import Decision, PredictionRow, Registry, Request


def recheck(decision: Decision, row: PredictionRow, request: Request, index: PaymentIndex,
            registry: Registry) -> Decision:
    """Returns the decision unchanged, or a demoted copy. Runs after wording, so it sees the text."""
    raise NotImplementedError


def leaks(text: str, allowed_protocol: str | None) -> list[str]:
    """Shared with evaluation only by contract (same patterns), not by import: >4-digit account
    sequences, barcode-like digit runs, any PAG-2026-NNNNNN other than the allowed one."""
    raise NotImplementedError
