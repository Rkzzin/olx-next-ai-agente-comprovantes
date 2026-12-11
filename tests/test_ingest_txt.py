"""Three layouts, cp1252, D4 split or discard, D5, D6 discard, D7 discard."""
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.txt_receipts import read_txt_file
from receipt_agent.models import Flag

FIX = Path(__file__).parent / "fixtures"


def _read(path):
    log = QualityLog()
    return {r.protocol: r for r in read_txt_file(path, log)}, log


def test_semicolon_layout_with_header():
    recs, log = _read(FIX / "txt_semi.txt")
    r = recs["PAG-2026-930001"]
    assert (r.layout, r.date, r.amount, r.payee_name, r.cnpj) == (
        "txt_semi", "14/01/2026", "R$ 1.234,56", "Fornecedor Teste Ltda", "00.000.001/0001-00")
    assert (r.cost_center, r.payment_method, r.account, r.barcode, r.via) == (
        "CC-TST-01", "Transferência PIX", "001/0001/12345-6", None, "1")
    assert (r.source.file, r.source.line) == ("txt_semi.txt", 2)
    r2 = recs["PAG-2026-930002"]
    assert (r2.account, r2.barcode, r2.via) == (None, "11112222333344445555", "2ª via")


def test_glued_fields_split_when_unambiguous():
    recs, log = _read(FIX / "txt_semi.txt")
    assert (recs["PAG-2026-930003"].amount, recs["PAG-2026-930003"].payee_name) == (
        "R$ 2.000,00", "Fornecedor Teste Ltda")
    assert (recs["PAG-2026-930004"].payee_name, recs["PAG-2026-930004"].cnpj) == (
        "Outro Teste S.A.", "00.000.002/0001-00")
    assert recs["PAG-2026-930005"].date == "18-jan-2026"
    # representation fix: counted, no flag on the record
    assert all(not recs[p].flags for p in ("PAG-2026-930003", "PAG-2026-930004", "PAG-2026-930005"))
    assert log.details[(Flag.TXT_FIELDS_GLUED, "separado")] == 3


def test_two_missing_delimiters_are_discarded_and_counted():
    recs, log = _read(FIX / "txt_semi.txt")
    assert "PAG-2026-930006" not in recs
    assert log.details[(Flag.TXT_FIELDS_GLUED, "ambiguo_descartado")] == 1
    assert log.details[(Flag.TOTAL_LINE, "descartado")] == 1
    assert sorted(d.flag for d in log.discards) == [Flag.TXT_FIELDS_GLUED, Flag.TOTAL_LINE]
    assert len(recs) == 6


def test_ambiguous_glued_pair_is_kept_empty_and_flagged():
    # "20/01/2026" + "1.500,00" or "20/01/20" + "261.500,00": both fit, so neither is chosen
    recs, log = _read(FIX / "txt_semi.txt")
    r = recs["PAG-2026-930007"]
    assert (r.date, r.amount) == (None, None)
    assert (r.payee_name, r.cost_center) == ("Fornecedor Teste Ltda", "CC-TST-01")
    assert r.flags == {Flag.TXT_FIELDS_GLUED}
    assert log.details[(Flag.TXT_FIELDS_GLUED, "ambiguo_par_esvaziado")] == 1


def test_pipe_layout_and_extra_empty_field():
    recs, log = _read(FIX / "txt_pipe.txt")
    assert sorted(recs) == ["PAG-2026-940001", "PAG-2026-940002", "PAG-2026-940003"]
    r = recs["PAG-2026-940002"]
    assert (r.layout, r.date, r.payee_name, r.amount, r.payment_method, r.via, r.barcode) == (
        "txt_pipe", "21/01/2026", "Outro Teste S.A.", "99.90", "BOLETO", "2", "11112222333344445555")
    r3 = recs["PAG-2026-940003"]
    assert (r3.payee_name, r3.cnpj, r3.amount) == ("Fornecedor Teste Ltda", None, "10,00")
    assert log.details[(Flag.TXT_EXTRA_EMPTY_FIELD, "removido")] == 2
    assert [d.flag for d in log.discards] == [Flag.TOTAL_LINE]


def test_fixed_width_layout():
    recs, log = _read(FIX / "txt_fixed.txt")
    r = recs["PAG2026950001"]
    assert (r.layout, r.date, r.amount, r.cnpj, r.payee_name, r.cost_center, r.payment_method, r.via) == (
        "txt_fixed", "20260123", "0000000123456", "00000001000100", "FORNECEDOR TESTE LTDA", "CC-TST-01", "PIX", "1")
    assert recs["PAG2026950002"].date is None  # blank date stays blank
    assert recs["PAG2026950003"].amount == "-000000050000"  # sign kept, cleaning flags it
    assert "PAG2026950004" not in recs  # truncated before the protocol ends
    assert sorted(d.flag for d in log.discards) == [Flag.FIXED_WIDTH_TRUNCATED, Flag.TOTAL_LINE]


def test_cp1252_file_is_decoded(tmp_path):
    p = tmp_path / "legado.txt"
    line = "PAG-2026-960001;2026-02-01;10,00;Teste Comunicação Ltda;00.000.003/0001-00;CC-TST-01;Transferência PIX;001/0001/1-1;1\r\n"
    p.write_bytes(line.encode("cp1252"))
    recs, log = _read(p)
    assert recs["PAG-2026-960001"].payee_name == "Teste Comunicação Ltda"
    assert recs["PAG-2026-960001"].payment_method == "Transferência PIX"
    assert log.counts[Flag.TXT_CP1252] == 1
