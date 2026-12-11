"""RawReceipt -> Receipt: flags only when the reader must know, discard only without a protocol."""
import datetime as dt
from decimal import Decimal

from receipt_agent.cleaning.receipts import clean_receipt
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Flag, RawReceipt, SourceRef


def raw(**over):
    base = dict(layout="txt_semi", source=SourceRef("teste.txt", line=1), protocol="PAG-2026-000001",
                date="14/01/2026", amount="R$ 1.234,56", payee_name="Fornecedor Teste Ltda",
                cnpj="00.000.001/0001-00", cost_center="CC-TST-01", payment_method="Pix",
                account="001/0001/12345-6", barcode=None, via="1")
    base.update(over)
    return RawReceipt(**base)


def clean(registry, **over):
    log = QualityLog()
    return clean_receipt(raw(**over), registry, log), log


def test_clean_record_has_no_flags(registry):
    r, log = clean(registry)
    assert (r.protocol, r.date, r.amount, r.cnpj, r.cost_center, r.payment_method, r.via) == (
        "PAG-2026-000001", dt.date(2026, 1, 14), Decimal("1234.56"), "00000001000100", "CC-TST-01", "PIX", 1)
    assert r.flags == frozenset()
    assert log.counts[Flag.PAYMENT_METHOD_VARIANT] == 1  # "Pix" -> PIX is only counted


def test_representation_fixes_are_counted_not_flagged(registry):
    r, log = clean(registry, protocol="PAG2026000001", cost_center="cctst01", via="2ª via")
    assert (r.protocol, r.cost_center, r.via) == ("PAG-2026-000001", "CC-TST-01", 2)
    assert r.flags == frozenset()
    assert log.details[(Flag.PROTOCOL_MALFORMED, "sem_hifen")] == 1
    assert log.details[(Flag.COST_CENTER_INVALID, "grafia_corrigida")] == 1


def test_no_protocol_is_the_only_discard(registry):
    for value, detail in ((None, "ausente"), ("PAG20", "truncado"), ("XYZ", "malformado")):
        r, log = clean(registry, protocol=value)
        assert r is None
        assert [d.flag for d in log.discards] == [Flag.PROTOCOL_MALFORMED]
        assert log.details[(Flag.PROTOCOL_MALFORMED, detail)] == 1


def test_impossible_date_stays_empty_and_is_listed_when_a_swap_would_fit(registry):
    r, log = clean(registry, date="05/13/2026")
    assert r.date is None and Flag.DATE_INVALID in r.flags
    assert log.date_swap == [SourceRef("teste.txt", line=1)]
    r, log = clean(registry, date="24/13/2026")
    assert r.date is None and log.date_swap == []


def test_date_outside_2026_is_kept_and_flagged(registry):
    r, log = clean(registry, date="14/01/27")
    assert r.date == dt.date(2027, 1, 14) and Flag.DATE_INVALID in r.flags


def test_bad_amount_cc_and_cnpj_become_empty_with_flags(registry):
    r, log = clean(registry, amount="R$ -5,00", cost_center="CC-TST-97", cnpj="00.000.001/0001-0")
    assert (r.amount, r.cost_center, r.cnpj) == (None, None, None)
    assert {Flag.AMOUNT_INVALID, Flag.COST_CENTER_INVALID, Flag.CNPJ_INVALID} <= r.flags
    assert log.details[(Flag.AMOUNT_INVALID, "zero_ou_negativo")] == 1
    assert log.details[(Flag.COST_CENTER_INVALID, "fora_da_tabela")] == 1


def test_cnpj_letter_o_and_unknown_cnpj_are_kept_and_flagged(registry):
    r, log = clean(registry, cnpj="00.OOO.001/0001-00")
    assert r.cnpj == "00000001000100" and Flag.CNPJ_INVALID in r.flags
    r, log = clean(registry, cnpj="00.000.099/0001-00")
    assert r.cnpj == "00000099000100" and log.details[(Flag.CNPJ_INVALID, "fora_do_cadastro")] == 1


def test_payee_different_from_registry_is_flagged_not_changed(registry):
    r, _ = clean(registry, payee_name="Fornecedr Teste Ltda")
    assert r.payee_name == "Fornecedr Teste Ltda" and Flag.PAYEE_DIFFERS in r.flags
    r, _ = clean(registry, payee_name="FORNECEDOR  TESTE LTDA")  # case and spaces: same name
    assert r.payee_name == "FORNECEDOR TESTE LTDA" and Flag.PAYEE_DIFFERS not in r.flags


def test_mojibake_is_repaired(registry):
    r, log = clean(registry, payee_name="Teste ComunicaÃ§Ã£o Ltda", cnpj="00.000.003/0001-00")
    assert r.payee_name == "Teste Comunicação Ltda" and Flag.PAYEE_DIFFERS not in r.flags
    assert log.details[(Flag.TXT_CP1252, "mojibake_corrigido")] == 1


def test_barcode_and_account_are_kept_only_in_their_fields(registry):
    r, _ = clean(registry, account=None, barcode="1111", payment_method="Bol.")
    assert (r.account, r.barcode, r.payment_method) == (None, "1111", "BOL")
