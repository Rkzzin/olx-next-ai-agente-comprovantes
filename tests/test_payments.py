"""Copies are one payment, latest via chosen, CC default flagged, no field taken from another protocol."""
import datetime as dt
from decimal import Decimal

from receipt_agent.cleaning.payments import group_payments
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Flag, Receipt, SourceRef


def rec(protocol="PAG-2026-000001", file="a.xml", via=1, **over):
    base = dict(protocol=protocol, date=dt.date(2026, 1, 14), amount=Decimal("100.00"),
                payee_name="Fornecedor Teste Ltda", cnpj="00000001000100", cost_center="CC-TST-01",
                payment_method="PIX", account="001/0001/12345-6", barcode=None, via=via, layout="xml_v1",
                source=SourceRef(file, line=1))
    base.update(over)
    return Receipt(**base)


def test_copies_and_second_via_are_one_payment_and_latest_via_wins(registry):
    log = QualityLog()
    pays = group_payments([rec(file="a.xml"), rec(file="b.txt", via=2), rec(file="c.xlsx")], registry, log)
    p = pays["PAG-2026-000001"]
    assert len(pays) == 1 and len(p.receipts) == 3
    assert p.chosen.source.file == "b.txt"
    assert p.flags == {Flag.DUPLICATE_PROTOCOL}
    assert log.details[(Flag.DUPLICATE_PROTOCOL, "segunda_via")] == 1


def test_identical_copies_keep_the_first_read(registry):
    pays = group_payments([rec(file="a.xml"), rec(file="b.txt")], registry)
    assert pays["PAG-2026-000001"].chosen.source.file == "a.xml"


def test_missing_fields_come_from_copies_of_the_same_protocol_only(registry):
    receipts = [rec(file="a.xml", via=2, date=None, amount=None, cost_center=None),
                rec(file="b.txt", via=1, date=dt.date(2026, 1, 15)),
                rec(protocol="PAG-2026-000002", file="c.txt", amount=Decimal("999.00"))]
    p = group_payments(receipts, registry)["PAG-2026-000001"]
    assert p.chosen.source.file == "a.xml"
    assert (p.date, p.amount, p.effective_cost_center) == (dt.date(2026, 1, 15), Decimal("100.00"), "CC-TST-01")
    assert not p.cost_center_defaulted
    lone = group_payments([rec(date=None, amount=None)], registry)["PAG-2026-000001"]
    assert (lone.date, lone.amount) == (None, None)  # nothing borrowed from PAG-2026-000002


def test_missing_cost_center_uses_the_supplier_default_and_says_so(registry):
    p = group_payments([rec(cost_center=None, cnpj="00000002000100", payee_name="Outro Teste S.A.")], registry)
    p = p["PAG-2026-000001"]
    assert p.supplier.name == "Outro Teste S.A."
    assert (p.effective_cost_center, p.cost_center_defaulted) == ("CC-TST-02", True)


def test_supplier_by_cnpj_then_identical_name_only(registry):
    by_name = group_payments([rec(cnpj=None, payee_name="OUTRO TESTE S.A.")], registry)["PAG-2026-000001"]
    assert by_name.supplier.name == "Outro Teste S.A."
    typo = group_payments([rec(cnpj=None, payee_name="Outro Testi S.A.", cost_center=None)], registry)
    typo = typo["PAG-2026-000001"]
    assert typo.supplier is None and typo.effective_cost_center is None  # no fuzzy guess
