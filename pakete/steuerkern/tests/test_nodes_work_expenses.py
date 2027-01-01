"""Structured work expenses (E3b-1): every block with hand-computed expected values."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build, euro, salaried, status, value

D = Decimal


def _facts(**facts: object) -> dict[str, object]:
    """Facts of source s1: `equipment_1_price=...` becomes `src.s1.equipment_1_price`."""
    return {f"src.s1.{name}": val for name, val in facts.items()}


def _case(year: int = 2026, **facts: object):
    return salaried(50000, facts=_facts(**facts), year=year)


def _item(n: int, **fields: object) -> dict[str, object]:
    return {f"equipment_{n}_{name}": val for name, val in fields.items()}


def _equipment(*items: dict[str, object], year: int = 2026):
    merged: dict[str, object] = {"equipment_items": len(items)}
    for item in items:
        merged.update(item)
    return _case(year, **merged)


# -- work equipment ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        # 952.00 gross is exactly 800 net at 19 percent: low-value asset, deducted at once
        (_item(1, price="952.00", month=3), "952.00"),
        # one cent above: 3 years from July = 6 of 36 months, 952.01 * 6 / 36 = 158.668.. -> 158.67
        (_item(1, price="952.01", month=7, life_years=3), "158.67"),
        # reduced VAT: 800 * 1.07 = 856.00 is the gross limit
        (_item(1, price="856.00", month=5, vat="reduced"), "856.00"),
        # 900 at reduced VAT is over the limit: 2 years from January = 12 of 24 months: 450
        (_item(1, price="900.00", month=1, vat="reduced", life_years=2), "450.00"),
        # no VAT: limit is 800 itself
        (_item(1, price="800.00", month=2, vat="none"), "800.00"),
        (
            _item(1, price="800.01", month=1, vat="none", life_years=4),
            "200.00",
        ),  # 800.01 * 12 / 48 = 200.0025
        # private share 40 percent: 500 * 60 / 100
        (_item(1, price="500.00", month=2, private_share=40), "300.00"),
        # monthly depreciation, bought in October: October to December = 3 of 48 months: 1200 * 3 / 48
        (_item(1, price="1200.00", month=10, life_years=4), "75.00"),
        # computer hardware: useful life 1 year, so the full 1,500 in the year of purchase
        (_item(1, price="1500.00", month=11, computer=True), "1500.00"),
        # purchased in 2025, 3 years from November: 2 months in 2025, 12 months in 2026: 1200 * 12 / 36
        (_item(1, price="1200.00", month=11, year=2025, life_years=3), "400.00"),
        # purchased in 2023 from May, 3 years: runs to April 2026, so 4 months: 1200 * 4 / 36 = 133.33
        (_item(1, price="1200.00", month=5, year=2023, life_years=3), "133.33"),
        # fully written off before 2026
        (_item(1, price="1200.00", month=1, year=2024, life_years=2), "0.00"),
        # a low-value asset of an earlier year was deducted then
        (_item(1, price="300.00", month=6, year=2025), "0.00"),
    ],
)
def test_equipment_single_item(item: dict[str, object], expected: str) -> None:
    assert euro(_equipment(item), "work_equipment_expenses", "a") == D(expected)


def test_equipment_items_add_up_and_two_sources_too() -> None:
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "src.s1.gross_wage": "30000",
            "src.s2.gross_wage": "30000",
            "src.s1.equipment_items": 2,
            "src.s1.equipment_1_price": "100.00",
            "src.s1.equipment_1_month": 1,
            "src.s1.equipment_2_price": "200.50",
            "src.s1.equipment_2_month": 12,
            "src.s2.equipment_items": 1,
            "src.s2.equipment_1_price": "49.50",
            "src.s2.equipment_1_month": 4,
        },
    )
    assert euro(assessment, "work_equipment_expenses", "a") == D("350.00")  # 100 + 200.50 + 49.50


def test_equipment_2025_uses_the_same_limits() -> None:
    assessment = _equipment(
        _item(1, price="952.00", month=3), _item(2, price="1200.00", month=7, life_years=2), year=2025
    )
    assert euro(assessment, "work_equipment_expenses", "a") == D("952.00") + D(
        "300.00"
    )  # 1200 * 6 / 24 = 300


def test_equipment_missing_life_years_makes_the_node_incomplete() -> None:
    result = value(_equipment(_item(1, price="1000.00", month=1)), "work_equipment_expenses", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("src.s1.equipment_1_life_years",)


@pytest.mark.parametrize(
    "item",
    [
        _item(1, price="100.00", month=0),  # month out of range
        _item(1, price="100.00", month=13),
        _item(1, price="100.00", month=1, year=2027),  # purchase after the tax year
        _item(1, price="100.00", month=1, private_share=101),
        _item(1, price="100.00", month=1, vat="other"),
        _item(1, price="-5.00", month=1),
        _item(1, price="2000.00", month=1, life_years=0),
        _item(1, price="2000.00", month=1, life_years="2.5"),
    ],
)
def test_equipment_invalid_input_is_not_supported(item: dict[str, object]) -> None:
    assert status(_equipment(item), "work_equipment_expenses", "a") == "unsupported"


# -- home office room and the interaction with the daily rate ------------------------------------------------


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"home_office_room": True, "home_office_room_months": 12}, "1260"),  # full lump sum
        ({"home_office_room": True, "home_office_room_months": 5}, "525"),  # 1260 * 5 / 12 = 105 per month
        (
            {"home_office_room": True, "home_office_room_months": 12, "home_office_room_costs": "2000"},
            "2000",
        ),  # actual
        (
            {"home_office_room": True, "home_office_room_months": 5, "home_office_room_costs": "400"},
            "525",
        ),  # lump sum
        (
            {"home_office_room": True, "home_office_room_months": 0, "home_office_room_costs": "900"},
            "0",
        ),  # never centre
        (
            {"home_office_room": False, "home_office_room_months": 12, "home_office_room_costs": "900"},
            "0",
        ),  # not claimed
        ({}, "0"),
    ],
)
def test_home_office_room(facts: dict[str, object], expected: str) -> None:
    assert euro(_case(**facts), "home_office_room_expenses", "a") == D(expected)


def test_home_office_room_months_of_two_sources_over_twelve_are_not_supported() -> None:
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "src.s1.gross_wage": "30000",
            "src.s2.gross_wage": "30000",
            "src.s1.home_office_room": True,
            "src.s1.home_office_room_months": 8,
            "src.s2.home_office_room": True,
            "src.s2.home_office_room_months": 8,
        },
    )
    assert status(assessment, "home_office_room_expenses", "a") == "unsupported"


def test_daily_rate_excludes_days_in_months_with_a_room() -> None:
    facts = {
        "home_office_days": 100,
        "home_office_room": True,
        "home_office_room_months": 6,
        "home_office_days_in_room_months": 60,
    }
    assessment = _case(**facts)
    assert euro(assessment, "home_office_allowance", "a") == D("240")  # (100 - 60) * 6
    assert euro(assessment, "home_office_room_expenses", "a") == D("630")  # 6 * 105


def test_daily_rate_without_a_room_keeps_all_days() -> None:
    assert euro(_case(home_office_days=100), "home_office_allowance", "a") == D("600")


def test_daily_rate_cap_applies_after_the_exclusion() -> None:
    facts = {
        "home_office_days": 250,
        "home_office_room": True,
        "home_office_room_months": 3,
        "home_office_days_in_room_months": 20,
    }
    assert euro(_case(**facts), "home_office_allowance", "a") == D("1260")  # 230 days, capped at 210 * 6


def test_room_and_daily_rate_together_in_work_expenses() -> None:
    facts = {
        "home_office_days": 100,
        "home_office_room": True,
        "home_office_room_months": 6,
        "home_office_days_in_room_months": 60,
        "other_work_expenses": "1000",
    }
    # 240 daily rate + 630 room + 1000 other = 1870, above the lump sum 1230
    assert euro(_case(**facts), "work_expenses", "a") == D("1870")


@pytest.mark.parametrize(
    "facts",
    [
        {  # more days in room months than home office days
            "home_office_days": 50,
            "home_office_room": True,
            "home_office_room_months": 6,
            "home_office_days_in_room_months": 60,
        },
        {  # days in room months, but no room months
            "home_office_days": 50,
            "home_office_room": True,
            "home_office_room_months": 0,
            "home_office_days_in_room_months": 10,
        },
    ],
)
def test_daily_rate_inconsistent_room_days_are_not_supported(facts: dict[str, object]) -> None:
    assert status(_case(**facts), "home_office_allowance", "a") == "unsupported"


# -- training ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("costs", "reimbursed", "expected"),
    [
        ("800", "300", "500"),
        ("800", "0", "800"),
        ("800", "800", "0"),
        ("800", "1000", "0"),  # reimbursement above the costs: not below 0
        ("0", "0", "0"),
    ],
)
def test_training_expenses(costs: str, reimbursed: str, expected: str) -> None:
    assessment = _case(training_costs=costs, training_reimbursement=reimbursed)
    assert euro(assessment, "training_expenses", "a") == D(expected)


# -- business trips ----------------------------------------------------------------------------------------

TRIP = {"business_travel": True, "travel_three_month_limit_ok": True}


def test_trip_car_km_and_costs_without_meals() -> None:
    facts = {**TRIP, "travel_car_km": 500, "travel_other_costs": "50.00", "travel_accommodation": "200.00"}
    assert euro(_case(**facts), "business_travel_expenses", "a") == D("400.00")  # 500 * 0.30 + 50 + 200


def test_trip_meal_allowances_with_provided_meals() -> None:
    facts = {
        **TRIP,
        "travel_days_full": 3,  # 3 * 28 = 84
        "travel_days_partial": 4,  # 4 * 14 = 56
        "travel_full_breakfast_days": 2,  # 2 * 5.60 = 11.20
        "travel_full_lunch_days": 1,  # 11.20
        "travel_full_dinner_days": 1,  # 11.20
        "travel_part_breakfast_only_days": 1,  # 5.60
        "travel_part_one_main_meal_days": 1,  # 11.20
        "travel_part_two_meals_days": 1,  # whole 14
    }
    # 140 - (33.60 + 30.80) = 75.60
    assert euro(_case(**facts), "business_travel_expenses", "a") == D("75.60")


def test_trip_all_meals_provided_leave_nothing() -> None:
    facts = {
        **TRIP,
        "travel_days_full": 2,
        "travel_full_breakfast_days": 2,
        "travel_full_lunch_days": 2,
        "travel_full_dinner_days": 2,
    }
    assert euro(_case(**facts), "business_travel_expenses", "a") == D(
        "0.00"
    )  # 20 + 40 + 40 percent of 28 per day


def test_trip_reimbursement_reduces_and_sum_stays_above_zero() -> None:
    facts = {**TRIP, "travel_car_km": 500, "travel_other_costs": "50.00", "travel_accommodation": "200.00"}
    assert euro(_case(**facts, travel_reimbursement="100.00"), "business_travel_expenses", "a") == D("300.00")
    assert euro(_case(**facts, travel_reimbursement="900.00"), "business_travel_expenses", "a") == D("0.00")


def test_trip_total_of_the_documented_example() -> None:
    facts = {
        **TRIP,
        "travel_car_km": 500,  # 150.00
        "travel_other_costs": "50.00",
        "travel_accommodation": "200.00",
        "travel_reimbursement": "100.00",
        "travel_days_full": 3,
        "travel_days_partial": 4,
        "travel_full_breakfast_days": 2,
        "travel_full_lunch_days": 1,
        "travel_full_dinner_days": 1,
        "travel_part_breakfast_only_days": 1,
        "travel_part_one_main_meal_days": 1,
        "travel_part_two_meals_days": 1,
    }
    assert euro(_case(**facts), "business_travel_expenses", "a") == D(
        "375.60"
    )  # 150 + 50 + 75.60 + 200 - 100


@pytest.mark.parametrize(
    "facts",
    [
        {**TRIP, "travel_abroad": True},  # country rates: issue 56
        {"business_travel": True, "travel_three_month_limit_ok": False, "travel_days_full": 1},
        {**TRIP, "travel_days_full": 1, "travel_full_lunch_days": 2},  # more lunches than full days
        {
            **TRIP,
            "travel_days_partial": 1,
            "travel_part_breakfast_only_days": 1,
            "travel_part_two_meals_days": 1,
        },
    ],
)
def test_trip_unsupported_cases(facts: dict[str, object]) -> None:
    assert status(_case(**facts), "business_travel_expenses", "a") == "unsupported"


def test_trip_without_the_three_month_answer_is_incomplete() -> None:
    result = value(_case(business_travel=True, travel_days_partial=2), "business_travel_expenses", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("src.s1.travel_three_month_limit_ok",)


def test_trip_facts_are_ignored_without_the_gate() -> None:
    assert euro(_case(travel_car_km=500), "business_travel_expenses", "a") == D("0")


# -- double household --------------------------------------------------------------------------------------

DHH = {
    "double_household": True,
    "dhh_own_household": True,
    "dhh_months": 6,
    "dhh_rent_monthly": "1200.00",  # capped at 1000: 6000
    "dhh_trip_km": 300,
    "dhh_family_trips": 20,  # 20 * 300 km
    "dhh_first_last_trips": 2,  # 600 km * 0.30 = 180
    "dhh_meal_days_28": 10,  # 280
    "dhh_meal_days_14": 2,  # 28
    "dhh_reimbursement": "500.00",
}


def test_double_household_2026() -> None:
    # 6000 + 6000 km * 0.38 (2280) + 180 + 308 - 500
    assert euro(_case(**DHH), "double_household_expenses", "a") == D("8268.00")


def test_double_household_2025_uses_the_tiered_trip_rate() -> None:
    # § 9 Abs. 1 Satz 3 Nr. 5 Satz 9 EStG (2021 to 2026): 20 trips * (20 km * 0.30 + 280 km * 0.38) = 2248
    # 6000 + 2248 + 180 + 308 - 500
    assert euro(_case(2025, **DHH), "double_household_expenses", "a") == D("8236.00")


def test_double_household_2025_short_trip_stays_in_the_first_tier() -> None:
    # 20 km: only the first tier, 20 trips * 20 km * 0.30 = 120; first/last 2 * 20 * 0.30 = 12
    # 6000 + 120 + 12 + 308 - 500
    facts = {**DHH, "dhh_trip_km": 20}
    assert euro(_case(2025, **facts), "double_household_expenses", "a") == D("5940.00")


def test_double_household_family_trips_have_no_4500_cap() -> None:
    facts = {
        **DHH,
        "dhh_trip_km": 600,
        "dhh_family_trips": 40,
        "dhh_rent_monthly": "0",
        "dhh_reimbursement": "0",
    }
    facts.update(dhh_first_last_trips=0, dhh_meal_days_28=0, dhh_meal_days_14=0)
    assert euro(_case(**facts), "double_household_expenses", "a") == D(
        "9120.00"
    )  # 24000 km * 0.38, above 4500


def test_double_household_rent_under_the_cap_and_twelve_months() -> None:
    facts = {
        "double_household": True,
        "dhh_own_household": True,
        "dhh_months": 12,
        "dhh_rent_monthly": "800.00",
    }
    assert euro(_case(**facts), "double_household_expenses", "a") == D("9600.00")


def test_double_household_company_car_excludes_family_trips() -> None:
    facts = {**DHH, "dhh_company_car": True}
    assert euro(_case(**facts), "double_household_expenses", "a") == D("5988.00")  # 8268 - 2280


def test_double_household_reimbursement_is_floored_at_zero() -> None:
    facts = {**DHH, "dhh_reimbursement": "99999.00"}
    assert euro(_case(**facts), "double_household_expenses", "a") == D("0.00")


def test_double_household_without_own_household_is_zero() -> None:
    assert euro(_case(**{**DHH, "dhh_own_household": False}), "double_household_expenses", "a") == D("0")


def test_double_household_without_the_condition_answer_is_incomplete() -> None:
    facts = {"double_household": True}
    result = value(_case(**facts), "double_household_expenses", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("src.s1.dhh_own_household",)


@pytest.mark.parametrize(
    "extra",
    [
        {"dhh_abroad": True},
        {"dhh_employer_meals": True},
        {"dhh_meal_days_28": 80, "dhh_meal_days_14": 20},  # more than the 92 days of three months
        {"dhh_family_trips": 54},  # more than one trip per week
        {"dhh_first_last_trips": 3},
    ],
)
def test_double_household_unsupported_cases(extra: dict[str, object]) -> None:
    assert status(_case(**{**DHH, **extra}), "double_household_expenses", "a") == "unsupported"


# -- small items -------------------------------------------------------------------------------------------


def test_minor_expenses() -> None:
    facts = {
        "application_costs": "60.00",
        "account_fee_flat": True,  # 16.00
        "work_phone_monthly_costs": "40.00",  # 20 percent = 8.00 per month
        "work_phone_months": 12,  # 96.00
    }
    assert euro(_case(**facts), "minor_work_expenses", "a") == D("172.00")


def test_phone_flat_is_capped_per_month() -> None:
    facts = {"work_phone_monthly_costs": "150.00", "work_phone_months": 12}  # 30.00 -> capped 20.00 * 12
    assert euro(_case(**facts), "minor_work_expenses", "a") == D("240.00")


def test_account_fee_flat_counts_once_per_taxpayer() -> None:
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "src.s1.gross_wage": "30000",
            "src.s2.gross_wage": "30000",
            "src.s1.account_fee_flat": True,
            "src.s2.account_fee_flat": True,
        },
    )
    assert euro(assessment, "minor_work_expenses", "a") == D("16.00")


def test_phone_months_are_needed_with_costs() -> None:
    result = value(_case(work_phone_monthly_costs="10.00"), "minor_work_expenses", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("src.s1.work_phone_months",)


def test_union_fees_sum() -> None:
    assert euro(_case(union_fees="120.00"), "union_fees", "a") == D("120.00")


# -- aggregation with the employee lump sum -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "facts", "expected"),
    [
        (2026, {"training_costs": "700"}, "1230"),  # structured costs below the lump sum: the lump sum stays
        (
            2026,
            {"training_costs": "700", "union_fees": "100"},
            "1330",
        ),  # 2026: union fees on top of the lump sum
        (2025, {"training_costs": "700", "union_fees": "100"}, "1230"),  # 2025: 800 actual < 1230
        (2026, {"training_costs": "2000", "union_fees": "100"}, "2100"),  # actual above: 2000 + 100
        (2025, {"training_costs": "2000", "union_fees": "100"}, "2100"),
        (2026, {"union_fees": "100"}, "1330"),  # only union fees: lump sum plus fees
        (2025, {"union_fees": "100"}, "1230"),
        # A professional association or chamber is no union: it stays under the lump sum (§ 9a Satz 3).
        (2026, {"association_fees": "300", "union_fees": "100"}, "1330"),
        (2026, {"association_fees": "300", "training_costs": "1000", "union_fees": "100"}, "1400"),
        (2026, {"training_costs": "1000", "other_work_expenses": "300"}, "1300"),  # free sum still adds
    ],
)
def test_work_expenses_with_lump_sum(year: int, facts: dict[str, object], expected: str) -> None:
    assert euro(_case(year, **facts), "work_expenses", "a") == D(expected)


def test_work_expenses_adds_all_blocks() -> None:
    facts = {
        "commuting_km": 20,  # 20 * 200 * 0.38 = 1520
        "commuting_days": 200,
        **_item(1, price="1200.00", month=10, life_years=4),  # 75
        "equipment_items": 1,
        "training_costs": "500",
        "business_travel": True,
        "travel_three_month_limit_ok": True,
        "travel_car_km": 100,  # 30
        "application_costs": "25",
        "other_work_expenses": "10",
    }
    assert euro(_case(**facts), "work_expenses", "a") == D("2160")  # 1520 + 75 + 500 + 30 + 25 + 10
