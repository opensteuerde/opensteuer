"""Which year most people file, and a case for another year of the same people."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.catalogue import available_years
from opensteuer_app.overview import filing_deadline, usual_year


@pytest.mark.parametrize(
    ("today", "year"),
    [
        (date(2026, 1, 2), 2025),
        (date(2026, 12, 31), 2025),
        (date(2027, 1, 1), 2026),
        (date(2027, 8, 3), 2026),
        # No rules for 2027 yet: the last year there is.
        (date(2030, 1, 1), 2026),
        # A clock that is wrong still gives a year.
        (date(2020, 1, 1), 2023),
    ],
)
def test_the_usual_year_is_the_one_that_ended_last(today: date, year: int) -> None:
    assert usual_year((2023, 2024, 2025, 2026), today) == year


@pytest.mark.parametrize(
    ("year", "mandatory", "adviser", "voluntary"),
    [
        # 31 August 2024, 31 May 2025: Saturdays (§ 108 Abs. 3 AO). Longer deadlines: Art. 97 § 36 EGAO.
        (2023, "2024-09-02", "2025-06-02", "2027-12-31"),
        # 31 December 2028 is a Sunday and 1 January a holiday.
        (2024, "2025-07-31", "2026-04-30", "2029-01-02"),
        # 28 February 2027 is a Sunday.
        (2025, "2026-07-31", "2027-03-01", "2029-12-31"),
        # 31 July 2027 is a Saturday; 2028 is a leap year.
        (2026, "2027-08-02", "2028-02-29", "2030-12-31"),
    ],
)
def test_the_last_days_of_every_year(year: int, mandatory: str, adviser: str, voluntary: str) -> None:
    days = filing_deadline(year)
    assert days is not None
    assert (days["mandatory"], days["adviser"], days["voluntary"]) == (mandatory, adviser, voluntary)


def test_the_catalogue_names_the_usual_year(client: TestClient) -> None:
    body = client.get("/catalogue").json()
    assert body["usual"] == usual_year(body["years"], date.today())


def _add(client: TestClient, assessment: int, **entity: object) -> None:
    response = client.post(f"/assessments/{assessment}/entities", json=entity)
    assert response.status_code == 201, response.text


def _family(client: TestClient, year: int = 2026) -> int:
    case = new_assessment(client, filing="joint", year=year)
    _add(client, case, kind="taxpayer", id="p1", label="Jana")
    _add(client, case, kind="taxpayer", id="p2", label="Tom")
    links = [{"taxpayer_id": p, "relation": "own"} for p in ("p1", "p2")]
    _add(client, case, kind="child", id="k1", label="Lina", links=links)
    _add(client, case, kind="child", id="k2", label="Emil", links=links)
    _add(
        client, case, kind="source", id="s1", taxpayer_id="p1", source_kind="employment", label="Muster GmbH"
    )
    _add(client, case, kind="source", id="s2", taxpayer_id="p2", source_kind="business", label="Studio")
    put_all(
        client,
        case,
        {
            "tp.p1.birth_date": "1987-06-02",
            "tp.p1.church_member": True,
            "tp.p1.state": "NW",
            "tp.p2.birth_date": "1985-11-14",
            "tp.p2.church_member": False,
            "child.k1.birth_date": "2020-04-08",
            "child.k1.child_benefit_months": 12,
            "child.k2.birth_date": "2026-02-01",
            "src.s1.gross_wage": "51266",
            "src.s1.tax_class": "4",
            "src.s1.commuting_km": "18",
            "hh.donations": "250",
        },
    )
    return case


def _facts(client: TestClient, case: int) -> dict[str, tuple[object, str]]:
    rows = client.get(f"/assessments/{case}/facts").json()
    return {r["key"]: (r["current"]["value"], r["current"]["origin"]) for r in rows}


def test_another_year_takes_the_people_and_their_work_but_no_amount(client: TestClient) -> None:
    source = _family(client)
    response = client.post(f"/assessments/{source}/years", json={"year": 2025})
    assert response.status_code == 201, response.text
    case = response.json()
    before = client.get(f"/assessments/{source}").json()
    assert (case["year"], case["filing"], case["household_id"]) == (2025, "joint", before["household_id"])
    # Emil was born in 2026, after the year of the new case.
    assert [e["label"] for e in case["entities"]] == ["Jana", "Tom", "Lina", "Muster GmbH", "Studio"]
    assert {(link["child_id"], link["taxpayer_id"]) for link in case["child_links"]} == {
        ("k1", "p1"),
        ("k1", "p2"),
    }
    assert case["interview"] == {
        "children": 1,
        "from_year": 2026,
        "topics": {
            "p1": {"commute": True, "donations": True, "employment": True},
            "p2": {"business": True, "donations": True},
        },
    }
    assert _facts(client, case["id"]) == {
        "tp.p1.birth_date": ("1987-06-02", "previous_year"),
        "tp.p1.church_member": (True, "previous_year"),
        "tp.p1.state": ("NW", "previous_year"),
        "tp.p2.birth_date": ("1985-11-14", "previous_year"),
        "tp.p2.church_member": (False, "previous_year"),
        "child.k1.birth_date": ("2020-04-08", "previous_year"),
        "src.s1.commuting_km": ("18", "previous_year"),
    }


def test_a_change_of_church_within_the_year_is_asked_again(client: TestClient) -> None:
    source = _family(client, year=2025)
    put_all(client, source, {"tp.p1.church_months": 5})
    case = client.post(f"/assessments/{source}/years", json={"year": 2026}).json()["id"]
    facts = _facts(client, case)
    assert "tp.p1.birth_date" in facts and "tp.p2.church_member" in facts
    assert "tp.p1.church_member" not in facts and "tp.p1.state" not in facts


def test_another_year_is_refused_where_a_case_exists(client: TestClient) -> None:
    source = _family(client)
    assert client.post(f"/assessments/{source}/years", json={"year": 2026}).status_code == 422
    before_all = available_years()[0] - 1
    assert client.post(f"/assessments/{source}/years", json={"year": before_all}).status_code == 422
    assert client.post(f"/assessments/{source}/years", json={"year": 2025}).status_code == 201
    assert client.post(f"/assessments/{source}/years", json={"year": 2025}).status_code == 409
