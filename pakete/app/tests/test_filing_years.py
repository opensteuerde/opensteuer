"""Who has to file, and which earlier years are still open."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.filing_years import earlier_years

YEARS = (2023, 2024, 2025, 2026)


def _years(today: date, **more: object) -> dict[int, dict[str, object]]:
    return {item["year"]: item for item in earlier_years(YEARS, today, **more)["years"]}  # type: ignore[arg-type]


def test_four_years_for_a_voluntary_return_and_seven_for_a_late_one() -> None:
    day = date(2027, 1, 1)
    found = earlier_years(YEARS, day)
    # The voluntary return for 2022 ended with 31 December 2026, the day before.
    assert found["closed"] == 2022
    assert [item["year"] for item in found["years"]] == [2026, 2025, 2024, 2023]
    oldest = _years(day)[2023]
    assert (oldest["voluntary"], oldest["voluntary_over"], oldest["days_left"]) == ("2027-12-31", False, 364)
    assert (oldest["mandatory"], oldest["mandatory_over"]) == ("2024-09-02", True)
    # § 170 Abs. 2 Satz 1 Nr. 1 AO: three more years at most; 31 December 2030 is a Tuesday.
    assert oldest["mandatory_last"] == "2030-12-31"


def test_a_year_that_still_runs_is_left_out_and_the_last_day_counts() -> None:
    before = earlier_years(YEARS, date(2026, 12, 31))
    assert before["closed"] == 2021
    assert [item["year"] for item in before["years"]] == [2025, 2024, 2023]
    assert _years(date(2027, 12, 31))[2023]["voluntary_over"] is False
    # 1 January 2028: 2023 is over for voluntary returns, but is still named for those who had to file.
    after = earlier_years(YEARS, date(2028, 1, 1))
    assert after["closed"] == 2023
    assert after["years"][-1]["voluntary_over"] is True


def test_what_is_started_or_filed_is_known_for_all_years_of_the_people(client: TestClient) -> None:
    plain = client.get("/earlier-years").json()["years"]
    assert {(item["case"], item["filed"]) for item in plain} == {(None, None)}
    case = new_assessment(client)
    client.patch(
        f"/assessments/{case}", json={"interview": {"filed_years": {"2024": True, "2023": False, "x": 1}}}
    )
    own = client.get(f"/assessments/{case}").json()["year"]
    found = {y["year"]: y for y in client.get("/earlier-years", params={"assessment": case}).json()["years"]}
    assert found[2024]["filed"] is True and found[2023]["filed"] is False
    assert found.get(own, {"case": case})["case"] == case


def _duty(client: TestClient, case: int) -> dict[str, object]:
    view = client.get(f"/assessments/{case}/overview").json()
    kinds = {"must": "mandatory", "need_not": "application", "unknown": None}
    assert view["filing_kind"] == kinds[view["duty"]["state"]]
    return view["duty"]  # type: ignore[no-any-return]


def test_an_employee_need_not_file_until_something_obliges(client: TestClient) -> None:
    case = employee(client)
    assert _duty(client, case) == {"state": "need_not", "reasons": [], "missing": [], "doubt": None}
    put_all(client, case, {"tp.a.benefit_parental": "3000"})
    assert _duty(client, case) == {
        "state": "must",
        "reasons": ["§ 46 Abs. 2 Nr. 1 EStG"],
        "missing": [],
        "doubt": None,
    }


@pytest.mark.parametrize(("annual", "state"), [("12000", "need_not"), ("30000", "must")])
def test_without_wages_the_total_income_decides(client: TestClient, annual: str, state: str) -> None:
    case = new_assessment(client)
    for body in (
        {"kind": "taxpayer", "id": "a"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "pension"},
    ):
        assert client.post(f"/assessments/{case}/entities", json=body).status_code == 201
    put_all(
        client,
        case,
        {
            "tp.a.birth_date": "1955-01-01",
            "tp.a.church_member": False,
            "tp.a.health_cost_support": False,
            "src.s1.pension_kind": "statutory",
            "src.s1.pension_annual": annual,
            "src.s1.pension_start_year": "2021",
            "src.s1.pension_exempt_amount": "2000",
        },
    )
    assert _duty(client, case)["state"] == state


def test_a_case_without_answers_says_nothing_about_a_duty(client: TestClient) -> None:
    case = new_assessment(client)
    assert _duty(client, case)["state"] == "unknown"


def test_one_open_answer_leaves_the_duty_open_everywhere(client: TestClient) -> None:
    case = employee(client)
    body = {"kind": "source", "id": "s2", "taxpayer_id": "a", "source_kind": "employment"}
    assert client.post(f"/assessments/{case}/entities", json=body).status_code == 201
    second = {"gross_wage": "5000", "tax_class": "1", "wage_tax": "300", "employer_subsidy": False}
    put_all(client, case, {f"src.s2.{name}": value for name, value in second.items()})
    put_all(client, case, {"tp.a.concurrent_employment": False})
    found = _duty(client, case)
    assert (found["state"], found["missing"]) == ("unknown", ["tp.a.bonus_without_earlier_wages"])
    assert client.get(f"/assessments/{case}/filing").json()["duty"] == found
    put_all(client, case, {"tp.a.bonus_without_earlier_wages": False})
    assert _duty(client, case)["state"] == "need_not"
