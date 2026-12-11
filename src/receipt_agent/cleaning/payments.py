"""Group receipts by protocol into payments (rule 3 and D17) and resolve supplier and cost center (rule 2)."""
from __future__ import annotations

from receipt_agent.models import Payment, Receipt, Registry


def group_payments(receipts: list[Receipt], registry: Registry) -> dict[str, Payment]:
    """Same protocol = same payment. `chosen` is the latest via; fields the chosen copy lacks are taken
    from the other copies of the same protocol (never from another protocol).
    supplier: by CNPJ, else by payee name (identical normalized name only).
    effective_cost_center: the valid CC, else the supplier default (cost_center_defaulted=True)."""
    raise NotImplementedError
