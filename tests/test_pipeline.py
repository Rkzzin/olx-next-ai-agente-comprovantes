"""Steps 1-9 end to end on the synthetic base: clean base recreated, report written without base values,
predicoes split by the training ids, review queue and run summary, the second lock rebuilding a leaking
row as escalar, and the LLM fallback (fake runner) changing only what the parser missed."""
import csv
import datetime as dt
import json
from dataclasses import replace

from receipt_agent import cli, pipeline
from receipt_agent.config import Paths
from receipt_agent.agent import output
from receipt_agent.agent.llm_fallback import FallbackResult
from receipt_agent.models import Action, Reason, Request


def _paths(base_dir, tmp_path):
    out = tmp_path / "outputs"
    return replace(Paths(), base=base_dir, outputs=out, clean_base=out / "base_limpa",
                   quality_report=tmp_path / "docs" / "relatorio_qualidade.md")


def test_prepare_writes_clean_base_and_report(base_dir, tmp_path):
    paths = _paths(base_dir, tmp_path)
    stale = paths.clean_base / "lixo_de_rodada_anterior.csv"
    stale.parent.mkdir(parents=True)
    stale.write_text("x")
    stage = pipeline.prepare(paths)

    assert not stale.exists()  # recreated from scratch
    rows = list(csv.DictReader(open(paths.clean_base / "comprovantes.csv", encoding="utf-8")))
    assert len(rows) == len(stage.receipts) == stage.totals["registros_base_limpa"]
    by_prot = {r["protocolo"]: r for r in rows}
    assert by_prot["PAG-2026-910002"]["flags"] == "D1"
    assert by_prot["PAG-2026-930007"]["flags"].split(";")[:3] == ["D4", "D10", "D11"]
    assert by_prot["PAG-2026-970001"]["aba"] == "Jan-26"
    requests = list(csv.DictReader(open(paths.clean_base / "pedidos.csv", encoding="utf-8")))
    assert len(requests) == 5 and stage.totals["pedidos_solicitante_fora_cadastro"] == 1

    report = paths.quality_report.read_text(encoding="utf-8")
    assert "| D1 |" in report and "| D17 |" in report
    assert "`xml_broken.xml:3`" in report
    # no base values in the versioned report: names, CNPJs, amounts and accounts never appear
    for value in ("Fornecedor Teste", "00.000.001", "1.234,56", "12345-6", "11112222333344445555"):
        assert value not in report


def test_report_is_deterministic(base_dir, tmp_path):
    paths = _paths(base_dir, tmp_path)
    pipeline.prepare(paths)
    first = paths.quality_report.read_text(encoding="utf-8")
    pipeline.prepare(paths)
    assert paths.quality_report.read_text(encoding="utf-8") == first


def test_cli_run_without_base_explains_where_it_goes(tmp_path, capsys):
    assert cli.main(["run", "--base", str(tmp_path / "nada")]) == 1
    assert "README" in capsys.readouterr().err


def test_decide_all_gives_one_decision_per_request_and_the_lock_demotes_none(base_dir, tmp_path):
    stage = pipeline.prepare(_paths(base_dir, tmp_path))
    result = pipeline.decide_all(stage)
    assert sorted(d.request_id for d in result.decisions) == sorted(q.request_id for q in stage.requests)
    assert result.demoted == 0 and result.llm_calls == 0
    by_id = {d.request_id: d for d in result.decisions}
    # PED-T004: a Jurídico requester who writes "Sou de Marketing"; January has several Outro Teste payments
    assert by_id["PED-T004"].action == Action.ASK
    assert by_id["PED-T004"].requester_area == "Jurídico"

def _with_requests(stage, *texts):
    """The synthetic base has no SEND: add requests from Ana (Marketing) about the payment
    PAG-2026-930003 (Fornecedor Teste Ltda, 16/01/2026, R$ 2.000,00, CC-TST-01 of Marketing, TXT)."""
    ana = next(r for r in stage.registry.requesters if r.area == "Marketing")
    extra = tuple(Request(f"PED-T9{i:02d}", "csv", ana, text, dt.date(2026, 11, 20)) for i, text in enumerate(texts))
    return replace(stage, requests=stage.requests + extra)


def test_run_writes_predictions_training_queue_and_summary(base_dir, tmp_path):
    (base_dir / "treino").mkdir()
    (base_dir / "treino" / "respostas_treino.csv").write_text(
        "id_pedido,acao,protocolo,arquivo,motivo\r\nPED-T001,escalar,,,x\r\n", encoding="utf-8")
    paths = _paths(base_dir, tmp_path)
    result = pipeline.run(paths)

    def ids(path):
        return [r["id_pedido"] for r in csv.DictReader(open(path, encoding="utf-8", newline=""))]

    assert ids(paths.predictions) == ["PED-T002", "PED-T003", "PED-T004", "PED-T005"]
    assert ids(paths.training_predictions) == ["PED-T001"]
    assert paths.predictions.parent == tmp_path / "outputs" and paths.review_queue.exists()
    summary = json.loads(paths.run_summary.read_text(encoding="utf-8"))
    assert summary["pedidos"] == 5 and summary["linhas_predicoes"] == 4 and summary["linhas_predicoes_treino"] == 1
    assert summary["rebaixados_segunda_trava"] == 0 and summary["reserva_llm"] == {"ligada": False}
    assert sum(summary["por_acao"].values()) == 5 == len(result.rows)


