"""Supplier precedence decided in Matching: identical > typo > base name > partial; one word never sends.

Synthetic names only (AGENTS.md). "Rasa Teste" -> "Casa Teste Ltda" is the shape of the real bug the
prototype had (a short name without suffix fuzzy-matched to another supplier).
"""
import pytest

from receipt_agent.agent.suppliers import match_supplier
from receipt_agent.models import MatchKind, Registry, Supplier


@pytest.fixture
def reg() -> Registry:
    names = ["Fornecedor Teste Ltda", "Outro Teste S.A.", "Casa Teste Ltda", "Grupo Alfa Teste Ltda",
             "Unico ME", "Beta Sistemas Ltda", "Beta Sistemaz Ltda", "Gama & Filhos Ltda"]
    return Registry(cost_centers={}, requesters=(),
                    suppliers=tuple(Supplier(n, f"{i:014d}", "CC-TST-01") for i, n in enumerate(names)))


def names(m):
    return [s.name for s in m.suppliers]


def test_identical_name_wins(reg):
    m = match_supplier("Fornecedor Teste Ltda", reg)
    assert (m.kind, names(m)) == (MatchKind.IDENTICAL, ["Fornecedor Teste Ltda"])


def test_identical_ignores_accents_case_and_ampersand(reg):
    m = match_supplier("GAMA E FILHOS LTDA", reg)
    assert (m.kind, names(m)) == (MatchKind.IDENTICAL, ["Gama & Filhos Ltda"])


def test_typo_matches_only_by_fuzzy_score(reg):
    m = match_supplier("Fornecedr Teste Ltda", reg)
    assert (m.kind, names(m)) == (MatchKind.TYPO, ["Fornecedor Teste Ltda"])
    assert m.score >= 85


def test_typo_tie_keeps_every_closest_supplier(reg):
    m = match_supplier("Beta Sistemax Ltda", reg)  # one letter from two different suppliers
    assert m.kind == MatchKind.TYPO
    assert names(m) == ["Beta Sistemas Ltda", "Beta Sistemaz Ltda"]


def test_base_name_without_suffix_matches_exactly(reg):
    m = match_supplier("Unico", reg)
    assert (m.kind, names(m)) == (MatchKind.BASE_NAME, ["Unico ME"])


def test_base_name_never_fuzzy(reg):
    # "rasa teste" is one letter from the base name "casa teste": it must not become Casa Teste Ltda
    m = match_supplier("Rasa Teste", reg)
    assert m.kind == MatchKind.NONE
    assert m.suppliers == ()


def test_partial_with_two_words_in_a_single_supplier(reg):
    m = match_supplier("Alfa Teste", reg)
    assert (m.kind, names(m)) == (MatchKind.PARTIAL, ["Grupo Alfa Teste Ltda"])


def test_partial_with_one_word_only_searches(reg):
    m = match_supplier("Alfa", reg)
    assert (m.kind, names(m)) == (MatchKind.PARTIAL_ONE_WORD, ["Grupo Alfa Teste Ltda"])


def test_partial_in_several_suppliers_is_no_match(reg):
    assert match_supplier("Teste", reg).kind == MatchKind.NONE


def test_unknown_and_empty(reg):
    assert match_supplier("Delta Inexistente Ltda", reg).kind == MatchKind.NONE
    assert match_supplier("", reg).kind == MatchKind.NONE


def test_span_is_kept_as_written(reg):
    assert match_supplier("Unico", reg).text == "Unico"
