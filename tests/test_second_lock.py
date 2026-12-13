"""Second lock: a forged SEND (wrong area, payroll, unknown protocol, leaked account) is demoted to escalar.

The lock is written without calling policy.py, so these tests build the forged decisions by hand.
"""
import datetime as dt
from dataclasses import replace

import pytest
from conftest import make_payment, make_registry

from receipt_agent.agent.index import PaymentIndex
from receipt_agent.agent.second_lock import leaks, recheck
from receipt_agent.models import Action, Decision, PredictionRow, Reason, Request

REG = make_registry()
REQ = {r.area: r for r in REG.requesters}
PAY = make_payment("PAG-2026-000001", account="001/0001/12345-6")
FOLHA = make_payment("PAG-2026-000002", supplier=None, cost_center="CC-RH-02")
IDX = PaymentIndex({p.protocol: p for p in (PAY, FOLHA)})


def request(area="Marketing"):
    return Request(request_id="PED-T", channel="csv", requester=REQ.get(area), text="t", sent_on=dt.date(2026, 11, 20))


def send(payment=PAY, area="Marketing"):
    return Decision("PED-T", Action.SEND, Reason.SEND_UNIQUE, payment=payment, requester_area=area)


def row(payment=PAY, reply="Segue o comprovante do pagamento de R$ 100,00 em 10/03/2026, conta final 3456."):
    return PredictionRow("PED-T", "enviar", payment.protocol, payment.chosen.source.file, "Pagamento único.", reply)


def test_a_correct_send_passes_unchanged():
    d = send()
    assert recheck(d, row(), request(), IDX, REG) is d


def test_other_actions_pass_unchanged():
    d = Decision("PED-T", Action.ESCALATE, Reason.ESCALATE_AREA, payment=PAY)
    assert recheck(d, None, request("Jurídico"), IDX, REG) is d


def demoted(d, r=None, req=None):
    out = recheck(d, r, req or request(), IDX, REG)
    assert (out.action, out.reason, out.demoted) == (Action.ESCALATE, Reason.ESCALATE_SECOND_LOCK, True)
    assert out.payment is d.payment
    return out.lock_reasons


def test_area_comes_from_the_registry_not_from_the_decision():
    # the decision claims Marketing, the requester is from Jurídico: the lock re-reads the registry
    assert demoted(send(area="Marketing"), req=request("Jurídico")) == ("area",)


def test_payroll_only_for_rh_and_financas():
    assert demoted(send(FOLHA, area="Marketing")) == ("folha",)
    ok = send(FOLHA, area="RH")
    assert recheck(ok, row(FOLHA), request("RH"), IDX, REG) is ok


def test_protocol_must_exist_in_the_index():
    ghost = make_payment("PAG-2026-999999")
    assert demoted(send(ghost)) == ("protocolo_fora_do_indice",)


def test_default_cost_center_is_rechecked():
    # no CC on the receipt: the lock re-derives the supplier default (CC-TST-02, Jurídico) and checks the area
    p = make_payment("PAG-2026-000004", supplier="Outro Teste S.A.", cost_center="CC-TST-02", defaulted=True)
    idx = PaymentIndex({p.protocol: p})
    out = recheck(send(p), None, request("Marketing"), idx, REG)
    assert (out.action, out.lock_reasons) == (Action.ESCALATE, ("area",))
    ok = send(p, area="Jurídico")
    assert recheck(ok, None, request("Jurídico"), idx, REG) is ok


def test_payment_without_cost_center():
    orphan = make_payment("PAG-2026-000003", supplier=None, cost_center=None)
    idx = PaymentIndex({orphan.protocol: orphan})
    out = recheck(send(orphan), None, request(), idx, REG)
    assert out.lock_reasons == ("sem_centro_de_custo",)


def test_unknown_requester():
    assert demoted(send(), req=request("Ninguém")) == ("solicitante_fora_do_cadastro",)


def test_row_must_carry_the_same_protocol_and_file():
    assert demoted(send(), replace(row(), arquivo="outro.xml")) == ("arquivo",)
    assert demoted(send(), replace(row(), protocolo="PAG-2026-000002")) == ("protocolo",)


@pytest.mark.parametrize("reply, reason", [
    ("Conta 001/0001/12345-6.", "conta"),
    ("Conta final 2345-6.", "conta"),  # 5 digits split by the check digit
    ("Conta final 12345-6.", "conta"),
    ("Código 11112222333344445555.", "digitos"),
    ("Também há o PAG-2026-000002.", "outro_protocolo"),
])
def test_text_leaks_demote(reply, reason):
    assert reason in demoted(send(), row(reply=reply))


def test_leaks_patterns():
    assert leaks("Comprovante PAG-2026-000001, R$ 12.345,67 em 2026-03-10, conta final 2345.", "PAG-2026-000001") == []
    assert leaks("PAG-2026-000001 e PAG2026000002", "PAG-2026-000001") == ["outro_protocolo"]
    assert leaks("valor 12345,67", None) == ["digitos"]
    assert leaks("conta 341/1234/5678-9", None) == ["conta"]
    assert leaks("conta final 5678-9", None) == ["conta"]
    assert leaks("em 2026-03-10, conta final 6789", None) == []  # ISO date and 4 digits stay allowed
