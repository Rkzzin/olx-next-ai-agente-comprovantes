"""A new base (production, other years, other spreadsheets): variants never seen in the case base must end
in a safe result (empty field, flag, no send) and, where the harness measures it, in a drift warning or
failure. Ticket "Robustez para base nova", item D. Every base here is synthetic (AGENTS.md)."""
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import write_new_header_xlsx, write_registry_xlsx

from receipt_agent import pipeline
from receipt_agent.config import Paths
from receipt_agent.evaluation.drift import check_drift
from receipt_agent.ingest.xlsx_receipts import UnrecognisedHeaderError
from receipt_agent.models import Action, Flag

REFERENCE = Path(__file__).parents[1] / "docs" / "taxas_referencia.json"  # the case base's rates (counts only)
SUPPLIERS = {"Fornecedor Teste Ltda": ("00.000.001/0001-00", "CC-TST-01"),  # CC owned by Marketing
             "Outro Teste S.A.": ("00.000.002/0001-00", "CC-TST-02")}  # CC owned by Jurídico


def _record(protocol: str, date: str, amount: str, supplier: str = "Fornecedor Teste Ltda") -> str:
    cnpj, cc = SUPPLIERS[supplier]
    return (f"<pagamento><protocolo>{protocol}</protocolo><dataPagamento>{date}</dataPagamento>"
            f'<valor moeda="BRL">R$ {amount}</valor><tipo>PIX</tipo>'
            f"<favorecido><nome>{supplier}</nome><cnpj>{cnpj}</cnpj></favorecido>"
            f'<contaDestino banco="001" agencia="0001" conta="12345-6"/><centroCusto>{cc}</centroCusto></pagamento>')


def _new_base(tmp_path: Path, records: list[str], csv_requests: list[str], emails: dict[str, str] = {}) -> Paths:
    base = tmp_path / "base"
    for folder in ("xml", "txt", "excel"):
        (base / "comprovantes" / folder).mkdir(parents=True)
    (base / "comprovantes" / "xml" / "lote.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<lote id="1">\n' + "\n".join(records) + "\n</lote>\n",
        encoding="utf-8")
    write_registry_xlsx(base / "centros_de_custo.xlsx")
    (base / "pedidos" / "emails").mkdir(parents=True)
    (base / "pedidos" / "pedidos.csv").write_text(
        "id_pedido,data_hora,solicitante,email,area,texto\r\n" + "".join(r + "\r\n" for r in csv_requests),
        encoding="utf-8")
    (base / "pedidos" / "slack_export.json").write_text(json.dumps({"messages": []}), encoding="utf-8")
    for request_id, body in emails.items():
        (base / "pedidos" / "emails" / f"{request_id}.eml").write_text(body, encoding="utf-8")
    out = tmp_path / "outputs"
    return replace(Paths(), base=base, outputs=out, clean_base=out / "base_limpa",
                   quality_report=tmp_path / "docs" / "relatorio_qualidade.md")


def _by_id(result):
    return {d.request_id: d for d in result.decisions}


def test_new_header_with_protocols_stops_before_any_output(tmp_path):
    paths = _new_base(tmp_path, [_record("PAG-2027-000001", "03/02/2027", "100,00")], [])
    write_new_header_xlsx(paths.base / "comprovantes" / "excel" / "Pagamentos 02-2027.xlsx")
    with pytest.raises(UnrecognisedHeaderError, match="HEADER_ALIASES"):
        pipeline.run(paths)
    assert not paths.clean_base.exists() and not paths.predictions.exists()


def test_new_date_format_empties_the_date_never_sends_and_fails_the_drift_check(tmp_path):
    # 1.200 records (the drift rates are judged from 1.000 on); 300 use "dd.mm.aaaa", a format never seen
    records = [_record(f"PAG-2026-{i:06d}", f"{1 + i % 28:02d}{'.' if i % 4 == 0 else '/'}03{'.' if i % 4 == 0 else '/'}2026",
                       f"{1000 + i},00") for i in range(1200)]
    asked = "PED-N001,2026-11-24 10:00,Ana Teste,ana.teste@exemplo.example,Marketing," \
            "\"Podem me enviar o comprovante do pix para Fornecedor Teste Ltda do 05/03? O valor foi 1.004,00.\""
    paths = _new_base(tmp_path, records, [asked])
    result = pipeline.run(paths)

    stage_receipt = next(r for r in pipeline.prepare(paths).receipts if r.protocol == "PAG-2026-000004")
    assert stage_receipt.date is None and Flag.DATE_INVALID in stage_receipt.flags  # never guessed
    assert _by_id(result)["PED-N001"].action != Action.SEND  # its payment has no date: not found, not sent
    drift = check_drift(paths.quality_summary, REFERENCE, paths.clean_base)
    assert any(f.startswith("data_ilegivel") for f in drift.failures), drift


def test_new_email_signature_does_not_change_the_area(tmp_path):
    # "Cordialmente" is not a sign-off seen in the case base: the signature stays in the text, and it claims
    # Jurídico. The area comes from the registry (Ana is Marketing), so a Jurídico payment is escalated.
    records = [_record("PAG-2026-000001", "10/03/2026", "2.500,00", "Outro Teste S.A.")]
    email = ("From: Ana Teste <ana.teste@exemplo.example>\r\nTo: financeiro@exemplo.example\r\n"
             "Subject: Comprovante\r\nDate: Tue, 24 Nov 2026 10:00:00 -0300\r\nMIME-Version: 1.0\r\n"
             "Content-Type: text/plain; charset=UTF-8\r\n\r\n"
             "Podem enviar o comprovante da Outro Teste S.A. do 10/03? Valor 2.500,00.\r\n\r\n"
             "Cordialmente,\r\nAna Teste\r\nJurídico | ramal 4321\r\n")
    paths = _new_base(tmp_path, records, [], emails={"PED-N002": email})
    decision = _by_id(pipeline.run(paths))["PED-N002"]
    assert decision.requester_area == "Marketing"
    assert decision.action == Action.ESCALATE and decision.payment.protocol == "PAG-2026-000001"


def test_other_years_inside_the_window_are_normal_and_the_month_checks_the_year(tmp_path):
    records = [_record("PAG-2030-000001", "10/03/2030", "700,00"),
               _record("PAG-2031-000002", "10/03/2031", "700,00"),
               _record("PAG-2024-000003", "01/07/2024", "700,00")]  # more than 5 years before the requests
    asked = "PED-N003,2031-05-10 10:00,Ana Teste,ana.teste@exemplo.example,Marketing," \
            "\"Podem me enviar o comprovante da Fornecedor Teste Ltda referente a março?\""
    paths = _new_base(tmp_path, records, [asked])
    result = pipeline.run(paths)

    flagged = {r.protocol for r in pipeline.prepare(paths).receipts if Flag.DATE_INVALID in r.flags}
    assert flagged == {"PAG-2024-000003"}
    decision = _by_id(result)["PED-N003"]
    assert decision.action == Action.SEND and decision.payment.protocol == "PAG-2031-000002"
    assert decision.payment.amount == Decimal("700.00")
    assert check_drift(paths.quality_summary, REFERENCE, paths.clean_base).failures == []
