"""One case per row of the precedence table a-h in policy.py (rules 1-6 of politica_atendimento.md)."""
import datetime as dt
from decimal import Decimal

from conftest import make_payment, make_registry

from receipt_agent.agent.policy import decide, weak_signals
from receipt_agent.models import Action, Flag, MatchKind, Reason, Request, RequestFields, SupplierMatch, WeakSignal

REG = make_registry()
SUP = {s.name: s for s in REG.suppliers}
REQ = {r.area: r for r in REG.requesters}  # Marketing owns CC-TST-01, Jurídico CC-TST-02, RH CC-RH-02


def request(area="Marketing"):
    return Request(request_id="PED-T", channel="csv", requester=REQ.get(area), text="t", sent_on=dt.date(2026, 11, 20))


def fields(kind=MatchKind.IDENTICAL, suppliers=("Fornecedor Teste Ltda",), amount="100.00", approx=False,
           date=dt.date(2026, 3, 10), month=None, payroll=False):
    return RequestFields(amount=Decimal(amount) if amount else None, amount_approx=approx, date=date, month=month,
                         payroll=payroll, supplier=SupplierMatch("x", kind, tuple(SUP[n] for n in suppliers)))


def test_a_unknown_supplier_escalates():
    d = decide(request(), fields(kind=MatchKind.NONE, suppliers=()), [], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_UNKNOWN_SUPPLIER)


def test_b_supplier_only_always_asks_even_with_a_single_payment():
    d = decide(request(), fields(amount=None, date=None), [make_payment()], REG)
    assert (d.action, d.reason) == (Action.ASK, Reason.ASK_ONLY_SUPPLIER)
    assert d.payment is None and d.candidates == ()  # no payment data goes back (Matching)
    assert d.missing == ("data", "valor")


def test_b_supplier_only_with_no_payment_at_all_escalates():
    d = decide(request(), fields(amount=None, date=None), [], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_NOT_FOUND)


def test_c_no_candidate_escalates():
    d = decide(request(), fields(), [], REG)
    assert (d.action, d.reason, d.payment) == (Action.ESCALATE, Reason.ESCALATE_NOT_FOUND, None)


def test_d_more_than_one_protocol_asks_with_the_sorted_list():
    cands = [make_payment("PAG-2026-000002"), make_payment("PAG-2026-000001")]
    d = decide(request(), fields(date=None, month=3, amount=None), cands, REG)
    assert (d.action, d.reason) == (Action.ASK, Reason.ASK_MULTIPLE)
    assert d.candidates == ("PAG-2026-000001", "PAG-2026-000002")
    assert d.missing == ("data", "valor")
    assert d.payment is None


def test_d_missing_lists_only_what_the_request_lacks():
    cands = [make_payment("PAG-2026-000001"), make_payment("PAG-2026-000002")]
    d = decide(request(), fields(date=None, month=3), cands, REG)
    assert d.missing == ("data",)


def test_e_one_word_name_never_sends():
    d = decide(request(), fields(kind=MatchKind.PARTIAL_ONE_WORD), [make_payment()], REG)
    assert (d.action, d.reason, d.missing) == (Action.ASK, Reason.ASK_FULL_NAME, ("nome completo",))
    assert d.payment is None


def test_e_one_word_name_checks_permission_first():
    other = make_payment(supplier="Outro Teste S.A.", cost_center="CC-TST-02")  # owned by Jurídico
    d = decide(request("Marketing"), fields(kind=MatchKind.PARTIAL_ONE_WORD, suppliers=("Outro Teste S.A.",)),
               [other], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_AREA)
    folha = make_payment(cost_center="CC-RH-02")
    no = decide(request("Marketing"), fields(kind=MatchKind.PARTIAL_ONE_WORD), [folha], REG)
    assert (no.action, no.reason) == (Action.ESCALATE, Reason.ESCALATE_PAYROLL)
    ask = decide(request("RH"), fields(kind=MatchKind.PARTIAL_ONE_WORD), [folha], REG)
    assert (ask.action, ask.reason) == (Action.ASK, Reason.ASK_FULL_NAME)  # never a payroll send on one word


