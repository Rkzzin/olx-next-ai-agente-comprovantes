"""Header on rows 1-5, alias variants, TOTAL row, continuation sheet, aux sheet without header."""
import datetime as dt

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.xlsx_receipts import read_xlsx_file
from receipt_agent.models import Flag


def test_reads_every_sheet_by_header_aliases(xlsx_file):
    log = QualityLog()
    recs = {r.protocol: r for r in read_xlsx_file(xlsx_file, log)}
    assert sorted(recs) == ["PAG-2026-970001", "PAG-2026-970002", "PAG-2026-970003"]
    r1 = recs["PAG-2026-970001"]
    assert r1.layout == "xlsx"
    assert (r1.date, r1.amount, r1.payee_name, r1.cnpj) == (
        dt.datetime(2026, 1, 20), 1234.56, "Fornecedor Teste Ltda", "00.000.001/0001-00")
    assert (r1.cost_center, r1.payment_method, r1.account, r1.via) == ("CC-TST-01", "Pix", "001/0001/12345-6", "1ª via")
    assert (r1.source.file, r1.source.sheet, r1.source.line) == ("Pagamentos teste (cópia).xlsx", "Jan-26", 4)
    r2 = recs["PAG-2026-970002"]
    assert (r2.date, r2.amount, r2.barcode, r2.account, r2.via) == (46042, "R$ 99,90", "11112222333344445555", None, "2ª via")
    r3 = recs["PAG-2026-970003"]
    assert (r3.source.sheet, r3.source.line, r3.date) == ("Jan-26'", 2, "21/01/2026")


def test_total_blank_and_aux_are_counted(xlsx_file):
    log = QualityLog()
    list(read_xlsx_file(xlsx_file, log))
    assert [d.flag for d in log.discards] == [Flag.TOTAL_LINE]
    assert log.details[(Flag.XLSX_HEADER_VARIANT, "aba_sem_cabecalho")] == 1
    assert log.details[(Flag.XLSX_HEADER_VARIANT, "cabecalho_linha_3")] == 1
    assert log.details[(Flag.XLSX_HEADER_VARIANT, "linha_em_branco")] == 1


def test_unrecognised_header_with_protocols_stops_the_run(tmp_path):
    import pytest
    from receipt_agent.ingest.xlsx_receipts import UnrecognisedHeaderError
    from conftest import write_new_header_xlsx
    path = write_new_header_xlsx(tmp_path / "Pagamentos 02-2027.xlsx")
    with pytest.raises(UnrecognisedHeaderError) as exc:
        list(read_xlsx_file(path, QualityLog()))
    message = str(exc.value)
    assert "Pagamentos 02-2027.xlsx" in message and "Fev-27" in message
    assert "cabeçalho não reconhecido" in message and "HEADER_ALIASES" in message


def test_sheet_without_header_and_without_protocols_is_only_counted(xlsx_file):
    log = QualityLog()
    list(read_xlsx_file(xlsx_file, log))  # the "aux" sheet: no header, no protocol-like cell
    assert log.details[(Flag.XLSX_HEADER_VARIANT, "aba_sem_cabecalho")] == 1
