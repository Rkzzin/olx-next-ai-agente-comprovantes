"""Request text -> RequestFields with regex (the parser won 199/200 in "Teste: claude -p vs parser")."""
from __future__ import annotations

from receipt_agent.models import Registry, Request, RequestFields


def extract_fields(request: Request, registry: Registry) -> RequestFields:
    """Amount (exact or 'uns R$ 15,4 mil'), date (full, dd/mm, by name, 'ontem'/'anteontem' from sent_on),
    month only, payroll ('folha'), supplier span -> suppliers.match_supplier."""
    raise NotImplementedError
