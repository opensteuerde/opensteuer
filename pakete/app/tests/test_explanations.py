"""The explanations: complete, plain, true to the rule files, and found by the assistant."""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from conftest import employee
from fastapi.testclient import TestClient
from opensteuer_app import explanations
from opensteuer_app.assist.knowledge import index_of
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.explanations import explanations_of, raw_terms, references_of
from opensteuer_app.overview import _CREDITS, _INCOME_NODES
from steuerkern.parameters import ParameterMissing, load_parameters
from steuerkern.regeln import lade_regeljahr
from steuerkern.tarif import einkommensteuer_tarif

TERMS = raw_terms()
PARTS = ("what", "example", "you")
YEARS = available_years()
_PARAGRAPH = re.compile(r"§ ?(\d+[a-z]*)")


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\b(Nr|Abs|bzw|\d{1,2})\. ", r"\1 ", text)
    return [s for s in re.split(r"(?<=[.!?])\s+|(?<=[.!?][“\"])\s+", text) if s]


@pytest.mark.parametrize("year", YEARS)
def test_every_text_is_filled_in_and_short(year: int) -> None:
    shown = explanations_of(year)
    assert 40 <= len(shown["terms"]) <= 70
    for term in shown["terms"]:
        for part in PARTS:
            text = term[part]
            assert "{" not in text and "}" not in text, term["id"]
            sentences = _sentences(text)
            assert 1 <= len(sentences) <= 4, (term["id"], part, len(sentences))
            too_long = [s for s in sentences if len(s.split()) > 24]
            assert not too_long, (term["id"], part, too_long)
            assert text.endswith((".", "“")), (term["id"], part)
        assert re.search(r"\d|\b(zwei|acht)\b", term["example"]), f"{term['id']}: an example needs a number"
        assert len(term["plain"]) <= 60, term["id"]


@pytest.mark.parametrize("name", TERMS)
def test_no_amount_of_the_law_is_typed_in(name: str) -> None:
    """Amounts typed by hand belong to invented examples; what a rule says comes from the rule files."""
    term = TERMS[name]
    for text in (term.plain, term.what, term.you):
        bare = re.sub(r"\{[^{}]*\}", "", text)
        assert not re.search(r"\d[\d.,]* ?(€|Euro|%|Prozent)", bare.replace("bei 0 €", "")), (name, bare)


@pytest.mark.parametrize("name", TERMS)
def test_the_law_of_every_value_is_named(name: str) -> None:
    term = TERMS[name]
    named = set(_PARAGRAPH.findall(re.sub(r"und |, ", "§ ", term.law))) | set(_PARAGRAPH.findall(term.law))
    assert named, name
    for reference in references_of(term.what + term.example + term.you):
        file, value = reference.split(".")[:2]
        if file in ("tariff", "case"):
            continue
        for year in YEARS:
            citation = load_parameters(year).get(f"{file}.{value}").citation
            cited = _PARAGRAPH.findall(citation)
            assert cited and set(cited) & named, (name, reference, citation)


def test_nodes_questions_and_words_exist_once() -> None:
    nodes = [node for term in TERMS.values() for node in term.nodes]
    asks = [ask for term in TERMS.values() for ask in term.asks]
    words = [word.lower() for term in TERMS.values() for word in (term.words or (term.term,))]
    for found in (nodes, asks, words):
        assert len(found) == len(set(found))
    known_nodes: set[str] = set()
    known_asks: set[str] = set()
    for year in YEARS:
        catalogue = load_catalogue(year)
        known_nodes |= set(catalogue.nodes)
        known_asks |= {entry.key for entry in catalogue.entries} | {screen.id for screen in catalogue.screens}
        known_asks |= {topic.id for topic in catalogue.topics}
    assert set(nodes) <= known_nodes
    assert set(asks) <= known_asks


