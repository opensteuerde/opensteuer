"""Questions with lists instead of legal judgement, and stored answers to the questions they replaced."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app
from opensteuer_app.catalogue import available_years, load_catalogue, places
from opensteuer_app.database import FactRow, make_session_factory, write_fact
from opensteuer_app.replaced_answers import translate
from sqlalchemy import select
from steuerkern.nodes._country import find_place, find_state

STATES = "country-groups.group_of_state"
RATES = "travel-abroad.meal_allowances"


@pytest.mark.parametrize("year", available_years())
def test_every_name_of_the_lists_leads_back_to_its_entry(year: int) -> None:
    states, rates = places(year, STATES), places(year, RATES)
    for key, name in states.items():
        if key != "marokko_und_westsahara":
            assert find_state(states, key) == key, name
    for key in rates:
        assert find_place(rates, key) == key
    for names in (states, rates):
        assert len(set(names.values())) == len(names)
        assert not [name for name in names.values() if "_" in name]
    # The answer for a country without a rate exists only for travel costs.
    assert "not_listed" in rates and "not_listed" not in states


@pytest.mark.parametrize("year", available_years())
def test_check_lists_end_with_nothing_of_this_and_store_one_spelling(year: int) -> None:
    lists = [entry for entry in load_catalogue(year).entries if entry.type == "checks"]
    assert len(lists) == 6
    for entry in lists:
        first, second = entry.options[:2]
        assert entry.options[-1] == "none"
        assert entry.check_value(f"{second},{first}") == f"{first},{second}"
        assert entry.check_value("none") == "none"
        for wrong in (f"{first},none", "", "something", True):
            with pytest.raises(ValueError):
                entry.check_value(wrong)


# (old key, old answer, new key, new answer); no new key: the question is open again.
OLD = [
    ("tp.a.abroad_special_cases", False, "tp.a.abroad_rare_cases", "none"),
    ("tp.a.abroad_1_exempt_denied", False, "tp.a.abroad_1_untaxed_reasons", "none"),
    ("tp.a.abroad_2_exempt_denied", True, None, None),
    ("tp.a.participation_1_special_cases", False, "tp.a.participation_1_rare_cases", "none"),
    ("tp.a.participation_2_special_cases", True, None, None),
    ("hh.monument_1_conditions_met", True, "hh.monument_1_obstacles", "none"),
    ("hh.monument_2_conditions_met", False, None, None),
    ("hh.support_1_within_sacrifice_limit", True, None, None),
    ("hh.support_1_state", "Türkei", "hh.support_1_state", "tuerkei"),
    ("tp.a.abroad_1_state", "Tschechien", "tp.a.abroad_1_state", "tschechien"),
    ("tp.a.abroad_2_state", "Schlaraffenland", None, None),
    ("src.s1.trip_abroad_1_place", "Frankreich, Paris", "src.s1.trip_abroad_1_place", "frankreich__paris"),
    ("src.s1.trip_abroad_2_place", "Frankreich", "src.s1.trip_abroad_2_place", "frankreich__im_uebrigen"),
    ("src.s1.trip_abroad_3_place", "Frankreich, Lyon", None, None),
    ("src.s1.dhh_state", "Luxemburg", "src.s1.dhh_state", "luxemburg"),
    ("tp.a.church_member", False, "tp.a.church_member", False),
]
NEW = {new_key: new for _, _, new_key, new in OLD if new_key is not None}


@pytest.mark.parametrize("year", available_years())
@pytest.mark.parametrize(("key", "old", "new_key", "new"), OLD)
def test_old_answer_is_kept_only_where_it_says_the_same(
    year: int, key: str, old: bool | str, new_key: str | None, new: bool | str | None
) -> None:
    result = translate(year, key, old)
    assert result == (None if new_key is None else (new_key, new))
    if result is not None:
        found = load_catalogue(year).match(result[0])
        assert found is not None and found.entry.check_value(result[1]) == result[1]


def _facts(client: TestClient, assessment: int) -> dict[str, bool | str]:
    view = client.get(f"/assessments/{assessment}/facts").json()
    return {fact["key"]: fact["current"]["value"] for fact in view if fact["current"]}


def test_opening_an_old_database_replaces_the_answers_once(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        assessment = new_assessment(client, year=2025)
    factory = make_session_factory(url)
    with factory.begin() as session:
        for key, old, _, _ in OLD:
            write_fact(session, assessment, key, json.dumps(old), "user", tombstone=False)
    for _ in range(2):
        with TestClient(create_app(url)) as client:
            assert _facts(client, assessment) == NEW
    with factory() as session:
        rows = session.scalars(select(FactRow).where(FactRow.key == "tp.a.abroad_1_state")).all()
    # The typed name stays in the history, and the second start wrote nothing.
    assert [json.loads(row.value) for row in rows] == ["Tschechien", "tschechien"]


def test_the_new_answer_wins_over_an_old_one(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        assessment = new_assessment(client)
    with make_session_factory(url).begin() as session:
        for key, value in (("abroad_rare_cases", "public_pay"), ("abroad_special_cases", False)):
            write_fact(session, assessment, f"tp.a.{key}", json.dumps(value), "user", tombstone=False)
    with TestClient(create_app(url)) as client:
        assert _facts(client, assessment) == {"tp.a.abroad_rare_cases": "public_pay"}


def test_an_old_case_file_can_be_imported(client: TestClient) -> None:
    assessment = new_assessment(client)
    household = client.get(f"/assessments/{assessment}").json()["household_id"]
    client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    put_all(client, assessment, {"tp.a.church_member": False})
    case = client.get(f"/assessments/{assessment}/export").json()
    owner = case["assessment"]["facts"][0]["key"].split(".")[1]
    old = [(key.replace("tp.a.", f"tp.{owner}."), value) for key, value, _, _ in OLD if key[:3] != "src"]
    case["assessment"]["facts"] = [{"key": key, "value": value, "origin": "user"} for key, value in old]
    response = client.post(f"/households/{household}/import", json=case)
    assert response.status_code == 201, response.text
    assert _facts(client, response.json()["id"]) == {
        key.replace("tp.a.", f"tp.{owner}."): value for key, value in NEW.items() if key[:3] != "src"
    }
