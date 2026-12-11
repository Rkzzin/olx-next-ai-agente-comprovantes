"""Rules 1-6 of politica_atendimento.md, in code, in this precedence:

  a. supplier not recognised and not payroll           -> ESCALATE_UNKNOWN_SUPPLIER   (rule 5)
  b. supplier only, no date/month/amount               -> ASK_ONLY_SUPPLIER           (rule 6)
  c. no candidate                                      -> ESCALATE_NOT_FOUND          (rule 5)
  d. more than one protocol                            -> ASK_MULTIPLE + list         (rule 3)
  e. one protocol, one-word supplier name              -> ASK_FULL_NAME               (Matching)
  f. one protocol, payroll CC                          -> SEND_PAYROLL / ESCALATE_PAYROLL (rule 1)
  g. one protocol, requester area != CC owner          -> ESCALATE_AREA               (rule 2)
  h. otherwise                                         -> SEND_* with weak signals
The requester area always comes from the registry.
"""
from __future__ import annotations

from receipt_agent.models import Decision, Payment, Registry, Request, RequestFields, WeakSignal


def decide(request: Request, fields: RequestFields, candidates: list[Payment], registry: Registry) -> Decision:
    raise NotImplementedError


def weak_signals(fields: RequestFields, payment: Payment) -> frozenset[WeakSignal]:
    """Typo or partial name, approximate amount, defaulted CC, payee different from the registry."""
    raise NotImplementedError
