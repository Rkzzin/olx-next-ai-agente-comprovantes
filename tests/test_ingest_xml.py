"""v1, v2, mixed file, D1 recovery loses at most the broken record, D3 decode."""
from pathlib import Path

from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.xml_receipts import read_xml_file
from receipt_agent.models import Flag

FIX = Path(__file__).parent / "fixtures"


def _read(name):
    log = QualityLog()
    return {r.protocol: r for r in read_xml_file(FIX / name, log)}, log


def test_mixed_file_reads_both_layouts():
    recs, log = _read("xml_mixed.xml")
    assert list(recs) == ["PAG-2026-900001", "PAG-2026-900002", "PAG-2026-900003", "PAG-2026-900004"]
    v1 = recs["PAG-2026-900001"]
    assert (v1.layout, v1.date, v1.amount, v1.payment_method) == ("xml_v1", "05-jan-2026", "R$ 1.234,56", "Transf. TED")
    assert v1.payee_name == "Fornecedor Teste & Filhos Ltda"
    assert v1.cnpj == "00.000.001/0001-00"
    assert v1.account == "001/0001/12345-6" and v1.barcode is None
    assert v1.cost_center == "CC-TST-01" and v1.via == "1"
    assert v1.source.file == "xml_mixed.xml" and v1.source.line == 3
    assert recs["PAG-2026-900002"].via == "2" and recs["PAG-2026-900002"].barcode == "11112222333344445555"
    v2 = recs["PAG-2026-900003"]
    assert (v2.layout, v2.date, v2.amount, v2.payment_method) == ("xml_v2", "07/01/26", "R$ 500,00", "pix")
    assert v2.payee_name == "Fornecedor Teste & Filhos Ltda" and v2.cnpj == "00.000.001/0001-00"
    assert v2.account == "237/0002/99999-1" and v2.via == "1"
    assert recs["PAG-2026-900004"].via == "2" and recs["PAG-2026-900004"].barcode == "99998888777766665555"
    assert not any(r.flags for r in recs.values())
    assert log.counts[Flag.XML_RECOVERED] == 0


def test_broken_file_loses_only_the_truncated_record():
    recs, log = _read("xml_broken.xml")
    assert sorted(recs) == [f"PAG-2026-91000{i}" for i in range(1, 6)]
    # bare "&": representation, read without a flag
    assert recs["PAG-2026-910001"].payee_name == "Teste & Filhos Ltda"
    assert recs["PAG-2026-910001"].flags == frozenset()
    # unclosed <CC>: recovered, every field still in place
    r2 = recs["PAG-2026-910002"]
    assert r2.flags == {Flag.XML_RECOVERED}
    assert (r2.cost_center, r2.account, r2.amount) == ("CC-TST-02", "001/0001/22222-2", "200,00")
    # unclosed <tipo> in a v1 record
    r4 = recs["PAG-2026-910004"]
    assert r4.flags == {Flag.XML_RECOVERED}
    assert (r4.payment_method, r4.payee_name, r4.cost_center) == ("Pix", "Fornecedor Teste Ltda", "CC-TST-01")
    # records after the broken ones are untouched
    assert recs["PAG-2026-910005"].flags == frozenset()
    # the truncated tail is counted, never silent
    assert len(log.discards) == 1 and log.discards[0].flag == Flag.XML_RECOVERED
    assert log.details[(Flag.XML_RECOVERED, "e_comercial_sem_escape")] == 1
    assert log.files[("xml_broken.xml", "recuperados")] == 5  # all read record by record


def test_wrong_encoding_declaration_is_ignored():
    recs, log = _read("xml_wrong_decl.xml")
    assert recs["PAG-2026-920001"].payee_name == "Teste Comunicação Ltda"
    assert log.counts[Flag.XML_WRONG_ENCODING_DECL] == 1
