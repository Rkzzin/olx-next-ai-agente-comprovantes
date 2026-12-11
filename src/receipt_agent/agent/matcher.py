"""Candidate payments for a request. Filters only; it never decides and never approximates a record
beyond the decided tolerances (rule 5)."""
from __future__ import annotations

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.config import APPROX_AMOUNT_TOLERANCE, APPROX_DATE_TOLERANCE_DAYS
from receipt_agent.models import Payment, RequestFields


def _pool(fields: RequestFields, index: PaymentIndex) -> list[Payment]:
    if fields.payroll:
        return index.payroll()
    seen: dict[str, Payment] = {}
    for supplier in fields.supplier.suppliers:
        for p in index.by_supplier(supplier.name):
            seen.setdefault(p.protocol, p)
    return list(seen.values())


def find_candidates(fields: RequestFields, index: PaymentIndex) -> list[Payment]:
    """Pool: payroll payments, or the payments of every matched supplier. Then:
    date: exact day (+-1 only with an approximate amount); month: whole month;
    amount: exact to the cent, approximate +-R$ 60. A payment with an empty date or amount
    does not pass a filter on that field."""
    found = _pool(fields, index)
    if fields.date is not None:
        days = APPROX_DATE_TOLERANCE_DAYS if fields.amount_approx else 0
        found = [p for p in found if p.date is not None and abs((p.date - fields.date).days) <= days]
    elif fields.month is not None:
        found = [p for p in found if p.date is not None and p.date.month == fields.month]
    if fields.amount is not None:
        tolerance = APPROX_AMOUNT_TOLERANCE if fields.amount_approx else 0
        found = [p for p in found if p.amount is not None and abs(p.amount - fields.amount) <= tolerance]
    return sorted(found, key=lambda p: p.protocol)
