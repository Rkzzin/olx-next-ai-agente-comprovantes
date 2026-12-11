"""Supplier span as written -> registry suppliers, in the precedence decided in Matching:
identical > typo (fuzzy >= 85, only without an identical) > base name without suffix (exact, no fuzzy)
> partial contained in exactly one name (2+ words identify; one word searches but never sends) > none."""
from __future__ import annotations

from receipt_agent.models import Registry, SupplierMatch


def match_supplier(span: str, registry: Registry) -> SupplierMatch:
    raise NotImplementedError
