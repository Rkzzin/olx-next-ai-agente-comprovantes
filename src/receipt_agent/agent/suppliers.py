"""Supplier span as written -> registry suppliers, in the precedence decided in Matching:
identical > typo (fuzzy >= 85, only without an identical) > base name without suffix (exact, no fuzzy)
> partial contained in exactly one name (2+ words identify; one word searches but never sends) > none."""
from __future__ import annotations

import functools
import re

from rapidfuzz import fuzz, process

from receipt_agent.cleaning.normalize import normalize_name
from receipt_agent.config import FUZZY_MIN_SCORE
from receipt_agent.models import MatchKind, Registry, Supplier, SupplierMatch

_SUFFIX = re.compile(r"\s+(ltda|s\.?a\.?|me|epp|eireli)\.?$", re.I)
_TIE = 0.01  # fuzzy scores this close to the best count as the same distance


@functools.cache
def _keys(suppliers: tuple[Supplier, ...]) -> tuple[list[str], list[str]]:
    """Normalized full names and base names (suffix removed), in registry order."""
    full = [normalize_name(s.name) for s in suppliers]
    base = [normalize_name(_SUFFIX.sub("", s.name)) for s in suppliers]
    return full, base


def _sorted(suppliers) -> tuple[Supplier, ...]:
    return tuple(sorted(set(suppliers), key=lambda s: s.name))


def match_supplier(span: str, registry: Registry) -> SupplierMatch:
    key = normalize_name(span)
    if not key:
        return SupplierMatch(text=span, kind=MatchKind.NONE, suppliers=())
    suppliers = registry.suppliers
    full, base = _keys(suppliers)

    identical = [s for s, k in zip(suppliers, full) if k == key]
    if identical:
        return SupplierMatch(span, MatchKind.IDENTICAL, _sorted(identical), 100.0)

    hits = process.extract(key, full, scorer=fuzz.ratio, score_cutoff=FUZZY_MIN_SCORE, limit=None)
    if hits:
        best = hits[0][1]
        close = [suppliers[i] for _, score, i in hits if score >= best - _TIE]
        return SupplierMatch(span, MatchKind.TYPO, _sorted(close), round(best, 1))

    # no fuzzy here: on short names it swapped one supplier for another ("Oásis" -> "Cais")
    by_base = [s for s, b in zip(suppliers, base) if b == key]
    if by_base:
        return SupplierMatch(span, MatchKind.BASE_NAME, _sorted(by_base), 100.0)

    containing = [s for s, k in zip(suppliers, full) if f" {key} " in f" {k} "]
    if len(containing) == 1:
        words = [w for w in key.split() if w != "e"]
        kind = MatchKind.PARTIAL if len(words) >= 2 else MatchKind.PARTIAL_ONE_WORD
        return SupplierMatch(span, kind, tuple(containing), 0.0)
    return SupplierMatch(span, MatchKind.NONE, ())
