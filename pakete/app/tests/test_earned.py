"""What the answers brought: every amount is a difference of two results of the kernel."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient


def _balance(client: TestClient, case: int) -> Decimal:
    return Decimal(client.get(f"/assessments/{case}/result").json()["balance"]["total"])


def _earned(client: TestClient, case: int) -> dict[str, Any]:
    response = client.get(f"/assessments/{case}/earned")
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_nothing_was_earned_without_expenses(client: TestClient) -> None:
    assert _earned(client, employee(client)) == {"total": "0.00", "parts": []}


@pytest.mark.parametrize("year", [2025, 2026])
def test_the_areas_add_up_to_what_the_answers_changed(client: TestClient, year: int) -> None:
    case = employee(client, year)
    before = _balance(client, case)
    put_all(
        client,
        case,
        {"src.s1.other_work_expenses": "3000", "hh.donations": "500", "hh.craftsmen_labour": "1000"},
    )
    found = _earned(client, case)
    assert [part["group"] for part in found["parts"]] == ["job", "home", "provision"]
    assert sum(Decimal(part["amount"]) for part in found["parts"]) == Decimal(found["total"])
    assert Decimal(found["total"]) == before - _balance(client, case) > 0
    # 20 percent of the wages of craftsmen come off the tax itself (section 35a (3) of the income tax act).
    assert found["parts"][1] == {"group": "home", "topics": ["craftsmen"], "amount": "200.00"}


def test_what_stays_below_the_lump_sum_is_not_praised(client: TestClient) -> None:
    case = employee(client)
    put_all(client, case, {"src.s1.other_work_expenses": "100"})
    assert _earned(client, case)["parts"] == []


def test_tax_paid_in_advance_is_no_achievement(client: TestClient) -> None:
    case = employee(client)
    put_all(client, case, {"hh.prepaid_income_tax": "400"})
    assert _earned(client, case)["parts"] == []


def test_without_a_result_nothing_is_said(client: TestClient) -> None:
    case = new_assessment(client)
    assert (
        client.post(f"/assessments/{case}/entities", json={"kind": "taxpayer", "id": "a"}).status_code == 201
    )
    assert _earned(client, case) == {"total": None, "parts": []}
