"""The look at the values before filing: which ones are chosen, why, and what a confirmation is worth."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app
from opensteuer_app.catalogue import available_years

WAGE: dict[str, Any] = {
    "tp.a.birth_date": "1985-04-12",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    "src.s1.tax_class": "1",
    "src.s1.gross_wage": "48250.60",
    "src.s1.wage_tax": "6812.33",
    "src.s1.solidarity_withheld": "0",
    "src.s1.church_tax_withheld": "0",
    "src.s1.pension_employee": "4487.31",
    "src.s1.pension_employer": "4487.31",
    "src.s1.health_employee": "4125.42",
    "src.s1.health_sick_pay": True,
    "src.s1.care_employee": "900.10",
    "src.s1.unemployment_employee": "627.26",
    "src.s1.employer_subsidy": False,
}


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    path = tmp_path_factory.mktemp("review") / "test.db"
    with TestClient(create_app(f"sqlite:///{path}")) as client:
        yield client


def load(
    client: TestClient,
    changed: dict[str, Any] | None = None,
    *,
    year: int = 2025,
    origins: dict[str, str] | None = None,
    labels: dict[str, Any] | None = None,
) -> int:
    facts = {**WAGE, **(changed or {})}
    data = {
        "format": "opensteuer-case",
        "version": 1,
        "labels": {"entities": {"a": "Mara", "s1": "Muster GmbH"}, **(labels or {})},
        "assessment": {
            "year": year,
            "filing": "single",
            "taxpayers": [{"id": "a"}],
            "sources": [{"id": "s1", "taxpayer_id": "a", "kind": "employment"}],
            "facts": [
                {"key": key, "value": value, "origin": (origins or {}).get(key, "user")}
                for key, value in facts.items()
                if value is not None
            ],
        },
    }
    response = client.post("/import", json=data)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def review(client: TestClient, case: int) -> dict[str, Any]:
    found: dict[str, Any] = client.get(f"/assessments/{case}/filing").json()["review"]
    return found


def reasons(client: TestClient, case: int) -> dict[str, list[str]]:
    items = review(client, case)["items"]
    return {item["key"]: [r["code"] for r in item["reasons"]] for item in items if item["reasons"]}


@pytest.mark.parametrize("year", available_years())
def test_an_ordinary_case_has_few_values_and_nothing_unusual(client: TestClient, year: int) -> None:
    items = review(client, load(client, year=year))["items"]
    # The contributions follow from the wage; they fit, so nobody is asked about them.
    assert [item["key"] for item in items] == [
        "src.s1.gross_wage",
        "src.s1.wage_tax",
        "src.s1.health_employee",
    ]
    assert all(item["reasons"] == [] and item["origin"] == "user" for item in items)


@pytest.mark.parametrize(
    ("changed", "key", "code"),
    [
        ({"src.s1.gross_wage": "4825.06"}, "src.s1.gross_wage", "wage_and_tax"),
        ({"src.s1.gross_wage": "482506.00"}, "src.s1.wage_tax", "wage_and_tax"),
        ({"src.s1.wage_tax": "681.23"}, "src.s1.wage_tax", "wage_and_tax"),
        ({"src.s1.wage_tax": "68123.30"}, "src.s1.wage_tax", "wage_and_tax"),
        ({"src.s1.wage_tax": "0"}, "src.s1.gross_wage", "wage_and_tax"),
        ({"src.s1.solidarity_withheld": "681.23"}, "src.s1.solidarity_withheld", "above_tax"),
        ({"src.s1.pension_employee": "448.73"}, "src.s1.pension_employee", "contribution"),
        ({"src.s1.health_employee": "41254.20"}, "src.s1.health_employee", "contribution"),
        ({"src.s1.unemployment_employee": "6272.60"}, "src.s1.unemployment_employee", "contribution"),
        (
            {"src.s1.commuting_km": "12", "src.s1.commuting_days": "290", "src.s1.commuting_own_car": True},
            "src.s1.commuting_days",
            "days",
        ),
        (
            {
                "src.s1.commuting_km": "12",
                "src.s1.commuting_days": "200",
                "src.s1.commuting_own_car": True,
                "src.s1.home_office_days": "120",
            },
            "src.s1.commuting_days",
            "days_sum",
        ),
        (
            {"src.s1.commuting_km": "280", "src.s1.commuting_days": "40", "src.s1.commuting_own_car": True},
            "src.s1.commuting_km",
            "one_way",
        ),
    ],
)
def test_an_unusual_value_is_named(client: TestClient, changed: dict[str, Any], key: str, code: str) -> None:
    assert code in reasons(client, load(client, changed))[key]


@pytest.mark.parametrize(
    "changed",
    [
        # Class 3, a small job in class 5, a very high wage above every ceiling.
        {"src.s1.tax_class": "3", "src.s1.gross_wage": "51266", "src.s1.wage_tax": "3100"},
        {
            "src.s1.tax_class": "5",
            "src.s1.gross_wage": "9000",
            "src.s1.wage_tax": "900",
            "src.s1.pension_employee": "837",
            "src.s1.pension_employer": "837",
            "src.s1.health_employee": "760",
            "src.s1.care_employee": "160",
            "src.s1.unemployment_employee": "117",
        },
        {
            "src.s1.gross_wage": "180000",
            "src.s1.wage_tax": "58000",
            "src.s1.solidarity_withheld": "3190",
            "src.s1.pension_employee": "8983.80",
            "src.s1.pension_employer": "8983.80",
            "src.s1.health_employee": "5655.83",
            "src.s1.unemployment_employee": "1255.80",
        },
    ],
)
def test_real_certificates_raise_no_doubt(client: TestClient, changed: dict[str, Any]) -> None:
    assert reasons(client, load(client, changed)) == {}


def test_last_year_shows_what_is_far_off(client: TestClient) -> None:
    last = {"year": 2024, "values": {}, "carryforwards": [], "complete": True}
    last["values"] = {"src.s1.gross_wage": "46800.00", "hh.donations": "24.00", "src.s1.wage_tax": "6500.00"}
    case = load(client, {"hh.donations": "240.00"}, labels={"previous": last})
    found = review(client, case)
    by_key = {item["key"]: item for item in found["items"]}
    assert found["previous_year"] == 2024
    assert by_key["src.s1.gross_wage"]["previous"] == "46800.00"
    assert by_key["src.s1.gross_wage"]["reasons"] == []
    assert by_key["hh.donations"]["reasons"] == [{"code": "digit"}]


def test_every_value_says_where_it_is_from(client: TestClient) -> None:
    case = load(
        client,
        {"hh.donations": "250.00", "src.s1.union_fees": "20.00"},
        origins={"hh.donations": "assistant", "src.s1.union_fees": "assistant"},
        labels={"interview": {"read": {"src.s1.gross_wage": "48250.60", "src.s1.wage_tax": "1.00"}}},
    )
    found = review(client, case)
    by_key = {item["key"]: item for item in found["items"]}
    assert by_key["src.s1.gross_wage"]["via"] == "certificate"
    # Corrected by hand since it was read.
    assert by_key["src.s1.wage_tax"]["via"] is None
    assert by_key["hh.donations"]["origin"] == "assistant"
    # Too small to ask for, but not kept quiet.
    assert "src.s1.union_fees" not in by_key
    assert found["others"] == 1


def test_an_estimate_stays_an_estimate(client: TestClient) -> None:
    case = load(client, {"hh.donations": "50.00"}, origins={"hh.donations": "estimate"})
    assert {"hh.donations": "estimate"}.items() <= {
        item["key"]: item["origin"] for item in review(client, case)["items"]
    }.items()


def test_the_choice_stays_short(client: TestClient) -> None:
    many = {
        "hh.donations": "3000",
        "hh.household_services": "4000",
        "src.s1.union_fees": "1100",
        "tp.a.private_basic_health": "1200",
        "tp.a.disability_insurance": "1300",
        "tp.a.other_insurance": "1400",
        "tp.a.basic_pension_contributions": "5000",
        "tp.a.voluntary_pension_contributions": "2000",
    }
    assert len(review(client, load(client, many))["items"]) == 8


def test_confirmations_travel_with_the_case(client: TestClient) -> None:
    case = load(client)
    checked = {"checked": {"src.s1.gross_wage": "48250.60"}}
    assert client.patch(f"/assessments/{case}", json={"interview": checked}).status_code == 200
    file = client.get(f"/assessments/{case}/export").json()
    copied = client.post("/import", json=file)
    assert copied.status_code == 201, copied.text
    copy = copied.json()["id"]
    assert client.get(f"/assessments/{copy}").json()["interview"] == checked


def test_nothing_to_look_at_without_a_result(client: TestClient) -> None:
    assert review(client, load(client, {"src.s1.wage_tax": None})) is None
