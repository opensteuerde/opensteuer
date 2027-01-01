"""The advice list: every entry is sourced, leads somewhere and is worth what the kernel says."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.advice import load_advice, load_reasons
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.rule_data import current
from steuerkern.yaml_loader import load_file
from test_plain_language import _plain, _sentences, _terms

TIPS = {
    tip["id"]: tip
    for path in sorted(Path(__file__).resolve().parents[3].joinpath("tipps").glob("*.yaml"))
    for tip in yaml.safe_load(path.read_text(encoding="utf-8"))["tipps"]
}
# ADR-0006: no order, no judgement about the tax office, no promise, no grounds for an objection.
FORBIDDEN = re.compile(
    r"du darfst|du musst|rechtswidrig|finanzamt irrt|garantiert|sicher zurück|!|steuerberat|elster",
    re.IGNORECASE,
)
YEARS = available_years()


def test_the_list_is_large_enough_and_has_a_text_for_each_entry() -> None:
    texts = load_file(current().catalogue.joinpath("de", "advice.yaml"))
    used = {name for year in YEARS for name in load_advice(year)}
    assert set(texts) == used
    assert len(used) >= 60


@pytest.mark.parametrize("year", YEARS)
def test_every_entry_is_checked_against_the_act_and_valid_in_the_year(year: int) -> None:
    for entry, _ in load_advice(year).values():
        tip = TIPS[entry.tip]
        assert tip["status"] == "gegen_gesetz_geprueft", entry.tip
        assert (tip.get("gueltig_ab") or year) <= year <= (tip.get("gueltig_bis") or year), entry.id
        assert entry.citation and entry.source.startswith("https://"), entry.id


@pytest.mark.parametrize("year", YEARS)
def test_every_entry_leads_to_something_the_catalogue_has(year: int) -> None:
    catalogue = load_catalogue(year)
    topics = {topic.id: topic for topic in catalogue.topics}
    entries = {entry.key: entry for entry in catalogue.entries}
    prefixes = {"taxpayer": "tp.{taxpayer}.", "source": "src.{source}.", "child": "child.{child}."}
    for entry, _ in load_advice(year).values():
        assert (entry.kind == "now") == (entry.topic is not None), entry.id
        assert (entry.kind == "later") == (entry.group is not None), entry.id
        assert entry.group is None or entry.group in {*catalogue.groups, "job"}, entry.id
        for topic in (*entry.with_, *entry.without, *([entry.topic] if entry.topic else [])):
            assert topic in topics and not topics[topic].unsupported, (entry.id, topic)
        if entry.question:
            assert entries[entry.question].topic == entry.topic, entry.id
        for check in entry.when:
            rules = [check, check.also, check.either, check.either and check.either.also]
            for rule in rules:
                assert rule is None or prefixes[check.of] + rule.when in entries, (entry.id, rule)
        if entry.effect and entry.effect.kind == "tax":
            assert entry.effect.key in entries, entry.id


@pytest.mark.parametrize("year", YEARS)
def test_texts_are_short_and_plain(year: int) -> None:
    for entry, text in load_advice(year).values():
        title, body = _plain(text.title), _plain(text.text)
        assert len(title) <= 45 and not title.endswith("."), entry.id
        assert "{" not in body and len(_sentences(body)) <= 2, entry.id
        assert all(len(sentence.split()) <= 20 for sentence in _sentences(body)), entry.id
        assert _terms(title) + _terms(body) == [], entry.id
        assert not FORBIDDEN.search(title + " " + body), entry.id
        # Without a number the entry says what it depends on.
        assert (text.depends is not None) == (entry.kind == "now" and entry.effect is None), entry.id
        assert text.depends is None or (len(text.depends) <= 40 and _terms(text.depends) == []), entry.id


def _saving(client: TestClient, case: int, *asked: tuple[str, str]) -> dict[str, dict[str, dict[str, str]]]:
    body = {"advice": [{"id": name, "owner": owner} for name, owner in asked]}
    response = client.post(f"/assessments/{case}/saving", json=body)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def _balance(client: TestClient, case: int) -> str:
    return str(client.get(f"/assessments/{case}/result").json()["balance"]["total"])


def test_worth_is_the_difference_of_two_calculations_and_nothing_is_stored(client: TestClient) -> None:
    case = employee(client)
    put_all(client, case, {"src.s1.other_work_expenses": "800"})
    before = client.get(f"/assessments/{case}/facts").json()
    asked = (("commute", "a"), ("craftsmen", "hh"), ("care", "a"), ("illness", "a"), ("riester", "a"))
    found = _saving(client, case, *asked)
    assert client.get(f"/assessments/{case}/facts").json() == before

    # 430 euro are missing until the 1,230 euro everybody gets are reached.
    work = found["work"]["a"]
    assert (work["actual"], work["lump_sum"], work["gap"]) == ("800.00", "1230.00", "430.00")
    assert found["worth"]["commute@a"] == {"saves": work["saves"], "above": "430.00", "bound": None}
    assert found["worth"]["craftsmen@hh"]["saves"] == "20.00"
    assert found["worth"]["riester@a"] is None  # depends on the contract: no number is made up
    assert found["couple"] is None

    # The same by storing the answers: the lump sum is only reached, then 1,000 euro more count.
    put_all(client, case, {"src.s1.other_work_expenses": "1230"})
    reached = _balance(client, case)
    put_all(client, case, {"src.s1.other_work_expenses": "2230"})
    assert float(reached) - float(_balance(client, case)) == pytest.approx(10 * float(work["saves"]), abs=5)

    # Care grade 2 is the lowest one with a lump sum.
    put_all(client, case, {"src.s1.other_work_expenses": "800"})
    without = _balance(client, case)
    put_all(client, case, {"tp.a.care_grade": "2"})
    care = found["worth"]["care@a"]
    assert care["bound"] == "at_least"
    assert float(without) - float(_balance(client, case)) == pytest.approx(float(care["saves"]), abs=1.5)


def test_an_unfinished_case_gets_no_numbers(client: TestClient) -> None:
    case = new_assessment(client)
    body = {"advice": [{"id": "commute", "owner": "a"}]}
    assert client.post(f"/assessments/{case}/saving", json=body).status_code == 409
    client.post(f"/assessments/{case}/entities", json={"kind": "taxpayer", "id": "a"})
    assert _saving(client, case, ("commute", "a")) == {
        "worth": {},
        "work": {},
        "couple": None,
        "rate": None,
        "burden": None,
        "capital": None,
        "special": None,
    }


def _couple(client: TestClient, wages: dict[str, tuple[str, str]], filing: str = "joint") -> int:
    case = new_assessment(client, filing)
    facts: dict[str, object] = {}
    for person, (wage, tax) in wages.items():
        source = f"s{person}"
        for body in (
            {"kind": "taxpayer", "id": person},
            {"kind": "source", "id": source, "taxpayer_id": person, "source_kind": "employment"},
        ):
            assert client.post(f"/assessments/{case}/entities", json=body).status_code == 201
        facts |= {
            f"tp.{person}.birth_date": "1985-01-01",
            f"tp.{person}.church_member": False,
            f"tp.{person}.health_cost_support": True,
            f"src.{source}.gross_wage": wage,
            f"src.{source}.wage_tax": tax,
            f"src.{source}.tax_class": "4",
        }
    put_all(client, case, facts)
    return case


def test_one_return_for_both_compared_with_one_each(client: TestClient) -> None:
    wages = {"a": ("60000", "9000"), "b": ("20000", "1500")}
    case = _couple(client, wages)
    put_all(client, case, {"hh.donations": "500"})
    difference = float(_saving(client, case)["couple"]["difference"])  # type: ignore[arg-type]
    alone = 0.0
    for person, income in wages.items():
        single = _couple(client, {person: income}, "separate")
        put_all(client, single, {"hh.donations": "250"})
        alone += float(_balance(client, single))
    assert difference == pytest.approx(alone - float(_balance(client, case)), abs=0.51)
    assert difference > 0

    # Prepayments of the couple cannot be split without asking, so there is no number instead of a wrong one.
    put_all(client, case, {"hh.prepaid_income_tax": "100"})
    assert _saving(client, case)["couple"] == {"difference": None}


@pytest.mark.parametrize("year", YEARS)
def test_every_reason_belongs_to_a_tip_and_is_one_short_sentence(year: int) -> None:
    catalogue = load_catalogue(year)
    topics = {topic.id for topic in catalogue.topics}
    entries = {entry.key for entry in catalogue.entries}
    prefixes = {
        "taxpayer": "tp.{taxpayer}.",
        "source": "src.{source}.",
        "child": "child.{child}.",
        "household": "hh.",
    }
    for reasons in load_reasons(year).values():
        for reason, text in reasons:
            assert {*reason.with_, *reason.without} <= topics, reason.id
            for check in reason.when:
                assert prefixes[check.of] + check.when in entries, reason.id
            plain = _plain(text.replace("{answer}", "150"))
            assert ("{answer}" not in text) or reason.when, reason.id
            assert len(plain) <= 100 and len(_sentences(plain)) == 1 and "{" not in plain, reason.id
            assert _terms(plain) == [] and not FORBIDDEN.search(plain), reason.id


def test_the_reasons_and_their_texts_are_the_same_set() -> None:
    files = (
        current().catalogue.joinpath(*path) for path in (("suggestions.yaml",), ("de", "suggestions.yaml"))
    )
    rules, texts = (load_file(file) for file in files)
    names = [rule["id"] for rule in rules["suggestions"]]
    assert sorted(names) == sorted(texts)
    assert {rule["advice"] for rule in rules["suggestions"]} <= {
        name for year in YEARS for name in load_advice(year)
    }


def test_costs_of_illness_say_how_much_is_missing_until_they_count(client: TestClient) -> None:
    case = employee(client)
    assert _saving(client, case)["burden"] is None
    put_all(client, case, {"hh.illness_costs": "500"})
    burden = _saving(client, case)["burden"]
    gap = float(burden["gap"])
    assert gap == pytest.approx(float(burden["share"]) - 500, abs=0.01) and gap > 0
    before = float(_balance(client, case))
    # Exactly the missing amount changes nothing, 1,000 euro on top of it bring ten times the rate.
    put_all(client, case, {"hh.illness_costs": burden["share"]})
    assert float(_balance(client, case)) == before
    assert _saving(client, case)["burden"]["gap"] == "0.00"
    put_all(client, case, {"hh.illness_costs": str(float(burden["share"]) + 1000)})
    assert before - float(_balance(client, case)) == pytest.approx(10 * float(burden["saves"]), abs=6)


def test_small_donations_say_how_much_is_missing_until_they_count(client: TestClient) -> None:
    case = employee(client)
    assert _saving(client, case)["special"] is None
    put_all(client, case, {"hh.donations": "20"})
    assert _saving(client, case)["special"] == {"actual": "20.00", "lump_sum": "36.00", "gap": "16.00"}
    put_all(client, case, {"hh.donations": "50"})
    assert _saving(client, case)["special"] is None


def test_interest_taxed_like_wages_is_compared_with_the_rate_of_the_bank(client: TestClient) -> None:
    case = employee(client)
    assert _saving(client, case)["capital"] is None
    capital = {
        "tp.a.cap_other": "3000",
        "tp.a.capital_tax_withheld": "500",
    }
    put_all(client, case, {"src.s1.gross_wage": "15000", "src.s1.wage_tax": "100", **capital})
    before = float(_balance(client, case))
    found = _saving(client, case)["capital"]
    assert found["claimed"] is False and float(found["saves"]) > 0
    assert client.put(f"/assessments/{case}/claims/capital_tariff_check", json={}).status_code == 204
    assert before - float(_balance(client, case)) == pytest.approx(float(found["saves"]), abs=0.51)
    assert _saving(client, case)["capital"] == {"claimed": True, "saves": found["saves"]}

    # With a high wage the rate of the bank is the lower one.
    client.delete(f"/assessments/{case}/claims/capital_tariff_check")
    put_all(client, case, {"src.s1.gross_wage": "90000", "src.s1.wage_tax": "25000"})
    assert float(_saving(client, case)["capital"]["saves"]) == 0
