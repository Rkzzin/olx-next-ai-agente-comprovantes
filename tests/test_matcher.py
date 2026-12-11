"""Index and filters: date +-1 only with approx amount, month window, +-R$ 60, empty fields never pass."""
import datetime as dt
from decimal import Decimal

from conftest import make_payment, make_registry

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.agent.matcher import find_candidates
from receipt_agent.models import MatchKind, RequestFields, SupplierMatch

REG = make_registry()
SUP = {s.name: s for s in REG.suppliers}


def req(amount=None, approx=False, date=None, month=None, month_year=None, payroll=False,
        suppliers=("Fornecedor Teste Ltda",)):
    sm = SupplierMatch("x", MatchKind.IDENTICAL if suppliers else MatchKind.NONE, tuple(SUP[n] for n in suppliers))
    return RequestFields(amount=Decimal(amount) if amount else None, amount_approx=approx, date=date, month=month,
                         payroll=payroll, supplier=sm, month_year=month_year)


def protocols(found):
    return sorted(p.protocol for p in found)


def index(*payments):
    return PaymentIndex({p.protocol: p for p in payments})


def test_index_by_supplier_payroll_and_get():
    a = make_payment("PAG-2026-000001")
    b = make_payment("PAG-2026-000002", supplier="Outro Teste S.A.", cost_center="CC-TST-02")
    folha = make_payment("PAG-2026-000003", supplier=None, cost_center="CC-RH-02")
    idx = index(a, b, folha)
    assert protocols(idx.by_supplier("Fornecedor Teste Ltda")) == ["PAG-2026-000001"]
    assert protocols(idx.payroll()) == ["PAG-2026-000003"]
    assert idx.get("PAG-2026-000002") is b and idx.get("PAG-2026-999999") is None


def test_pool_is_the_matched_suppliers_or_payroll():
    a = make_payment("PAG-2026-000001")
    b = make_payment("PAG-2026-000002", supplier="Outro Teste S.A.")
    folha = make_payment("PAG-2026-000003", supplier=None, cost_center="CC-RH-02")
    idx = index(a, b, folha)
    assert protocols(find_candidates(req(month=3), idx)) == ["PAG-2026-000001"]
    both = req(month=3, suppliers=("Fornecedor Teste Ltda", "Outro Teste S.A."))
    assert protocols(find_candidates(both, idx)) == ["PAG-2026-000001", "PAG-2026-000002"]
    assert protocols(find_candidates(req(month=3, payroll=True, suppliers=()), idx)) == ["PAG-2026-000003"]
    assert find_candidates(req(month=3, suppliers=()), idx) == []


def test_exact_day_unless_the_amount_is_approximate():
    idx = index(make_payment(date=dt.date(2026, 3, 10), amount="8190.00"))
    assert find_candidates(req(date=dt.date(2026, 3, 11)), idx) == []
    assert find_candidates(req(date=dt.date(2026, 3, 11), amount="8190.00"), idx) == []
    assert len(find_candidates(req(date=dt.date(2026, 3, 11), amount="8200", approx=True), idx)) == 1
    assert find_candidates(req(date=dt.date(2026, 3, 12), amount="8200", approx=True), idx) == []


def test_amount_exact_to_the_cent_or_60_reais_when_approximate():
    idx = index(make_payment(amount="15440.00"))
    assert len(find_candidates(req(amount="15440.00"), idx)) == 1
    assert find_candidates(req(amount="15440.01"), idx) == []
    assert len(find_candidates(req(amount="15400", approx=True), idx)) == 1  # 40 away
    assert find_candidates(req(amount="15501", approx=True, date=dt.date(2026, 3, 10)), idx) == []  # 61 away


def test_approximate_amount_boundary_is_inclusive():
    idx = index(make_payment(amount="15460.00"))
    assert len(find_candidates(req(amount="15400", approx=True), idx)) == 1


def test_month_keeps_the_whole_month():
    idx = index(make_payment("PAG-2026-000001", date=dt.date(2026, 3, 1)),
                make_payment("PAG-2026-000002", date=dt.date(2026, 3, 31)),
                make_payment("PAG-2026-000003", date=dt.date(2026, 4, 1)))
    assert protocols(find_candidates(req(month=3, month_year=2026), idx)) == ["PAG-2026-000001", "PAG-2026-000002"]


def test_payment_without_date_or_amount_never_passes_that_filter():
    idx = index(make_payment("PAG-2026-000001", date=None), make_payment("PAG-2026-000002", amount=None))
    assert protocols(find_candidates(req(month=3), idx)) == ["PAG-2026-000002"]
    assert protocols(find_candidates(req(amount="100.00"), idx)) == ["PAG-2026-000001"]


def test_supplier_only_keeps_the_whole_pool():
    idx = index(make_payment("PAG-2026-000001"), make_payment("PAG-2026-000002", date=None))
    assert len(find_candidates(req(), idx)) == 2


def test_month_checks_the_year_only_for_dates_inside_the_window():
    from receipt_agent.models import DateWindow
    window = DateWindow.ending(dt.date(2026, 11, 30), years=5)
    payments = (make_payment("PAG-2026-000001", date=dt.date(2026, 3, 10)),
                make_payment("PAG-2026-000002", date=dt.date(2025, 3, 10)),   # plausible, other year: out
                make_payment("PAG-2026-000003", date=dt.date(2062, 3, 10)))   # implausible (typo): month only
    idx = PaymentIndex({p.protocol: p for p in payments}, date_window=window)
    assert protocols(find_candidates(req(month=3, month_year=2026), idx)) == ["PAG-2026-000001", "PAG-2026-000003"]
    assert protocols(find_candidates(req(month=3, month_year=2025), idx)) == ["PAG-2026-000002", "PAG-2026-000003"]
