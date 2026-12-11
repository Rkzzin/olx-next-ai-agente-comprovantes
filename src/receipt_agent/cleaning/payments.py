"""Group receipts by protocol into payments (rule 3 and D17) and resolve supplier and cost center (rule 2)."""
from __future__ import annotations

from receipt_agent.cleaning.normalize import normalize_name
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Flag, Payment, Receipt, Registry, Supplier


def _first(chosen: Receipt, others: list[Receipt], attr: str):
    value = getattr(chosen, attr)
    if value is not None:
        return value
    for r in others:
        if getattr(r, attr) is not None:
            return getattr(r, attr)
    return None


def _supplier(receipts: list[Receipt], registry: Registry, by_name: dict[str, Supplier]) -> Supplier | None:
    for r in receipts:
        if r.cnpj and (s := registry.supplier_by_cnpj(r.cnpj)):
            return s
    for r in receipts:
        if r.payee_name and (s := by_name.get(normalize_name(r.payee_name))):
            return s
    return None


def group_payments(receipts: list[Receipt], registry: Registry, log: QualityLog | None = None) -> dict[str, Payment]:
    """Same protocol = same payment. `chosen` is the latest via; fields the chosen copy lacks are taken
    from the other copies of the same protocol (never from another protocol).
    Between copies with the same via, the first one read wins (xml, txt, excel; files sorted).
    supplier: by CNPJ, else by payee name (identical normalized name only).
    effective_cost_center: the valid CC, else the supplier default (cost_center_defaulted=True)."""
    by_name = {normalize_name(s.name): s for s in registry.suppliers}
    groups: dict[str, list[Receipt]] = {}
    for r in receipts:
        groups.setdefault(r.protocol, []).append(r)

    payments: dict[str, Payment] = {}
    for protocol, group in groups.items():
        chosen = max(group, key=lambda r: r.via)  # max keeps the first of equals: read order
        others = [r for r in group if r is not chosen]
        ordered = [chosen, *others]
        supplier = _supplier(ordered, registry, by_name)
        cost_center = _first(chosen, others, "cost_center")
        defaulted = cost_center is None and supplier is not None
        effective = cost_center if cost_center else (supplier.default_cost_center if supplier else None)
        flags: set[Flag] = set()
        if len(group) > 1:
            flags.add(Flag.DUPLICATE_PROTOCOL)
            if log is not None:
                kind = "segunda_via" if any(r.via == 2 for r in group) else "copia_mesma_via"
                log.note(Flag.DUPLICATE_PROTOCOL, chosen.source, kind)
                for attr in ("date", "amount", "cnpj", "cost_center"):
                    if len({getattr(r, attr) for r in group if getattr(r, attr) is not None}) > 1:
                        log.note(Flag.DUPLICATE_PROTOCOL, chosen.source, f"copias_divergem_{attr}")
        if defaulted and log is not None:
            log.note(Flag.COST_CENTER_INVALID, chosen.source, "pagamento_usa_cc_padrao_do_fornecedor")
        payments[protocol] = Payment(
            protocol=protocol, receipts=tuple(group), chosen=chosen, supplier=supplier,
            date=_first(chosen, others, "date"), amount=_first(chosen, others, "amount"),
            effective_cost_center=effective, cost_center_defaulted=defaulted, flags=frozenset(flags),
        )
    return payments