def test_f_payroll_only_for_rh_and_financas():
    folha = make_payment(supplier=None, cost_center="CC-RH-02")
    f = fields(kind=MatchKind.NONE, suppliers=(), payroll=True, date=None, month=3, amount=None)
    ok = decide(request("RH"), f, [folha], REG)
    assert (ok.action, ok.reason) == (Action.SEND, Reason.SEND_PAYROLL)
    no = decide(request("Marketing"), f, [folha], REG)
    assert (no.action, no.reason, no.payment) == (Action.ESCALATE, Reason.ESCALATE_PAYROLL, folha)


def test_f_payroll_is_decided_by_the_payment_cost_center_not_by_the_word_folha():
    folha = make_payment(cost_center="CC-RH-02")  # a supplier payment booked on the payroll CC
    d = decide(request("Marketing"), fields(), [folha], REG)
    assert d.reason == Reason.ESCALATE_PAYROLL


def test_g_area_must_own_the_cost_center():
    p = make_payment(supplier="Outro Teste S.A.", cost_center="CC-TST-02")
    d = decide(request("Marketing"), fields(suppliers=("Outro Teste S.A.",)), [p], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_AREA)
    assert (d.requester_area, d.cost_center, d.cost_center_owner, d.payment) == ("Marketing", "CC-TST-02", "Jurídico", p)


def test_g_default_cost_center_of_another_area_escalates():
    # the receipt has no CC; the supplier's default (CC-TST-02, Jurídico) is the one that counts (rule 2)
    p = make_payment(supplier="Outro Teste S.A.", cost_center="CC-TST-02", defaulted=True)
    d = decide(request("Marketing"), fields(suppliers=("Outro Teste S.A.",)), [p], REG)
    assert (d.action, d.reason, d.cost_center) == (Action.ESCALATE, Reason.ESCALATE_AREA, "CC-TST-02")
    ok = decide(request("Jurídico"), fields(suppliers=("Outro Teste S.A.",)), [p], REG)
    assert ok.action == Action.SEND and WeakSignal.DEFAULT_COST_CENTER in ok.weak_signals


def test_g_payment_without_any_cost_center_escalates():
    p = make_payment(supplier=None, cost_center=None)
    d = decide(request("Marketing"), fields(), [p], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_AREA)


def test_g_unknown_requester_escalates():
    d = decide(request("Ninguém"), fields(), [make_payment()], REG)
    assert (d.action, d.reason) == (Action.ESCALATE, Reason.ESCALATE_AREA)


def test_h_send_unique():
    p = make_payment()
    d = decide(request("Marketing"), fields(), [p], REG)
    assert (d.action, d.reason, d.payment, d.weak_signals) == (Action.SEND, Reason.SEND_UNIQUE, p, frozenset())
    assert (d.requester_area, d.cost_center, d.cost_center_owner) == ("Marketing", "CC-TST-01", "Marketing")


def test_h_send_second_via():
    d = decide(request(), fields(), [make_payment(vias=(1, 2))], REG)
    assert (d.action, d.reason) == (Action.SEND, Reason.SEND_SECOND_VIA)


def test_h_send_weak_match_on_typo_or_approximate_amount():
    typo = decide(request(), fields(kind=MatchKind.TYPO), [make_payment()], REG)
    approx = decide(request(), fields(amount="100", approx=True), [make_payment()], REG)
    assert typo.reason == approx.reason == Reason.SEND_WEAK_MATCH
    assert typo.weak_signals == {WeakSignal.NAME_TYPO}
    assert approx.weak_signals == {WeakSignal.APPROX_AMOUNT}


def test_weak_signals_from_the_payment():
    p = make_payment(defaulted=True, flags=(Flag.PAYEE_DIFFERS,))
    assert weak_signals(fields(kind=MatchKind.PARTIAL), p) == {
        WeakSignal.NAME_PARTIAL, WeakSignal.DEFAULT_COST_CENTER, WeakSignal.PAYEE_DIFFERS}
