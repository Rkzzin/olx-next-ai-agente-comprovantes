"""In-memory index of payments (no SQLite, decided in Arquitetura)."""
from __future__ import annotations

from receipt_agent.config import PAYROLL_COST_CENTER
from receipt_agent.models import DateWindow, Payment


class PaymentIndex:
    def __init__(self, payments: dict[str, Payment], date_window: DateWindow | None = None) -> None:
        """date_window: plausible payment dates of the base (the run passes the stage's). None turns the
        year check of the month filter off (unit tests that do not care about years)."""
        self._payments = payments
        self.date_window = date_window
        self._by_supplier: dict[str, list[Payment]] = {}
        self._payroll: list[Payment] = []
        for p in payments.values():
            if p.supplier is not None:
                self._by_supplier.setdefault(p.supplier.name, []).append(p)
            if p.effective_cost_center == PAYROLL_COST_CENTER:
                self._payroll.append(p)

    def __len__(self) -> int:
        return len(self._payments)

    def by_supplier(self, supplier_name: str) -> list[Payment]:
        return list(self._by_supplier.get(supplier_name, ()))

    def payroll(self) -> list[Payment]:
        """Payments whose effective cost center is CC-RH-02."""
        return list(self._payroll)

    def get(self, protocol: str) -> Payment | None:
        return self._payments.get(protocol)
