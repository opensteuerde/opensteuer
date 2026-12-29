"""Everyday words for the questions about family, insurances, helpers and rarer costs. All sentences are
invented; how they are checked stands in test_interview_sentences.py."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from opensteuer_app.assist.naming import everyday_of, says
from opensteuer_app.rule_data import DataSet, bundled, using
from test_interview_sentences import good_claims, question, read, wrongly_sure

CLOTHES, APPLICATIONS, HOTEL, SCHOOL = (
    "src.a.other_work_expenses",
    "src.a.application_costs",
    "src.a.travel_accommodation",
    "child.c.school_fees",
)
BENEFIT, DISABILITY, TEETH, BASIC_PENSION = (
    "child.c.child_benefit_months",
    "tp.a.disability_insurance",
    "tp.a.extra_private_health",
    "tp.a.basic_pension_contributions",
)
RIESTER, HOUSEHOLD, MINIJOB, PARTY = (
    "tp.a.riester_contributions",
    "hh.household_services",
    "hh.household_minijob",
    "hh.party_donations",
)
QUESTIONS = [
    question(key)
    for key in (
        *(CLOTHES, APPLICATIONS, HOTEL, SCHOOL, BENEFIT, DISABILITY),
        *(TEETH, BASIC_PENSION, RIESTER, HOUSEHOLD, MINIJOB, PARTY),
    )
]

# (sentence, what was meant, what a good model is enough for to count at once)
SENTENCES: list[tuple[str, dict[str, Any], set[str]]] = [
    # Work
    ("Für Arbeitsschuhe hab ich 89 Euro ausgegeben.", {CLOTHES: "89"}, {CLOTHES}),
    ("Berufskleidung hat mich 140 Euro gekostet.", {CLOTHES: "140"}, {CLOTHES}),
    ("Nen neuen Blaumann hab ich gebraucht, 65 Euro.", {CLOTHES: "65"}, set()),
    ("Bewerbungen haben mich 75 Euro gekostet.", {APPLICATIONS: "75"}, {APPLICATIONS}),
    ("Für Bewerbungsfotos hab ich 90 Euro hingelegt.", {APPLICATIONS: "90"}, set()),
    ("Hotel hab ich selbst gezahlt, 380 Euro.", {HOTEL: "380"}, set()),
    ("Im Hotel waren wir im Urlaub, das hat 1.100 Euro gekostet.", {}, set()),
    # Children
    ("Schulgeld hab ich 2.160 Euro bezahlt.", {SCHOOL: "2160"}, {SCHOOL}),
    ("Die Waldorfschule kostet uns 2.900 Euro.", {SCHOOL: "2900"}, set()),
    ("Die Privatschule nimmt 250 Euro im Monat.", {}, set()),
    ("200 Euro hab ich für die Schule ausgegeben, Hefte und so.", {}, set()),
    ("Kindergeld gab's für 7 Monate.", {BENEFIT: "7"}, set()),
    ("Kindergeld hab ich 255 Euro gekriegt.", {}, set()),
    # Insurances
    ("Die BU kostet mich 780 Euro.", {DISABILITY: "780"}, {DISABILITY}),
    ("Meine BU-Versicherung, da zahl ich 65 Euro im Monat.", {}, set()),
    ("Für die Berufsunfähigkeitsversicherung hab ich 910 Euro bezahlt.", {DISABILITY: "910"}, {DISABILITY}),
    ("Eine Versicherung hat mich 300 Euro gekostet.", {}, set()),
    ("Die Zahnzusatzversicherung hat mich 240 Euro gekostet.", {TEETH: "240"}, {TEETH}),
    ("In Rürup hab ich 1.800 Euro eingezahlt.", {BASIC_PENSION: "1800"}, {BASIC_PENSION}),
    ("Riester waren bei mir 1.050 Euro.", {RIESTER: "1050"}, set()),
    ("In die Riester-Rente hab ich 960 Euro eingezahlt.", {RIESTER: "960"}, {RIESTER}),
    ("Riester 960 Euro, davon 175 Euro vom Staat.", {RIESTER: "960"}, set()),
    (
        "Meine BU sind 700 Euro und die Zahnzusatzversicherung 200 Euro.",
        {DISABILITY: "700", TEETH: "200"},
        set(),
    ),
    # Helpers
    ("Der Winterdienst hat mich 160 Euro gekostet.", {HOUSEHOLD: "160"}, {HOUSEHOLD}),
    ("Für die Putzfrau hab ich 1.200 Euro bezahlt.", {MINIJOB: "1200"}, set()),
    ("Der Gärtner war zweimal da, 340 Euro.", {HOUSEHOLD: "340"}, set()),
    ("Die Putzfirma kam jede Woche, 1.500 Euro waren das.", {HOUSEHOLD: "1500"}, set()),
    ("Mit meinem Minijob hab ich 3.000 Euro verdient.", {}, set()),
    # Party
    ("Parteibeitrag hab ich 72 Euro gezahlt.", {PARTY: "72"}, {PARTY}),
    ("Der SPD hab ich 50 Euro gespendet.", {PARTY: "50"}, set()),
    ("Auf der Party hab ich 60 Euro ausgegeben.", {}, set()),
]


@pytest.mark.parametrize(("sentence", "meant", "at_once"), SENTENCES, ids=[row[0] for row in SENTENCES])
def test_everyday_words_are_enough_for_what_is_plainly_said(
    sentence: str, meant: dict[str, Any], at_once: set[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = read(monkeypatch, sentence, None, good_claims(sentence, meant), QUESTIONS)
    assert {key: value for key, (value, _) in answers.items()} == meant
    assert {key for key, (_, sure) in answers.items() if sure} >= at_once


@pytest.mark.parametrize(("sentence", "meant", "at_once"), SENTENCES, ids=[row[0] for row in SENTENCES])
def test_no_claim_of_a_model_makes_a_wrong_value_count(
    sentence: str, meant: dict[str, Any], at_once: set[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert wrongly_sure(monkeypatch, sentence, meant, (None,), QUESTIONS) == []


def test_a_data_set_without_the_words_uses_those_of_the_program(tmp_path: Path) -> None:
    older = DataSet("2026.12.24", bundled().rules, tmp_path)
    with using(older):
        words = everyday_of("child.{child}.childcare_costs")
    assert says(words.plain, "Die Kita hat 100 Euro gekostet.")
