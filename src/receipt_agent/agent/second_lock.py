"""Second lock (glossary: segunda trava): an independent re-check of every SEND before it is written.

Written without calling policy.py: it re-derives permission from the payment and the registry.
Checks: requester area (registry) owns the effective CC; payroll only for RH/Finanças; the protocol
exists in the index and is unique; the drafted reply has no full account, no barcode and no other
protocol. On any failure the decision becomes ESCALATE_SECOND_LOCK with demoted=True.
"""
from __future__ import annotations

import re
from dataclasses import replace

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.config import PAYROLL_AREAS, PAYROLL_COST_CENTER
from receipt_agent.models import Action, Decision, Payment, PredictionRow, Reason, Registry, Request

_PROTOCOL = re.compile(r"PAG-?(\d{4})-?(\d{6})")
_ACCOUNT = re.compile(r"\d{3}/\d{4}/\d")  # bank/branch/account, the shape of every account in the base
_LONG_DIGITS = re.compile(r"\d{5,}")  # account number or barcode; amounts and dates never have 5 in a row
_ACCOUNT_TAIL = re.compile(r"\d{4,}-\d(?!\d)")  # 5+ account digits split by the check digit: "2345-6"


def leaks(text: str, allowed_protocol: str | None) -> list[str]:
    """Shared with evaluation only by contract (same patterns), not by import: >4-digit account
    sequences, barcode-like digit runs, any PAG-2026-NNNNNN other than the allowed one."""
    found = []
    protocols = {f"PAG-{m[1]}-{m[2]}" for m in _PROTOCOL.finditer(text)}
    if protocols - {allowed_protocol}:
        found.append("outro_protocolo")
    rest = _PROTOCOL.sub(" ", text)
    if _ACCOUNT.search(rest) or _ACCOUNT_TAIL.search(rest):
        found.append("conta")
    if _LONG_DIGITS.search(rest):
        found.append("digitos")
    return found


def _cost_center(payment: Payment) -> str | None:
    """Re-derived from the receipts (rule 2): a valid CC on any copy, else the supplier default."""
    for r in (payment.chosen, *payment.receipts):
        if r.cost_center:
            return r.cost_center
    return payment.supplier.default_cost_center if payment.supplier else None


def _permission(decision: Decision, request: Request, index: PaymentIndex, registry: Registry) -> list[str]:
    payment = decision.payment
    if payment is None or decision.candidates:
        return ["sem_pagamento_unico"]
    stored = index.get(payment.protocol)
    if stored is None or stored is not payment:
        return ["protocolo_fora_do_indice"]
    requester = registry.requester_by_email(request.requester.email) if request.requester else None
    if requester is None:
        return ["solicitante_fora_do_cadastro"]
    cc = _cost_center(stored)
    if cc is None:
        return ["sem_centro_de_custo"]
    if cc == PAYROLL_COST_CENTER:
        return [] if requester.area in PAYROLL_AREAS else ["folha"]
    return [] if registry.owner_area(cc) == requester.area else ["area"]


def _text(payment: Payment, row: PredictionRow) -> list[str]:
    problems = []
    if row.protocolo != payment.protocol:
        problems.append("protocolo")
    if row.arquivo != payment.chosen.source.file:
        problems.append("arquivo")
    text = f"{row.justificativa} {row.resposta_rascunho}"
    problems += leaks(text, payment.protocol)
    digits = re.sub(r"\D", "", text)
    for secret in {r.account for r in payment.receipts} | {r.barcode for r in payment.receipts}:
        secret_digits = re.sub(r"\D", "", secret or "")
        if len(secret_digits) > 4 and secret_digits in digits and "conta" not in problems:
            problems.append("conta")
    return problems


def recheck(decision: Decision, row: PredictionRow | None, request: Request, index: PaymentIndex,
            registry: Registry) -> Decision:
    """Returns the decision unchanged, or a demoted copy. Runs after wording, so it sees the text;
    `row` is None only before the text exists (then only permission is checked)."""
    if decision.action != Action.SEND:
        return decision
    problems = _permission(decision, request, index, registry)
    if not problems and row is not None and decision.payment is not None:
        problems = _text(decision.payment, row)
    if not problems:
        return decision
    return replace(decision, action=Action.ESCALATE, reason=Reason.ESCALATE_SECOND_LOCK, demoted=True,
                   weak_signals=frozenset(), lock_reasons=tuple(problems))
