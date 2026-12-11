"""Output contract (Esquema e contrato do predicoes.csv): protocolo/arquivo per case, list of 6 + ' | ...',
UTF-8 without BOM, comma, CRLF, quotes only when needed, sorted ids; the review queue and the run summary."""
import csv
import datetime as dt
import json

import pytest
from conftest import make_payment, make_registry

from receipt_agent.agent.output import (COLUMNS, REVIEW_COLUMNS, to_row, write_predictions, write_review_queue,
                                        write_run_summary)
from receipt_agent.models import Action, Decision, PredictionRow, Reason, Request, WeakSignal

REG = make_registry()
ANA = next(r for r in REG.requesters if r.area == "Marketing")
REQ = Request("PED-T", "csv", ANA, "Comprovante da Fornecedor Teste Ltda de 10/03, uns R$ 1,2 mil", dt.date(2026, 11, 20))
PAY = make_payment("PAG-2026-000001", amount="1234.56", vias=(1, 2), account="001/0001/12345-6")
PROTS = tuple(f"PAG-2026-00000{i}" for i in range(1, 8))


def d(action, reason, **kw):
    return Decision("PED-T", action, reason, requester_area="Marketing", **kw)


@pytest.mark.parametrize("decision, protocolo, arquivo", [
    (d(Action.SEND, Reason.SEND_SECOND_VIA, payment=PAY), "PAG-2026-000001", "via2_PAG-2026-000001.xml"),
    (d(Action.ESCALATE, Reason.ESCALATE_AREA, payment=PAY), "PAG-2026-000001", "via2_PAG-2026-000001.xml"),
    (d(Action.ESCALATE, Reason.ESCALATE_PAYROLL, payment=PAY), "PAG-2026-000001", "via2_PAG-2026-000001.xml"),
    (d(Action.ESCALATE, Reason.ESCALATE_SECOND_LOCK, payment=PAY, demoted=True), "PAG-2026-000001",
     "via2_PAG-2026-000001.xml"),
    (d(Action.ESCALATE, Reason.ESCALATE_NOT_FOUND), "", ""),
    (d(Action.ESCALATE, Reason.ESCALATE_UNKNOWN_SUPPLIER), "", ""),
    (d(Action.ASK, Reason.ASK_ONLY_SUPPLIER, missing=("data", "valor")), "", ""),
    (d(Action.ASK, Reason.ASK_FULL_NAME, missing=("nome completo",)), "", ""),
    (d(Action.ASK, Reason.ASK_MULTIPLE, candidates=PROTS[:2]), "PAG-2026-000001 | PAG-2026-000002", ""),
    (d(Action.ASK, Reason.ASK_MULTIPLE, candidates=PROTS[:6]), " | ".join(PROTS[:6]), ""),
    (d(Action.ASK, Reason.ASK_MULTIPLE, candidates=PROTS), " | ".join(PROTS[:6]) + " | ...", ""),
], ids=lambda x: x.reason.value if isinstance(x, Decision) else None)
def test_protocol_and_file_per_case(decision, protocolo, arquivo):
    row = to_row(decision, REQ)
    assert (row.id_pedido, row.acao, row.protocolo, row.arquivo) == ("PED-T", decision.action.value, protocolo, arquivo)
    assert row.justificativa and row.resposta_rascunho


def test_predictions_file_format(tmp_path):
    rows = [PredictionRow("PED-0002", "enviar", "PAG-2026-000001", "a.xml", "Frase, com vírgula.", "Olá, Ana. Segue."),
            PredictionRow("PED-0001", "escalar", "", "", 'Aspas "duplas".', "Olá.")]
    path = tmp_path / "sub" / "predicoes.csv"
    write_predictions(rows, path)
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert raw.startswith(b"id_pedido,acao,protocolo,arquivo,justificativa,resposta_rascunho\r\n")
    assert raw.count(b"\r\n") == 3 and b"\n" not in raw.replace(b"\r\n", b"")
    assert b'PED-0001,escalar,,,"Aspas ""duplas"".",Ol' in raw  # quotes only when needed
    back = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
    assert [r["id_pedido"] for r in back] == ["PED-0001", "PED-0002"]
    assert tuple(back[0]) == COLUMNS and back[1]["justificativa"] == "Frase, com vírgula."


def test_predictions_reject_a_line_break_in_a_field(tmp_path):
    with pytest.raises(ValueError):
        write_predictions([PredictionRow("PED-1", "escalar", "", "", "a", "linha\nquebrada")], tmp_path / "p.csv")


def test_review_queue_has_only_weak_sends_and_what_the_approver_needs(tmp_path):
    weak = Decision("PED-T", Action.SEND, Reason.SEND_WEAK_MATCH, payment=PAY, requester_area="Marketing",
                    cost_center="CC-TST-01", cost_center_owner="Marketing",
                    weak_signals=frozenset({WeakSignal.APPROX_AMOUNT, WeakSignal.NAME_TYPO}))
    clean = Decision("PED-U", Action.SEND, Reason.SEND_UNIQUE, payment=PAY, requester_area="Marketing")
    esc = Decision("PED-V", Action.ESCALATE, Reason.ESCALATE_AREA, payment=PAY,
                   weak_signals=frozenset({WeakSignal.NAME_TYPO}))
    rows = {x.request_id: to_row(x, REQ) for x in (weak, clean, esc)}
    path = tmp_path / "fila_revisao.csv"
    n = write_review_queue([esc, clean, weak], {"PED-T": REQ, "PED-U": REQ, "PED-V": REQ}, rows, path)
    assert n == 1
    raw = path.read_bytes()
    assert raw.startswith((",".join(REVIEW_COLUMNS) + "\r\n").encode())
    (q,) = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
    assert q["id_pedido"] == "PED-T" and q["texto_pedido"] == REQ.text
    assert (q["solicitante"], q["area_solicitante"]) == ("Ana Teste", "Marketing")
    assert (q["protocolo"], q["arquivo"], q["fornecedor"]) == ("PAG-2026-000001", "via2_PAG-2026-000001.xml",
                                                               "Fornecedor Teste Ltda")
    assert (q["data"], q["valor"], q["conta"]) == ("10/03/2026", "R$ 1.234,56", "final 3456")
    assert (q["centro_custo"], q["area_dona_cc"], q["cc_padrao_do_fornecedor"]) == ("CC-TST-01", "Marketing", "não")
    assert q["sinais_fracos"] == "erro de grafia no nome; valor aproximado"
    assert q["resposta_rascunho"] == rows["PED-T"].resposta_rascunho
    assert "12345-6" not in raw.decode()  # even the gitignored queue shows only the last 4 digits


def test_run_summary_is_stable_json(tmp_path):
    path = tmp_path / "run_summary.json"
    write_run_summary({"b": 1, "a": {"enviar": 2}}, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": {"enviar": 2}, "b": 1}
    assert path.read_text(encoding="utf-8").index('"a"') < path.read_text(encoding="utf-8").index('"b"')
