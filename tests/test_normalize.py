"""Every date/amount/protocol/CC/CNPJ/method/via format; invalid -> None, never guessed."""
import datetime as dt
from decimal import Decimal

import pytest

from receipt_agent.cleaning import normalize as n

D = dt.date


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("14/01/2026", D(2026, 1, 14)),
        ("14/01/26", D(2026, 1, 14)),
        ("2026-01-14", D(2026, 1, 14)),
        ("14-jan-2026", D(2026, 1, 14)),
        ("07-FEV-2026", D(2026, 2, 7)),
        ("20260114", D(2026, 1, 14)),
        (dt.datetime(2026, 1, 14, 0, 0), D(2026, 1, 14)),
        (D(2026, 1, 14), D(2026, 1, 14)),
        (46036, D(2026, 1, 14)),  # Excel serial
        (46036.0, D(2026, 1, 14)),
        ("  14/01/2026 ", D(2026, 1, 14)),
    ],
)
def test_parse_date_formats(raw, expected):
    assert n.parse_date(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [None, "", "   ", "2026-13-07", "2026-04-31", "31/04/2026", "30/02/2026", "07/00/2026",
     "09-xxx-2026", "20261332", "abc", 123.45, 17519830.52, True],
)
def test_parse_date_invalid_is_none(raw):
    assert n.parse_date(raw) is None


def test_impossible_date_is_never_swapped():
    # 05/13/2026 would be valid as 13/05, but the swap is a guess: it stays None.
    assert n.parse_date("05/13/2026") is None
    assert n.date_if_day_month_swapped("05/13/2026") == D(2026, 5, 13)
    assert n.date_if_day_month_swapped("2026-13-05") == D(2026, 5, 13)
    assert n.date_if_day_month_swapped("24/13/2026") is None  # impossible both ways
    assert n.date_if_day_month_swapped("14/01/2026") is None  # already valid: nothing to report
    assert n.date_if_day_month_swapped(None) is None


@pytest.mark.parametrize(
    "raw, layout, expected",
    [
        ("R$ 1.234,56", "xml_v1", Decimal("1234.56")),
        ("1.234,56", "txt_semi", Decimal("1234.56")),
        ("1234,56", "txt_pipe", Decimal("1234.56")),
        ("1234.56", "xml_v2", Decimal("1234.56")),
        ("R$ 319.878,00", "xlsx", Decimal("319878.00")),
        ("R$993,31", "xml_v1", Decimal("993.31")),
        ("0000000592666", "txt_fixed", Decimal("5926.66")),
        (12004.41, "xlsx", Decimal("12004.41")),
        (1219, "xlsx", Decimal("1219.00")),
        ("1234", "txt_semi", Decimal("1234.00")),
    ],
)
def test_parse_amount_formats(raw, layout, expected):
    assert n.parse_amount(raw, layout) == expected


@pytest.mark.parametrize(
    "raw, layout",
    [(None, "xml_v1"), ("", "txt_semi"), ("R$ 0,00", "xlsx"), ("R$ -5.690,62", "xlsx"), (0, "xlsx"),
     ("-000002407127", "txt_fixed"), ("1.234", "txt_semi"), ("12a,00", "txt_semi"), ("12,5,00", "txt_semi")],
)
def test_parse_amount_invalid_is_none(raw, layout):
    assert n.parse_amount(raw, layout) is None


def test_parse_amount_signed_tells_zero_from_garbage():
    assert n.parse_amount_signed("R$ -5.690,62", "xlsx") == Decimal("-5690.62")
    assert n.parse_amount_signed("-000002407127", "txt_fixed") == Decimal("-24071.27")
    assert n.parse_amount_signed("12a,00", "txt_semi") is None


@pytest.mark.parametrize(
    "raw, expected",
    [("PAG-2026-000123", "PAG-2026-000123"), ("PAG2026000123", "PAG-2026-000123"),
     (" PAG2026000123 ", "PAG-2026-000123"), ("PAG20", None), ("PAG2026", None), ("", None), (None, None),
     ("TOTAL", None), (17519830.52, None), ("PAG-2026-12345", None)],
)
def test_normalize_protocol(raw, expected):
    assert n.normalize_protocol(raw) == expected


VALID_CC = {"CC-FIN-06", "CC-RH-01", "CC-RH-02"}


@pytest.mark.parametrize(
    "raw, expected",
    [("CC-FIN-06", "CC-FIN-06"), ("cc-fin-06", "CC-FIN-06"), ("CCFIN06", "CC-FIN-06"), ("FIN-06", "CC-FIN-06"),
     ("RH-01", "CC-RH-01"), ("CCRH01", "CC-RH-01"), ("CC-FIN-97", None), ("CC-FI", None), ("CC-RH-0", None),
     ("", None), (None, None), (9032287.44, None)],
)
def test_normalize_cost_center(raw, expected):
    assert n.normalize_cost_center(raw, VALID_CC) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("00.123.456/0001-00", "00123456000100"), ("00.1O3.456/0001-00", "00103456000100"),
     ("00.123.456/ 0001-00", "00123456000100"), ("00123456000100", "00123456000100"),
     ("00.123.456/0001-0", None), ("", None), (None, None), (16523843.56, None)],
)
def test_normalize_cnpj(raw, expected):
    assert n.normalize_cnpj(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("PIX", "PIX"), ("pix", "PIX"), ("Pix", "PIX"), ("Transferência PIX", "PIX"), ("TED", "TED"),
     ("ted", "TED"), ("Transf. TED", "TED"), ("Boleto", "BOL"), ("BOLETO", "BOL"), ("Bol.", "BOL"),
     ("boleto bancário", "BOL"), ("BOL", "BOL"), ("cheque", None), (None, None), ("TOTAL", None)],
)
def test_normalize_payment_method(raw, expected):
    assert n.normalize_payment_method(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("1", 1), ("2", 2), ("1ª via", 1), ("2ª via", 2), (" 2 ", 2), (2, 2), (None, 1), ("", 1)],
)
def test_normalize_via(raw, expected):
    assert n.normalize_via(raw) == expected


def test_normalize_name_is_a_comparison_key():
    assert n.normalize_name("Teste & Filhos Comércio S.A.") == "teste e filhos comercio s a"
    assert n.normalize_name("  TESTE  &  FILHOS COMERCIO S.A. ") == "teste e filhos comercio s a"
    assert n.normalize_name("Teste ComÃ©rcio Ltda") == "teste comercio ltda"  # mojibake


def test_fix_mojibake_only_touches_mojibake():
    assert n.fix_mojibake("Teste ComÃ©rcio Ltda") == "Teste Comércio Ltda"
    assert n.fix_mojibake("Teste Comércio Ltda") == "Teste Comércio Ltda"
    assert n.fix_mojibake("Ãtico Teste") == "Ãtico Teste"  # not decodable: left as is