def test_cli_run_returns_0_and_writes_the_predictions(base_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # default outputs/ is relative to the working directory
    assert cli.main(["run", "--base", str(base_dir)]) == 0
    assert (tmp_path / "outputs" / "predicoes.csv").exists()


def test_send_on_the_synthetic_base(base_dir, tmp_path):
    stage = _with_requests(pipeline.prepare(_paths(base_dir, tmp_path)),
                           "Podem enviar o comprovante da Fornecedor Teste Ltda de 16/01/2026? Valor 2.000,00.")
    result = pipeline.decide_all(stage)
    d, row = result.decisions[-1], result.rows[-1]
    assert (d.action, row.protocolo) == (Action.SEND, "PAG-2026-930003")
    assert "R$ 2.000,00" in row.resposta_rascunho and "16/01/2026" in row.resposta_rascunho


def test_a_leaking_reply_is_demoted_and_rebuilt_as_escalar(base_dir, tmp_path, monkeypatch):
    stage = _with_requests(pipeline.prepare(_paths(base_dir, tmp_path)),
                           "Podem enviar o comprovante da Fornecedor Teste Ltda de 16/01/2026? Valor 2.000,00.")
    real = output.draft_reply
    monkeypatch.setattr(output, "draft_reply", lambda d, q: real(d, q) + (
        " Conta 001/0001/12345-6." if d.action == Action.SEND else ""))
    result = pipeline.decide_all(stage)
    d, row = result.decisions[-1], result.rows[-1]
    assert (d.action, d.reason, d.demoted, result.demoted) == (Action.ESCALATE, Reason.ESCALATE_SECOND_LOCK, True, 1)
    print("lock_reasons:", d.lock_reasons)
    assert "conta" in d.lock_reasons
    assert row.acao == "escalar" and "001/0001" not in row.resposta_rascunho and "financeiro" in row.resposta_rascunho


def test_llm_fallback_only_on_what_the_parser_missed(base_dir, tmp_path):
    stage = _with_requests(pipeline.prepare(_paths(base_dir, tmp_path)),
                           "Comprovante: Fornecedor Teste Ltda, 16/01/2026, valor 2.000,00.",  # no "da/do": the parser misses it
                           "Comprovante: Acme Inexistente, 20/01/2026.")
    seen = []

    def fake(requests):
        seen.extend(q.request_id for q in requests)
        return FallbackResult(spans={"PED-T900": "Fornecedor Teste Ltda", "PED-T901": "Acme Inexistente"},
                              cost_usd=0.002, seconds=1.0, calls=1)

    off = {d.request_id: d for d in pipeline.decide_all(stage).decisions}
    assert off["PED-T900"].reason == Reason.ESCALATE_UNKNOWN_SUPPLIER
    result = pipeline.decide_all(stage, llm_fallback=True, fallback=fake)
    on = {d.request_id: d for d in result.decisions}
    # only requests without supplier and without payroll go to the LLM (PED-T003 is payroll, T004 is found)
    assert "PED-T003" not in seen and "PED-T004" not in seen and {"PED-T900", "PED-T901"} <= set(seen)
    assert on["PED-T900"].action == Action.SEND and on["PED-T901"].reason == Reason.ESCALATE_UNKNOWN_SUPPLIER
    assert result.llm["decisoes_alteradas"] == ["PED-T900"] and result.llm_calls == 1
    assert result.llm["trechos_que_casaram_com_o_cadastro"] == 1 and result.llm["custo_usd"] == 0.002
    assert all(on[k] == off[k] for k in off if k != "PED-T900")

def test_cli_run_stops_with_a_clear_message_on_an_unrecognised_header(base_dir, tmp_path, capsys, monkeypatch):
    from conftest import write_new_header_xlsx
    write_new_header_xlsx(base_dir / "comprovantes" / "excel" / "Pagamentos 02-2027.xlsx")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["run", "--base", str(base_dir)]) == 1
    err = capsys.readouterr().err
    assert "Pagamentos 02-2027.xlsx" in err and "HEADER_ALIASES" in err
    assert not (tmp_path / "outputs" / "predicoes.csv").exists()


def test_date_window_ends_on_the_latest_request(base_dir, tmp_path):
    from receipt_agent.config import DATE_WINDOW_YEARS
    from receipt_agent.models import DateWindow
    stage = pipeline.prepare(_paths(base_dir, tmp_path))
    latest = max(q.sent_on for q in stage.requests)
    assert stage.date_window == DateWindow.ending(latest, years=DATE_WINDOW_YEARS)
    report = _paths(base_dir, tmp_path).quality_report.read_text(encoding="utf-8")
    assert "2026" not in report.split("| D10 |")[1].split("\n")[0]  # no fixed year in the D10 line
