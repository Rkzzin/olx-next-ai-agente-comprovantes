"""Pure field normalizers. Each returns the canonical value, or None when the content is invalid
(the caller flags it). None of them guesses: an invalid date stays empty, it is not corrected.

Representation vs content ("Política de defeitos de dados"): a format change that keeps the value
(\"26/02/26\" -> 2026-02-26, \"R$ 1.234,56\" -> 1234.56, cents in the fixed width, \"CCFIN06\" -> CC-FIN-06,
letter O in a CNPJ) is representation. Anything that would pick a different value (swapping day and
month, rounding, filling a missing field) is content and never happens here.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from decimal import Decimal, InvalidOperation

MONTHS_PT = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
             "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
EXCEL_EPOCH = dt.date(1899, 12, 30)
EXCEL_SERIAL_RANGE = (20000, 80000)  # 1954..2119: anything else is not a date serial (e.g. a TOTAL sum)
CENT = Decimal("0.01")

_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2})?)?")
_BR = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})")
_MON = re.compile(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})")
_COMPACT = re.compile(r"(\d{4})(\d{2})(\d{2})")


def date_parts(value: str) -> tuple[int, int, int] | None:
    """(year, month, day) as written, without checking that the date exists."""
    s = value.strip()
    if m := _ISO.fullmatch(s):
        return int(m[1]), int(m[2]), int(m[3])
    if m := _BR.fullmatch(s):
        year = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        return year, int(m[2]), int(m[1])
    if m := _MON.fullmatch(s):
        month = MONTHS_PT.get(m[2].lower())
        return (int(m[3]), month, int(m[1])) if month else None
    if m := _COMPACT.fullmatch(s):
        return int(m[1]), int(m[2]), int(m[3])
    return None


def _make_date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_date(value: str | dt.date | float | None) -> dt.date | None:
    """8 formats seen (dd/mm/aaaa, dd/mm/aa, ISO, dd-mon-aaaa, AAAAMMDD, Excel datetime and serial).
    An impossible date (month 13 or 00, 31/04, 30/02) returns None: day and month are never swapped,
    because the swap is a guess about the content (decided in \"Desenho do código\", V4)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, (int, float)):
        if float(value).is_integer() and EXCEL_SERIAL_RANGE[0] <= value <= EXCEL_SERIAL_RANGE[1]:
            return EXCEL_EPOCH + dt.timedelta(days=int(value))
        return None
    parts = date_parts(str(value))
    return _make_date(*parts) if parts else None


def date_if_day_month_swapped(value: object) -> dt.date | None:
    """For the quality report only: the date this impossible value would become if day and month
    were swapped. The run never uses it (V4); it lists these records for the finance team."""
    if not isinstance(value, str) or parse_date(value) is not None:
        return None
    parts = date_parts(value)
    if not parts:
        return None
    year, month, day = parts
    return _make_date(year, day, month)


_BR_AMOUNT = re.compile(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{1,2}")
_DOT_AMOUNT = re.compile(r"-?\d+(?:\.\d{1,2})?")


def parse_amount_signed(value: str | float | None, layout: str) -> Decimal | None:
    """The amount as written, sign kept (so the caller can tell zero/negative from garbage)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Decimal(repr(value)).quantize(CENT)
    s = str(value).strip().replace("R$", "").replace(" ", "")
    if not s:
        return None
    if layout == "txt_fixed":
        if re.fullmatch(r"-?\d+", s):
            return (Decimal(int(s)) / 100).quantize(CENT)
        return None
    try:
        if _BR_AMOUNT.fullmatch(s):
            return Decimal(s.replace(".", "").replace(",", ".")).quantize(CENT)
        if _DOT_AMOUNT.fullmatch(s):
            return Decimal(s).quantize(CENT)
    except InvalidOperation:
        return None
    return None


def parse_amount(value: str | float | None, layout: str) -> Decimal | None:
    """7 formats; fixed width is in cents. Zero or negative -> None (flag D11)."""
    amount = parse_amount_signed(value, layout)
    return amount if amount is not None and amount > 0 else None


_PROTOCOL = re.compile(r"PAG-?(\d{4})-?(\d{6})")


def normalize_protocol(value: str | None) -> str | None:
    """PAG2026NNNNNN -> PAG-2026-NNNNNN; truncated or missing -> None (record is discarded)."""
    if not isinstance(value, str):
        return None
    m = _PROTOCOL.fullmatch(value.strip().upper())
    return f"PAG-{m[1]}-{m[2]}" if m else None


_COST_CENTER = re.compile(r"(?:CC-?)?([A-Z]{2,3})-?(\d{2})")


def normalize_cost_center(value: str | None, valid: set[str]) -> str | None:
    """Canonical CC-XXX-NN if it is in the table, else None (flag D12).
    Missing prefix, missing hyphens and lower case are representation ("FIN-06" -> CC-FIN-06);
    a code that is not in the table (CC-FIN-97) or truncated (CC-FI) is not repaired."""
    if not isinstance(value, str):
        return None
    m = _COST_CENTER.fullmatch(value.strip().upper())
    if not m:
        return None
    code = f"CC-{m[1]}-{m[2]}"
    return code if code in valid else None


def normalize_cnpj(value: str | None) -> str | None:
    """Digits only, letter O read as 0; wrong length -> None (flag D13). Prefix 99 is fictitious, not a defect."""
    if not isinstance(value, str):
        return None
    s = value.strip().upper().replace("O", "0")
    if not re.fullmatch(r"[\d./\- ]+", s):
        return None
    digits = re.sub(r"\D", "", s)
    return digits if len(digits) == 14 else None


def _ascii_lower(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).lower()


def normalize_payment_method(value: str | None) -> str | None:
    """14 spellings -> PIX / TED / BOL."""
    if not isinstance(value, str):
        return None
    s = _ascii_lower(fix_mojibake(value))
    words = re.findall(r"[a-z]+", s)
    if "pix" in words:
        return "PIX"
    if "ted" in words or (words and words[0].startswith("transf")):
        return "TED"
    if any(w.startswith("bol") for w in words):
        return "BOL"
    return None


def normalize_via(value: str | None) -> int:
    """'1', '1ª via', '2', '2ª via', <segundaVia>, via=\"2\" -> 1 or 2. Missing means the original (1)."""
    if value is None:
        return 1
    s = str(value).strip()
    return 2 if s.startswith("2") else 1


def fix_mojibake(value: str) -> str:
    """UTF-8 bytes read as cp1252/latin-1 ("ComÃ©rcio") back to the intended text. Left as is when the
    round trip fails, so a legitimate "Ã" is never damaged."""
    if not value or ("Ã" not in value and "Â" not in value):
        return value
    for codec in ("cp1252", "latin-1"):
        try:
            return value.encode(codec).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return value


def normalize_name(value: str) -> str:
    """Comparison key: no accents, lower case, punctuation removed, '&' -> 'e'. Also fixes mojibake."""
    s = _ascii_lower(fix_mojibake(value or "")).replace("&", " e ")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
