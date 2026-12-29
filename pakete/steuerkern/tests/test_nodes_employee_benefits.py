"""Mobility premium, savings bonus and tax-free wages after the retirement age (E3j, synthetic)."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest
from builders import build, couple, euro, salaried, single, single_parent, status, value

REQUEST = {"hh.mobility_premium_request": True, "tp.a.church_member": False}


def _commuter(wages: int, km: int = 40, days: int = 200, year: int = 2026, **facts: Any) -> Any:
    own = {
        "src.s1.commuting_km": km,
        "src.s1.commuting_days": days,
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "1",
        **REQUEST,
        **{key.replace("__", "."): val for key, val in facts.items()},
    }
    return salaried(wages, facts=own, year=year)


def test_mobility_premium_on_the_kilometres_from_21() -> None:
    # Allowance 40 x 200 x 0.38 = 3,040, from km 21 1,520. Above the lump sum: 1,810, so 1,520 count in full.
    # Taxable 13,000 - 3,040 - 36 = 9,924, gap to 12,348: 2,424. 14 % of 1,520 = 212.80.
    case = _commuter(13000, src__s1__wage_tax="50")
    assert euro(case, "mobility_premium") == D("212.80")
    assert value(case, "balance").value.income_tax.betrag == D("-262.80")


def test_mobility_premium_only_above_the_lump_sum() -> None:
    # 30 x 150 x 0.38 = 1,710, from km 21 570; 1,710 - 1,230 = 480 count: 67.20.
    assert euro(_commuter(10000, 30, 150), "mobility_premium") == D("67.20")
    # With 90 other expenses the whole 570 count: 79.80.
    assert euro(_commuter(10000, 30, 150, src__s1__other_work_expenses="90"), "mobility_premium") == D(
        "79.80"
    )


def test_mobility_premium_limited_by_the_basic_allowance() -> None:
    # Taxable 15,000 - 3,076 = 11,924: gap 424, 14 % = 59.36.
    assert euro(_commuter(15000), "mobility_premium") == D("59.36")
    # Taxable 12,294: gap 54, 7.56 is below 10 EUR.
    assert euro(_commuter(15370), "mobility_premium") == 0
    assert euro(_commuter(20000), "mobility_premium") == 0
    assert euro(_commuter(13000, hh__mobility_premium_request=False), "mobility_premium") == 0


def test_mobility_premium_2025_uses_the_rates_of_the_year() -> None:
    # 20 x 200 x 0.30 + 20 x 200 x 0.38 = 2,720; above the lump sum 1,490 (< 1,520): 208.60.
    assert euro(_commuter(13000, year=2025), "mobility_premium") == D("208.60")


def test_mobility_premium_joint_uses_twice_the_basic_allowance() -> None:
    # Income 12,000 - 3,040 = 8,960 and 16,000 - 1,230 = 14,770, taxable 23,730 - 72 = 23,658.
    # Gap 24,696 - 23,658 = 1,038: 145.32.
    facts = {"hh.mobility_premium_request": True, "src.s1.commuting_km": 40, "src.s1.commuting_days": 200}
    assert euro(couple(12000, 16000, facts=facts), "mobility_premium") == D("145.32")


def test_mobility_premium_for_family_trips() -> None:
    # 200 km x 40 trips: from km 21 180 x 40 x 0.38 = 2,736. All trips 3,040, above the lump sum 1,810.
    trips = {
        "src.s1.double_household": True,
        "src.s1.dhh_own_household": True,
        "src.s1.dhh_months": 12,
        "src.s1.dhh_trip_km": 200,
        "src.s1.dhh_family_trips": 40,
        **REQUEST,
    }
    assert euro(salaried(12000, facts=trips), "mobility_premium") == D("253.40")
    refused = salaried(12000, facts={**trips, "src.s1.dhh_reimbursement": "100"})
    assert status(refused, "mobility_premium") == "unsupported"


@pytest.mark.parametrize(
    "extra",
    [
        {"src__s1__commuting_tax_free_reimbursement": "100"},
        {"src__s1__public_transport_costs": "3500"},
        {"km": 80},  # 80 x 200 x 0.38 = 6,080: above the cap of 4,500 without an own car
    ],
)
def test_mobility_premium_refuses_unclear_allowances(extra: dict[str, Any]) -> None:
    assert status(_commuter(13000, **extra), "mobility_premium") == "unsupported"


def test_mobility_premium_with_a_business() -> None:
    def case(**facts: Any) -> Any:
        own = {f"src.w.{key}": val for key, val in facts.items()}
        return build(other_sources=(("w", "a", "self_employed"),), facts={**REQUEST, **own})

    # 30 x 100 days: 10 x 100 x 0.38 = 380 from km 21; no lump sum for a business.
    cash = {
        "cash_accounting": True,
        "eur_revenue": "9000",
        "eur_commute_km": 30,
        "eur_commute_days": 100,
        "eur_commute_own_car": True,
        "eur_business_vehicle": False,
    }
    assert euro(case(**cash), "mobility_premium_basis", "a") == 380
    assert status(case(profit="9000"), "mobility_premium_basis", "a") == "unsupported"


def _saver(taxable: int, **facts: Any) -> Any:
    return single(taxable, facts={f"tp.a.{key}": val for key, val in facts.items()})


def test_savings_bonus() -> None:
    # Funds 400 x 20 % = 80; building savings at most 470 x 9 % = 42.30, rounded up 43.
    assert euro(_saver(40000, savings_funds="480", savings_building="500"), "employee_savings_bonus") == 123
    # 391.10 is sent as 392: 78.40, rounded up 79.
    assert euro(_saver(30000, savings_funds="391.10"), "employee_savings_bonus") == 79
    assert euro(_saver(40001, savings_funds="400"), "employee_savings_bonus") == 0
    assert euro(_saver(30000), "employee_savings_bonus") == 0


def test_savings_bonus_always_deducts_the_child_allowances() -> None:
    # 46,500 - 1,230 - 4,260 - 36 = 40,974; minus the allowances (2026: 9,756 / 2 = 4,878) 36,096.
    assert euro(single_parent(46500, facts={"tp.a.savings_funds": "400"}), "employee_savings_bonus") == 80


def test_savings_bonus_joint_limit() -> None:
    def case(wage: int) -> Any:
        return couple(wage, 42532, facts={"tp.a.savings_funds": "400", "tp.b.savings_funds": "200"})

    # 40,000 + 42,532 - 2,532 = 80,000: 80 + 40.
    assert euro(case(40000), "employee_savings_bonus") == 120
    assert euro(case(40001), "employee_savings_bonus") == 0


def test_savings_bonus_refused_cases() -> None:
    # Flat-rate capital income 2,000 - 1,000 = 1,000 would lift 39,500 above the limit, 39,000 not.
    assert status(_saver(39500, savings_funds="400", cap_other="2000"), "employee_savings_bonus") == (
        "unsupported"
    )
    assert euro(_saver(39000, savings_funds="400", cap_other="2000"), "employee_savings_bonus") == 80
    several = _saver(30000, savings_funds="400", savings_several_contracts=True)
    assert status(several, "employee_savings_bonus") == "unsupported"


def _retired(birth: str = "1955-03-10", months: int = 12, tax_free: str = "24000", **facts: Any) -> Any:
    own = {
        "tp.a.birth_date": birth,
        "tp.a.active_pension_months": months,
        "src.s1.active_pension_tax_free": tax_free,
        **{f"src.s1.{key}": val for key, val in facts.items()},
    }
    return salaried(12000, facts=own)


def test_tax_free_wages_split_the_work_expenses() -> None:
    # 12,000 of 36,000 are taxed. Costs 3,000: 1,000 (BMF example), so the lump sum of 1,230 stays.
    assert euro(_retired(other_work_expenses="3000"), "work_expenses", "a") == 1230
    # Costs 6,000: 2,000; union fees 300: 100 beside it.
    assert euro(_retired(other_work_expenses="6000", union_fees="300"), "work_expenses", "a") == 2100
    assert euro(_retired(), "employment_income", "a") == 10770


@pytest.mark.parametrize(
    ("birth", "months"),
    # 1960: 66 years and 4 months. Born 1 January: complete at the end of December 2025, reached in April.
    [("1960-01-01", 8), ("1960-01-02", 7), ("1959-08-01", 12), ("1940-05-05", 12)],
)
def test_months_after_the_standard_retirement_age(birth: str, months: int) -> None:
    amount = str(2000 * months)
    assert euro(_retired(birth, months, amount), "active_pension_wages", "a") == 2000 * months
    if months < 12:
        assert status(_retired(birth, months + 1, amount), "active_pension_wages", "a") == "unsupported"


@pytest.mark.parametrize(
    "case",
    [
        _retired(tax_free="24000.01"),
        _retired("1970-01-01", 0),
        _retired(active_pension_missed=True),
        _retired(active_pension_full_health=True),
        _retired(months=6, tax_free="12000", other_work_expenses="2000"),
    ],
)
def test_tax_free_wages_refused_cases(case: Any) -> None:
    assert status(case, "work_expenses", "a") == "unsupported"


def test_tax_free_wages_do_not_exist_in_2025() -> None:
    facts = {
        "tp.a.birth_date": "1950-01-01",
        "tp.a.active_pension_months": 12,
        "src.s1.active_pension_tax_free": "1000",
    }
    assert status(salaried(12000, facts=facts, year=2025), "work_expenses", "a") == "unsupported"


def test_savings_bonus_2024() -> None:
    # 2024 on: 40,000 for both kinds (Zukunftsfinanzierungsgesetz).
    both = {"tp.a.savings_funds": "400", "tp.a.savings_building": "470"}
    assert euro(single(40000, year=2024, facts=both), "employee_savings_bonus") == 123
    assert euro(single(40001, year=2024, facts=both), "employee_savings_bonus") == 0
