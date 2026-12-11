"""Pure field normalizers. Each returns the canonical value, or None when the content is invalid
(the caller flags it). None of them guesses: an invalid date stays empty, it is not corrected."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal


def parse_date(value: str | dt.date | float | None) -> dt.date | None:
    """8 formats seen (dd/mm/aaaa, dd/mm/aa, ISO, dd-mon-aaaa, AAAAMMDD, Excel datetime and serial).
    An impossible date (month 13 or 00, 31/04, 30/02) returns None: day and month are never swapped,
    because the swap is a guess about the content (decided in "Desenho do código", V4)."""
    raise NotImplementedError


def parse_amount(value: str | float | None, layout: str) -> Decimal | None:
    """7 formats; fixed width is in cents. Zero or negative -> None (flag D11)."""
    raise NotImplementedError


def normalize_protocol(value: str | None) -> str | None:
    """PAG2026NNNNNN -> PAG-2026-NNNNNN; truncated or missing -> None (record is discarded)."""
    raise NotImplementedError


def normalize_cost_center(value: str | None, valid: set[str]) -> str | None:
    """Canonical CC-XXX-NN if it is in the table, else None (flag D12)."""
    raise NotImplementedError


def normalize_cnpj(value: str | None) -> str | None:
    """Digits only, letter O read as 0; wrong length -> None (flag D13). Prefix 99 is fictitious, not a defect."""
    raise NotImplementedError


def normalize_payment_method(value: str | None) -> str | None:
    """14 spellings -> PIX / TED / BOL."""
    raise NotImplementedError


def normalize_via(value: str | None) -> int:
    """'1', '1ª via', '2', '2ª via', <segundaVia>, via="2" -> 1 or 2."""
    raise NotImplementedError


def normalize_name(value: str) -> str:
    """Comparison key: no accents, lower case, punctuation removed, '&' -> 'e'. Also fixes mojibake."""
    raise NotImplementedError