def test_every_line_of_the_calculation_has_an_explanation() -> None:
    explained = {node for term in TERMS.values() for node in term.nodes}
    lines = {
        *_INCOME_NODES,
        *_CREDITS,
        "foreign_tax_deduction",
        "capital_income_in_sum",
        "sum_of_income",
        "old_age_relief",
        "single_parent_relief",
        "farm_allowance",
        "total_income",
        "excess_health_refund",
        "loss_deduction",
        "special_expenses",
        "extraordinary_burdens",
        "monument_deduction",
        "riester_deduction",
        "hardship_relief",
        "child_allowances",
        "taxable_income",
        "tariff_tax",
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
        "household_reduction",
        "energy_reduction",
        "inheritance_tax_relief",
        "riester_allowance_addition",
        "child_benefit_addition",
        "capital_flat_tax",
        "assessed_income_tax",
        "solidarity_surcharge",
        "church_tax",
        "balance",
    }
    assert lines - explained == set()


@pytest.mark.parametrize("year", YEARS)
def test_figures_come_from_the_rules(year: int) -> None:
    figures = explanations_of(year)["figures"]
    rules = lade_regeljahr(year)
    assert Decimal(figures["steps"]["basic"]) == rules.einkommensteuer.zonen[0].bis
    for case in figures["steps"]["cases"]:
        amounts = {name: Decimal(value) for name, value in case.items()}
        # The picture shows these lines as a sum, so they have to be one.
        rest = amounts["wages"] - amounts["work_expenses"] - amounts["special_expenses"]
        assert rest == amounts["taxable_income"]
        assert amounts["tariff_tax"] == _tax(year, amounts["taxable_income"])
    back = [Decimal(point["back"]) for point in figures["hundred"]]
    assert back == sorted(back)
    assert back[0] == 0 and back[-1] == 42
    assert all(Decimal(p["back"]) + Decimal(p["rest"]) == 100 for p in figures["hundred"])
    flat = Decimal(str(load_parameters(year).get("employment.employee_lump_sum").value))
    assert Decimal(figures["flat"]["amount"]) == flat
    for point in figures["flat"]["points"]:
        assert Decimal(point["spent"]) - flat == Decimal(point["extra"]) - Decimal(point["missing"])


def _tax(year: int, income: Decimal) -> Decimal:
    from steuerkern.geld import Euro

    return einkommensteuer_tarif(Euro(income), lade_regeljahr(year)).betrag


@pytest.mark.parametrize(
    "text",
    [
        "{= 100 - 200}",  # less than nothing
        "{= 100 / 3}",  # not a whole cent
        "{= 1.5 * 2}",  # no decimals in the text
        "{= employment.no_such_value}",
        "{param:church-tax.church_tax_rates.BY|%}",  # not checked against the law
        "{param:burdens.disability_lump_sums.50}",  # the unit of a table row has to be said
        "{unknown}",
        "{= __import__(1)}",
    ],
)
def test_a_wrong_placeholder_is_an_error(text: str) -> None:
    with pytest.raises((ValueError, KeyError, ParameterMissing)):
        explanations._filled(2026, text)


def test_sums_and_values_are_written_the_german_way() -> None:
    filled = explanations._filled(
        2025,
        "{= 2 * 1500} {param:employment.commuting_allowance_tiers.1|€} "
        "{param:capital.flat_rate} {= 100 / 3|%}",
    )
    assert filled == "3.000\u00a0€ 0,30\u00a0€ 25\u00a0% 33\u00a0%"


def test_the_assistant_finds_the_terms() -> None:
    for words, name in (
        ("Was sind Werbungskosten?", "work_expenses"),
        ("Was heißt Progressionsvorbehalt?", "progression"),
        ("Was ist der Grenzsteuersatz?", "marginal_rate"),
        ("Was bedeutet AfA?", "depreciation"),
    ):
        found = [(p.kind, p.id) for p in index_of(2026).search(words)]
        assert ("term", name) in found, (words, found)


def test_over_http(client: TestClient) -> None:
    shown = client.get("/explanations/2025").json()
    assert shown["year"] == 2025
    assert client.get("/explanations/1999").status_code == 422
    answer = client.post("/assistant", json={"year": 2026, "message": "Was ist die Abgeltungsteuer?"})
    assert "term" in {source["kind"] for source in answer.json()["sources"]}


def test_the_lines_of_a_case_are_explained(client: TestClient) -> None:
    explained = {node for term in TERMS.values() for node in term.nodes}
    overview = client.get(f"/assessments/{employee(client)}/overview").json()
    assert {step["node"] for step in overview["steps"] if step["origin"]} <= explained
