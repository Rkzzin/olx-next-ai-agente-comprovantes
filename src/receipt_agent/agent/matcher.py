"""Candidate payments for a request. Filters only; it never decides and never approximates a record
beyond the decided tolerances (rule 5)."""
from __future__ import annotations

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.models import Payment, RequestFields


def find_candidates(fields: RequestFields, index: PaymentIndex) -> list[Payment]:
    """Pool: payroll payments, or the payments of every matched supplier. Then:
    date: exact day (+-1 only with an approximate amount); month: whole month;
    amount: exact to the cent, approximate +-R$ 60. A payment with an empty date or amount
    does not pass a filter on that field."""
    raise NotImplementedError
