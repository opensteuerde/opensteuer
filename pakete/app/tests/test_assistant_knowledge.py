"""The search index over questions, explanations, form lines, rule values, refusals and tips."""

from __future__ import annotations

import re

import pytest
from opensteuer_app.assist import knowledge
from opensteuer_app.assist.knowledge import WORTH_CHECKING, index_of
from opensteuer_app.catalogue import available_years
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr


@pytest.mark.parametrize(
    "words, kind, name",
    [
        ("Wie hoch ist der Grundfreibetrag?", "parameter", "tariff.basic_allowance"),
        ("Pendlerpauschale je Kilometer", "parameter", "employment.commuting_allowance_tiers"),
        ("Was ist der Sparer-Pauschbetrag", "parameter", "capital.saver_allowance"),
        ("Zahl ich Soli?", "node", "solidarity_surcharge"),
        ("Kosten für die Kita", "question", "child.{child}.childcare_costs"),
        ("arbeitszimer", "question", "src.{source}.home_office_room"),
        ("Homeoffice", "section", "home_office"),
        ("Gewerkschaft", "question", "src.{source}.union_fees"),
        ("Was ist das zu versteuernde Einkommen?", "node", "taxable_income"),
    ],
)
def test_finds_the_passage(words: str, kind: str, name: str) -> None:
    assert (kind, name) in [(p.kind, p.id) for p in index_of(2026).search(words)]


def test_form_lines_are_found_when_asked_for() -> None:
    found = index_of(2025).search("Welche Zeile für den Bruttoarbeitslohn in Anlage N?")
    assert "form" in [passage.kind for passage in found]


def test_nothing_is_found_for_foreign_words() -> None:
    assert index_of(2026).search("Quantenphysik Zebrastreifen") == []
    assert index_of(2026).search("Was ist das?") == []


@pytest.mark.parametrize("year", available_years())
def test_every_value_has_a_citation_and_comes_from_the_rule_files(year: int) -> None:
    index = index_of(year)
    values = [p for p in index.passages if p.kind == "parameter"]
    assert len(values) > 80
    english = re.compile(r"\b(the|of|and|with|to|practice|version)\b")
    assert not [p.citation for p in values if english.search(p.citation or "")]
    assert all(p.citation for p in values)
    basic = index.get("parameter", "tariff.basic_allowance")
    assert basic is not None
    amount = lade_regeljahr(year).einkommensteuer.zonen[0].bis
    assert f"{amount:,}".replace(",", ".") in basic.body
    parameters = load_parameters(year)
    for passage in values:
        if not passage.id.startswith("tariff."):
            assert passage.checked == parameters.get(passage.id).checked


def test_named_values_exist() -> None:
    known = {key for year in available_years() for key in load_parameters(year).items}
    texts = knowledge._knowledge_texts()
    for part in ("parameters", "units", "rows"):
        assert set(texts[part]) <= known


def test_unchecked_tips_are_never_facts() -> None:
    tips = [p for p in index_of(2026).passages if p.kind == "tip"]
    assert {p.checked for p in tips} == {True, False}
    for tip in tips:
        assert tip.url is not None
        if not tip.checked:
            assert tip.body.startswith(WORTH_CHECKING)
            assert not re.search(r"\d", tip.body)
            assert tip.citation is None


def test_no_placeholder_gets_out() -> None:
    for passage in index_of(2026).passages:
        assert not re.search(r"\{[a-z_]+\}", passage.title + passage.body)
