"""In-memory index of payments (no SQLite, decided in Arquitetura)."""
from __future__ import annotations

from receipt_agent.models import Payment


class PaymentIndex:
    def __init__(self, payments: dict[str, Payment]) -> None:
        raise NotImplementedError

    def by_supplier(self, supplier_name: str) -> list[Payment]:
        raise NotImplementedError

    def payroll(self) -> list[Payment]:
        """Payments whose effective cost center is CC-RH-02."""
        raise NotImplementedError

    def get(self, protocol: str) -> Payment | None:
        raise NotImplementedError
