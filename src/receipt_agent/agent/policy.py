"""Rules 1-6 of politica_atendimento.md, in code, in this precedence:

  a. supplier not recognised and not payroll           -> ESCALATE_UNKNOWN_SUPPLIER   (rule 5)
  b. supplier only, no date/month/amount               -> ASK_ONLY_SUPPLIER           (rule 6)
     (ESCALATE_NOT_FOUND when the supplier has no payment at all, rule 5)
  c. no candidate                                      -> ESCALATE_NOT_FOUND          (rule 5)
  d. more than one protocol                            -> ASK_MULTIPLE + list         (rule 3)
  e. one protocol, payroll CC, area not RH/Finanças    -> ESCALATE_PAYROLL            (rule 1)
  f. one protocol, not payroll, area != CC owner       -> ESCALATE_AREA               (rule 2)
  g. one protocol, one-word supplier name              -> ASK_FULL_NAME               (Matching)
  h. otherwise                                         -> SEND_PAYROLL / SEND_* with weak signals
Permission (e, f) comes before the one-word question: asking someone who may not receive the receipt
for the full name only delays the escalation.
The requester area always comes from the registry.
"""
from __future__ import annotations

from receipt_agent.config import PAYROLL_AREAS, PAYROLL_COST_CENTER
from receipt_agent.models import (Action, Decision, Flag, MatchKind, Payment, Reason, Registry, Request,
                                  RequestFields, WeakSignal)


def _missing(fields: RequestFields) -> tuple[str, ...]:
    """What to ask for (rule 3 and 6: 'pergunte a data ou o valor'): the fields the request lacks.
    A month alone still lacks the day, so it asks for the date."""
    missing = tuple(name for name, present in (("data", fields.date is not None), ("valor", fields.amount is not None))
                    if not present)
    return missing or ("data", "valor")


def decide(request: Request, fields: RequestFields, candidates: list[Payment], registry: Registry) -> Decision:
    rid = request.request_id
    area = request.requester.area if request.requester else None
    if not fields.payroll and fields.supplier.kind == MatchKind.NONE:
        return Decision(rid, Action.ESCALATE, Reason.ESCALATE_UNKNOWN_SUPPLIER, requester_area=area)
    if not fields.identifies_payment and candidates:
        return Decision(rid, Action.ASK, Reason.ASK_ONLY_SUPPLIER, requester_area=area, missing=_missing(fields))
    if not candidates:
        return Decision(rid, Action.ESCALATE, Reason.ESCALATE_NOT_FOUND, requester_area=area)
    if len(candidates) > 1:
        return Decision(rid, Action.ASK, Reason.ASK_MULTIPLE, requester_area=area,
                        candidates=tuple(sorted(p.protocol for p in candidates)), missing=_missing(fields))
    payment = candidates[0]
    cc = payment.effective_cost_center
    owner = registry.owner_area(cc) if cc else None
    signals = weak_signals(fields, payment)

    def one(action: Action, reason: Reason) -> Decision:
        return Decision(rid, action, reason, payment=payment, requester_area=area, cost_center=cc,
                        cost_center_owner=owner, weak_signals=signals if action == Action.SEND else frozenset())

    payroll = cc == PAYROLL_COST_CENTER
    if payroll and area not in PAYROLL_AREAS:
        return one(Action.ESCALATE, Reason.ESCALATE_PAYROLL)
    if not payroll and (area is None or owner is None or area != owner):
        return one(Action.ESCALATE, Reason.ESCALATE_AREA)
    if fields.supplier.kind == MatchKind.PARTIAL_ONE_WORD:
        return Decision(rid, Action.ASK, Reason.ASK_FULL_NAME, requester_area=area, missing=("nome completo",))
    if payroll:
        return one(Action.SEND, Reason.SEND_PAYROLL)

    if signals & {WeakSignal.NAME_TYPO, WeakSignal.APPROX_AMOUNT}:
        return one(Action.SEND, Reason.SEND_WEAK_MATCH)
    if any(r.via == 2 for r in payment.receipts):
        return one(Action.SEND, Reason.SEND_SECOND_VIA)
    return one(Action.SEND, Reason.SEND_UNIQUE)


def weak_signals(fields: RequestFields, payment: Payment) -> frozenset[WeakSignal]:
    """Typo or partial name, approximate amount, defaulted CC, payee different from the registry."""
    signals = set()
    if fields.supplier.kind == MatchKind.TYPO:
        signals.add(WeakSignal.NAME_TYPO)
    if fields.supplier.kind == MatchKind.PARTIAL:
        signals.add(WeakSignal.NAME_PARTIAL)
    if fields.amount_approx:
        signals.add(WeakSignal.APPROX_AMOUNT)
    if payment.cost_center_defaulted:
        signals.add(WeakSignal.DEFAULT_COST_CENTER)
    if any(Flag.PAYEE_DIFFERS in r.flags for r in payment.receipts):
        signals.add(WeakSignal.PAYEE_DIFFERS)
    return frozenset(signals)
