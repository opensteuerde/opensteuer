"""What the page about the company car shows, and the one answer it shares with the business trips."""

from __future__ import annotations

from typing import Any

from conftest import employee, put_all
from fastapi.testclient import TestClient

# 0.03 % of 40,000 for 20 km are 240.00 a month, one trip is 16.00 (BMF 03.03.2022, Rn. 13).
CAR: dict[str, bool | str] = {
    "company_car": True,
    "company_car_method": "flat",
    "company_car_payslips": True,
    "company_car_contract": False,
    "company_car_special": "none",
    "company_car_periods": "1",
    "company_car_1_from": "1",
    "company_car_1_to": "12",
    "company_car_1_private": "400",
    "company_car_1_commute": "240",
    "company_car_days": ",".join(
        f"2026-{month:02}-{day:02}" for month in range(1, 5) for day in range(1, 21)
    ),
}


def ask(client: TestClient, case: int, **answers: Any) -> dict[str, Any]:
    response = client.post(f"/assessments/{case}/company-car/s1", json={"answers": answers})
    assert response.status_code == 200, response.text
    return dict(response.json())


def answers_of(client: TestClient, case: int) -> dict[str, Any]:
    return {
        f["key"]: f["current"]["value"]
        for f in client.get(f"/assessments/{case}/facts").json()
        if f["current"]
    }


def test_the_tax_saved_by_80_trips_instead_of_180(client: TestClient) -> None:
    case = employee(client)
    before = answers_of(client, case)
    view = ask(client, case, **CAR)
    # 2,880 less 80 x 16 = 1,600 off the wage. Taxable 48,400 instead of 50,000: z = 3.0601,
    # (173.10 z + 2,397) z + 1,034.87 = 9,990 instead of 10,548 (§ 32a Abs. 1 Nr. 3 EStG 2026).
    assert (view["reduction"], view["saving"], view["refusal"]) == ("1600.00", "558.00", None)
    line = view["lines"][0]
    assert (line["trips"], line["by_trips"], line["commute"]) == (80, "1280.00", "2880.00")
    # 4,800 for private trips and 2,880 or 1,280 for the way.
    assert (line["taxed"], line["right"]) == ("7680.00", "6080.00")
    assert view["rates"] == {
        "month_percent": "0.03", "trip_percent": "0.002", "trips_per_month": "15", "max_trips": "180",
    }  # fmt: skip
    assert answers_of(client, case) == before


def test_without_proof_no_number_changes(client: TestClient) -> None:
    case = employee(client)
    for missing in ({"company_car_method": "unknown"}, {"company_car_payslips": False}):
        view = ask(client, case, **{**CAR, **missing})
        assert (view["reduction"], view["saving"], view["lines"]) == ("0.00", "0.00", [])


def test_the_stored_answers_count_and_the_form_goes_first(client: TestClient) -> None:
    case = employee(client)
    put_all(client, case, {f"src.s1.{name}": value for name, value in CAR.items()})
    assert ask(client, case)["saving"] == "558.00"
    assert ask(client, case, company_car_days=None)["saving"] == "0.00"
    assert ask(client, case, company_car_1_commute=None)["reduction"] is None


def test_months_that_overlap_are_refused_in_words(client: TestClient) -> None:
    view = ask(client, employee(client), **{**CAR, "company_car_1_from": "5", "company_car_1_to": "2"})
    assert view["refusal"]["code"] == "company_car_months"
    assert view["reduction"] is None


def test_holidays_of_the_state_or_of_all_states(client: TestClient) -> None:
    case = employee(client)
    everywhere = ask(client, case)["holidays"]
    # Ascension Day is one everywhere, Epiphany only in some states.
    assert "2026-05-14" in everywhere and "2026-01-06" not in everywhere
    put_all(client, case, {"tp.a.state": "BW"})
    assert "2026-01-06" in ask(client, case)["holidays"]


def test_unknown_employer_and_other_answers(client: TestClient) -> None:
    case = employee(client)
    url = f"/assessments/{case}/company-car"
    assert client.post(f"{url}/s9", json={"answers": {}}).status_code == 404
    assert client.post(f"{url}/s1", json={"answers": {"gross_wage": "1"}}).status_code == 422


def test_the_trips_do_not_ask_again_and_follow_a_changed_answer(client: TestClient) -> None:
    case = employee(client)
    trips = f"/assessments/{case}/trips/s1"
    assert client.get(trips).json()["company_car"] is None
    put_all(client, case, {"src.s1.company_car": False})
    assert client.get(trips).json()["company_car"] is False
    assert client.put(f"{trips}/way", json={"way": "trips"}).status_code == 200
    ride = {"place": "Kassel", "start": "2026-03-04T07:00", "end": "2026-03-04T18:00", "km": 100}
    assert client.post(trips, json={"trips": [ride]}).status_code == 201
    assert answers_of(client, case)["src.s1.travel_car_km"] == "100"
    # The own car does not count beside a company car (BFH 21.01.2026, VI R 30/24).
    put_all(client, case, {"src.s1.company_car": True})
    assert answers_of(client, case).get("src.s1.travel_car_km", "0") == "0"
    assert client.get(trips).json()["typed"] is False
    # The page of the trips changes the same answer.
    assert client.put(f"{trips}/company-car", json={"company_car": False}).status_code == 200
    assert answers_of(client, case)["src.s1.company_car"] is False
    assert answers_of(client, case)["src.s1.travel_car_km"] == "100"
