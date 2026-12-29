"""Business trips one by one: the days they give, the same figures as the totals, and nothing doubled."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

import pytest
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.catalogue import places
from opensteuer_app.trip_rules import PLACES, Trip, facts_of, outcome_of, problem_of
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.model import Assessment, Fact, IncomeSource, Taxpayer

YEAR = 2025


def trip(start: str, end: str, place: str = "Kassel", **more: Any) -> dict[str, Any]:
    return {"place": place, "start": f"2025-{start}", "end": f"2025-{end}", **more}


def outcomes(*given: dict[str, Any], company_car: bool | None = None) -> list[dict[str, Any]]:
    trips = [Trip(id=f"{n:012x}", **one) for n, one in enumerate(given)]
    assert [problem_of(one, trips, YEAR) for one in trips] == [None] * len(trips)
    return [
        {
            "days": [(str(day.date)[5:], day.kind, str(day.amount.betrag)) for day in found.days],
            "why": [day.why for day in found.days if day.kind == "none"],
            "amount": str(found.amount.betrag),
        }
        for found in outcome_of(trips, YEAR, company_car)
    ]


def facts(*given: dict[str, Any]) -> dict[str, bool | str]:
    trips = [Trip(id=f"{n:012x}", **one) for n, one in enumerate(given)]
    return facts_of(outcome_of(trips, YEAR, None), None)


# -- the days ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "days"),
    [
        ("03-04T08:00", "03-04T16:00", [("03-04", "none", "0.00")]),
        ("03-04T08:00", "03-04T16:01", [("03-04", "partial", "14.00")]),
        ("03-04T18:00", "03-06T00:00", [("03-04", "partial", "14.00"), ("03-05", "full", "28.00")]),
        ("03-04T18:00", "03-05T19:00", [("03-04", "partial", "14.00"), ("03-05", "partial", "14.00")]),
        (
            "03-04T18:00",
            "03-06T01:00",
            [("03-04", "partial", "14.00"), ("03-05", "full", "28.00"), ("03-06", "partial", "14.00")],
        ),
    ],
    ids=["exactly 8 hours", "over 8 hours", "ends at midnight", "two days", "three days"],
)
def test_the_days_of_one_trip(start: str, end: str, days: list[Any]) -> None:
    assert outcomes(trip(start, end))[0]["days"] == days


@pytest.mark.parametrize(
    ("start", "end", "night", "days"),
    [
        # BMF 25.11.2020 example 32: 17:00 to 1:30 counts for the first day.
        ("05-05T17:00", "05-06T01:30", False, ["14.00", "0.00"]),
        # Example 30: 19:30 to 6:00 counts for the second day.
        ("05-05T19:30", "05-06T06:00", False, ["0.00", "14.00"]),
        ("05-05T20:00", "05-06T04:00", False, ["0.00", "0.00"]),
        ("05-05T20:00", "05-06T04:00", True, ["14.00", "14.00"]),
    ],
)
def test_two_days_over_midnight(start: str, end: str, night: bool, days: list[str]) -> None:
    assert [day[2] for day in outcomes(trip(start, end, night=night))[0]["days"]] == days
    asked = Trip(id="0" * 12, **trip(start, end))
    assert problem_of(asked, [], YEAR) == "night_needed"


def test_without_times_the_days_and_one_answer_are_enough() -> None:
    away = trip("03-04T00:00", "03-06T00:00", hours="long")
    assert [day[2] for day in outcomes(away)[0]["days"]] == ["14.00", "28.00", "14.00"]
    two_days = trip("03-04T00:00", "03-05T00:00", hours="long")
    assert [day[2] for day in outcomes(two_days)[0]["days"]] == ["14.00", "14.00"]
    assert outcomes(trip("03-04T00:00", "03-04T00:00", hours="long"))[0]["amount"] == "14.00"
    assert outcomes(trip("03-04T00:00", "03-04T00:00", hours="short"))[0]["why"] == ["short"]
    # What stands in for a short day never makes another one long.
    given = [trip("03-04T13:00", "03-04T21:00"), trip("03-04T00:00", "03-04T00:00", "Ulm", hours="short")]
    assert [one["amount"] for one in outcomes(*given)] == ["0.00", "0.00"]
    with pytest.raises(ValueError, match="single day"):
        Trip(id="0" * 12, **trip("03-04T00:00", "03-05T00:00", hours="short"))


@pytest.mark.parametrize(
    ("start", "end", "place", "hours", "problem"),
    [
        ("03-06T00:00", "03-07T00:00", "Ulm", "long", None),
        ("03-04T00:00", "03-04T00:00", "Ulm", "long", None),
        ("03-05T00:00", "03-05T00:00", "Ulm", "short", "overlap"),
        ("03-05T00:00", "03-07T00:00", "Ulm", "long", "overlap"),
        ("03-06T00:00", "03-06T00:00", "kassel", "long", "overlap"),
        ("03-05T09:00", "03-05T10:00", "Ulm", "exact", "overlap"),
        ("03-07T00:00", "03-07T00:00", "Kassel", "long", None),
    ],
)
def test_without_times_the_days_say_what_overlaps(
    start: str, end: str, place: str, hours: str, problem: str | None
) -> None:
    there = Trip(id="1" * 12, **trip("03-04T00:00", "03-06T00:00", hours="long"))
    other = Trip(id="2" * 12, **trip(start, end, place, hours=hours))
    assert problem_of(other, [there], YEAR) == problem_of(there, [other], YEAR) == problem


def test_new_year_belongs_to_two_years() -> None:
    away = {"place": "Kassel", "start": "2024-12-30T07:00", "end": "2025-01-02T18:00"}
    one = Trip(id="0" * 12, **away)
    in_2024 = outcome_of([one], 2024, None)[0]
    in_2025 = outcome_of([one], 2025, None)[0]
    assert [day.kind for day in in_2024.days] == ["partial", "full", "none", "none"]
    assert [day.kind for day in in_2025.days] == ["none", "none", "full", "partial"]
    assert {day.why for day in in_2025.days if day.kind == "none"} == {"other_year"}


def test_abroad_the_last_place_counts_for_the_way_back() -> None:
    abroad = [{"day": 0, "place": "belgien"}, {"day": 2, "place": "niederlande"}]
    found = facts(trip("03-03T06:00", "03-06T22:00", "Brüssel", countries=abroad))
    assert found["travel_abroad"] is True
    assert found["travel_days_full"] == found["travel_days_partial"] == "0"
    assert (found["trip_abroad_1_place"], found["trip_abroad_2_place"]) == ("belgien", "niederlande")
    assert (found["trip_abroad_1_days_partial"], found["trip_abroad_1_days_full"]) == ("1", "1")
    assert (found["trip_abroad_2_days_partial"], found["trip_abroad_2_days_full"]) == ("1", "1")


def test_meals_paid_by_the_employer() -> None:
    """BMF 25.11.2020 example 48: 14 + 0 + 8.40 EUR."""
    meals = {1: ["breakfast", "lunch", "dinner"], 2: ["breakfast"]}
    away = trip("03-04T07:00", "03-06T18:00", meals=meals)
    assert [day[2] for day in outcomes(away)[0]["days"]] == ["14.00", "0.00", "8.40"]
    found = facts(away)
    assert found["travel_full_breakfast_days"] == found["travel_full_dinner_days"] == "1"
    assert found["travel_part_breakfast_only_days"] == "1"
    # Example 49: the meal before midnight cuts the allowance of the day after.
    late = trip("03-10T20:00", "03-11T04:30", night=False, meals={0: ["dinner"]})
    assert outcomes(late)[0]["amount"] == "2.80"


def test_costs_and_a_partial_refund() -> None:
    away = trip("03-04T07:00", "03-05T18:00", km=300, tickets="12.5", hotel="89.90", refund="100")
    # 28 + 90 + 12.50 + 89.90 - 100
    assert outcomes(away)[0]["amount"] == "120.40"
    assert outcomes(trip("03-04T07:00", "03-04T18:00", refund="20"))[0]["amount"] == "-6.00"


def test_the_own_car_beside_a_company_car() -> None:
    """BFH 21.01.2026, VI R 30/24."""
    own = trip("03-04T07:00", "03-04T18:00", km=100)
    assert outcomes(own, company_car=True)[0]["amount"] == "14.00"
    assert outcomes({**own, "car_needed": True}, company_car=True)[0]["amount"] == "44.00"


# -- several trips ----------------------------------------------------------------------------------------


def test_a_day_counts_once() -> None:
    back = trip("03-04T07:00", "03-05T10:00")
    off_again = trip("03-05T14:00", "03-06T18:00", "Ulm")
    first, second = outcomes(back, off_again)
    assert [day[2] for day in first["days"]] == ["14.00", "14.00"]
    assert [day[2] for day in second["days"]] == ["0.00", "14.00"]
    assert second["why"] == ["other_trip"]


def test_short_absences_of_a_day_add_up() -> None:
    """BMF 25.11.2020 example 29."""
    first, second = outcomes(trip("03-04T08:00", "03-04T12:00"), trip("03-04T14:30", "03-04T19:00", "Ulm"))
    assert (first["amount"], second["amount"]) == ("0.00", "14.00")


@pytest.mark.parametrize(("friday", "days"), [((5, 4), 4), ((4, 5), 5)])
def test_nights_in_a_row_as_in_example_30(friday: tuple[int, int], days: int) -> None:
    hours = [(5, 4), (5, 4), (5, 4), (4.5, 5 if days == 4 else 4), friday]
    trips = []
    for n, (evening, morning) in enumerate(hours):
        midnight = datetime(2025, 3, 11) + timedelta(days=n)
        start, end = midnight - timedelta(hours=evening), midnight + timedelta(hours=morning)
        trips.append({"place": "Tour", "start": start, "end": end, "night": False})
    assert sum(found["amount"] == "14.00" for found in outcomes(*trips)) == days


def _weeks(first: str, weeks: int, place: str = "Kassel") -> list[dict[str, Any]]:
    """Monday to Thursday each week."""
    monday = datetime.fromisoformat(first)
    return [
        {
            "place": place,
            "start": monday + timedelta(weeks=n, hours=7),
            "end": monday + timedelta(weeks=n, days=3, hours=18),
        }
        for n in range(weeks)
    ]


def test_three_months_at_one_place() -> None:
    long = outcomes(*_weeks("2025-03-03", 16))
    # From 3 June on nothing counts for meals any more.
    assert [found["amount"] for found in long[:13]] == ["84.00"] * 13
    assert long[13]["days"][0] == ("06-02", "partial", "14.00")
    assert long[13]["why"] == ["limit"] * 3
    assert [found["amount"] for found in long[14:]] == ["0.00"] * 2


@pytest.mark.parametrize(("pause", "counts"), [(3, False), (4, True)])
def test_a_break_of_four_weeks_starts_anew(pause: int, counts: bool) -> None:
    """From Thursday 29 May to a Monday: 24 free days are not enough, 31 are."""
    before = _weeks("2025-03-03", 13)
    after = _weeks("2025-06-23" if pause == 3 else "2025-06-30", 1)
    assert (outcomes(*before, *after)[-1]["amount"] == "84.00") is counts


def test_two_days_a_week_are_never_too_long() -> None:
    weekly = [{**one, "end": one["start"] + timedelta(days=1, hours=11)} for one in _weeks("2025-01-06", 40)]
    assert {found["amount"] for found in outcomes(*weekly)} == {"28.00"}


# -- the same as the engine -------------------------------------------------------------------------------


def _engine(answers: dict[str, bool | str]) -> Euro:
    case = Assessment(
        year=YEAR,
        filing="single",
        taxpayers=(Taxpayer(id="a"),),
        sources=(IncomeSource(id="s1", taxpayer_id="a", kind="employment"),),
        facts=tuple(Fact(key=f"src.s1.{name}", value=v, origin="user") for name, v in answers.items()),
    )
    return Engine(case).value("business_travel_expenses", "a").value


def test_the_sum_is_what_the_engine_calculates() -> None:
    choice = random.Random(20251223)
    abroad = sorted(places(YEAR, PLACES))
    for _ in range(25):
        at, trips = datetime(2025, 1, 2), []
        while at.year == YEAR and len(trips) < 25:
            at += timedelta(minutes=choice.randrange(60, 20 * 24 * 60))
            start = at
            at += timedelta(minutes=choice.choice([choice.randrange(60, 1440), choice.randrange(60, 8000)]))
            if at.year != YEAR:
                break
            days = range((at.date() - start.date()).days + 1)
            some = ["breakfast", "lunch", "dinner"]
            trips.append(
                Trip(
                    id=f"{len(trips):012x}",
                    place=choice.choice(["Kassel", "Ulm", "Bonn"]),
                    start=start,
                    end=at,
                    night=choice.random() < 0.5,
                    countries=[{"day": 0, "place": choice.choice(abroad[:20])}]
                    if choice.random() < 0.4
                    else [],
                    meals={
                        d: choice.sample(some, choice.randrange(4)) for d in days if choice.random() < 0.5
                    },
                    km=choice.randrange(400),
                    hotel=f"{choice.randrange(200)}.{choice.randrange(10, 100)}",
                    refund=str(choice.randrange(20)),
                )
            )
        found = outcome_of(trips, YEAR, None)
        total = Euro(0)
        for one in found:
            total = total + one.amount
        assert total == _engine(facts_of(found, None))


# -- the case ---------------------------------------------------------------------------------------------


def stored(client: TestClient, assessment: int) -> dict[str, Any]:
    found = client.get(f"/assessments/{assessment}/facts").json()
    return {
        f["key"].removeprefix("src.s1."): f["current"]["value"]
        for f in found
        if f["current"] and ("travel" in f["key"] or "trip_abroad" in f["key"])
    }


def start(client: TestClient, assessment: int, *, replace: bool = False, status: int = 200) -> Any:
    body = {"way": "trips", "replace": replace}
    answer = client.put(f"/assessments/{assessment}/trips/s1/way", json=body)
    assert answer.status_code == status, answer.text
    return answer.json()


def add(client: TestClient, assessment: int, *trips: dict[str, Any], status: int = 201) -> Any:
    answer = client.post(f"/assessments/{assessment}/trips/s1", json={"trips": list(trips)})
    assert answer.status_code == status, answer.text
    return answer.json()


def test_a_list_fills_the_yearly_answers(client: TestClient) -> None:
    case = employee(client, YEAR)
    base = f"/assessments/{case}/trips/s1"
    assert client.get(base).json()["way"] is None
    add(client, case, trip("03-04T07:00", "03-04T18:00"), status=409)
    start(client, case)
    assert client.get(f"/assessments/{case}").json()["trips"] == {"s1": "trips"}
    one = trip("03-04T07:00", "03-04T18:00", km=120)
    assert client.post(f"{base}/preview", json={"trip": one}).json()["amount"] == "50.00"
    assert stored(client, case) == {}
    view = add(client, case, one, trip("04-01T07:00", "04-03T18:00", "Ulm"))["view"]
    assert (view["total"], len(view["trips"])) == ("106.00", 2)
    now = stored(client, case)
    assert (now["travel_days_full"], now["travel_days_partial"], now["travel_car_km"]) == ("1", "3", "120")
    result = client.get(f"/assessments/{case}/result").json()
    assert "src.s1.travel_three_month_limit_ok" not in [m["key"] for m in result["missing"]]
    first, second = (each["trip"]["id"] for each in view["trips"])
    changed = client.put(f"{base}/{first}", json={"trip": {**one, "km": 20}}).json()["view"]
    assert changed["total"] == "76.00"
    client.delete(f"{base}/{second}")
    client.delete(f"{base}/{first}")
    assert stored(client, case) == {"business_travel": True}


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        (trip("03-05T07:00", "03-04T18:00"), "order"),
        (
            {**trip("03-05T07:00", "03-05T18:00"), "start": "2026-03-05T07:00", "end": "2026-03-05T18:00"},
            "other_year",
        ),
        (trip("03-04T17:00", "03-04T20:00"), "overlap"),
        (trip("03-07T07:00", "03-07T18:00", countries=[{"day": 0, "place": "atlantis"}]), "unknown_place"),
        (
            {"place": "Kassel", "start": "2024-12-03T07:00", "end": "2024-12-03T18:00", "km": 5},
            "costs_before",
        ),
    ],
)
def test_a_trip_that_cannot_be_is_refused(client: TestClient, given: dict[str, Any], problem: str) -> None:
    case = employee(client, YEAR)
    start(client, case)
    add(client, case, trip("03-04T07:00", "03-04T18:00"))
    before = stored(client, case)
    assert add(client, case, given, status=422)["detail"] == problem
    assert stored(client, case) == before


def test_changing_the_way_loses_and_doubles_nothing(client: TestClient) -> None:
    case = employee(client, YEAR)
    base = f"/assessments/{case}/trips/s1"
    typed = {"business_travel": True, "travel_days_partial": "5", "travel_car_km": "200"}
    put_all(client, case, {f"src.s1.{name}": value for name, value in typed.items()})
    assert start(client, case, status=409)["detail"] == "existing_needed"
    assert stored(client, case) == typed
    start(client, case, replace=True)
    # Without a trip the way back brings the old numbers again.
    client.put(f"{base}/way", json={"way": "totals"})
    assert stored(client, case) == typed
    start(client, case, replace=True)
    add(client, case, trip("03-04T07:00", "03-04T18:00"))
    from_trips = stored(client, case)
    assert (from_trips["travel_days_partial"], from_trips["travel_car_km"]) == ("1", "0")
    # The numbers stay for who goes on with totals, and the trips are there again afterwards.
    assert len(client.put(f"{base}/way", json={"way": "totals"}).json()["view"]["trips"]) == 1
    assert stored(client, case) == from_trips
    assert len(start(client, case)["view"]["trips"]) == 1
    assert stored(client, case) == from_trips


def test_a_driver_keeps_the_answer_about_nights_in_the_vehicle(client: TestClient) -> None:
    case = employee(client, YEAR)
    driver = {"src.s1.business_travel": True, "src.s1.travel_driver": True, "src.s1.travel_driver_days": "2"}
    put_all(client, case, driver)
    start(client, case)
    add(client, case, trip("03-04T07:00", "03-05T18:00"))
    assert (stored(client, case)["travel_driver"], stored(client, case)["travel_driver_days"]) == (True, "2")


def test_a_number_changed_elsewhere_is_asked_about(client: TestClient) -> None:
    case = employee(client, YEAR)
    base = f"/assessments/{case}/trips/s1"
    start(client, case)
    add(client, case, trip("03-04T07:00", "03-04T18:00"))
    put_all(client, case, {"src.s1.travel_days_partial": "9"})
    assert client.get(base).json()["typed"] is True
    second = trip("03-05T07:00", "03-05T18:00")
    assert add(client, case, second, status=409)["detail"] == "existing_needed"
    assert client.post(base, json={"trips": [second], "replace": True}).status_code == 201
    assert stored(client, case)["travel_days_partial"] == "2"


def test_a_business_has_no_employer(client: TestClient) -> None:
    case = new_assessment(client, year=YEAR)
    for body in (
        {"kind": "taxpayer", "id": "a"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "business"},
    ):
        assert client.post(f"/assessments/{case}/entities", json=body).status_code == 201
    start(client, case)
    one = trip("03-04T07:00", "03-05T18:00", hotel="80")
    for employer in ({"km": 10}, {"refund": "5"}, {"meals": {"0": ["lunch"]}}):
        assert add(client, case, {**one, **employer}, status=422)["detail"] == "employer_only"
    assert add(client, case, one)["view"]["total"] == "108.00"


def test_the_trips_travel_with_the_case_file(client: TestClient) -> None:
    case = employee(client, YEAR)
    start(client, case)
    view = add(client, case, trip("03-04T07:00", "03-06T18:00", meals={"1": ["lunch"]}))["view"]
    exported = client.get(f"/assessments/{case}/export").json()
    copy = client.post("/import", json=exported).json()
    assert client.get(f"/assessments/{copy['id']}/trips/s1").json() == view
    assert client.get(f"/assessments/{copy['id']}/export").json()["trips"] == exported["trips"]
    for broken in ({"s9": exported["trips"]["s1"]}, {"s1": {"trips": [{"id": "x"}]}}, ["s1"]):
        refused = client.post("/import", json={**exported, "trips": broken})
        assert (refused.status_code, refused.json()["detail"]) == (422, "Invalid case at: trips")


def test_the_trips_go_with_the_job_the_tile_and_the_case(client: TestClient) -> None:
    case = employee(client, YEAR)
    base = f"/assessments/{case}"
    start(client, case)
    add(client, case, trip("03-04T07:00", "03-04T18:00"))
    gone = [{"key": f"src.s1.{name}", "value": None} for name in stored(client, case)]
    assert client.post(f"{base}/changes", json={"facts": gone}).status_code == 200
    assert client.get(f"{base}/trips/s1").json()["trips"] == []
    start(client, case)
    add(client, case, trip("03-04T07:00", "03-04T18:00"))
    assert client.delete(f"{base}/entities/s1").status_code == 204
    assert client.get(base).json()["trips"] == {}
    assert client.get(f"{base}/trips/s1").status_code == 404
    assert client.delete(base).status_code == 204
