"""Steps 1-6 end to end on the synthetic base: clean base recreated, report written without base values."""
import csv
from dataclasses import replace

from receipt_agent import cli, pipeline
from receipt_agent.config import Paths
from receipt_agent.models import Action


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
