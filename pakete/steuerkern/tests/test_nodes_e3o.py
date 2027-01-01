"""E3o: employment lines of the official forms (§ 3 Nr. 26, § 9 Abs. 1 and 2, § 19 Abs. 2, § 32b EStG).

Expected values are computed by hand in the comments. Commuting per kilometre: 2025 0.30 EUR and from
km 21 0.38 EUR, 2026 0.38 EUR.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, euro, salaried, single, status, value, with_facts
from steuerkern.form_lines import form_engine

D = Decimal


def _job(wages: int = 50000, year: int = 2026, person: dict[str, Any] | None = None, **facts: Any) -> Any:
    own = {f"src.s1.{key}": val for key, val in facts.items()}
    own |= {f"tp.a.{key}": val for key, val in (person or {}).items()}
    return salaried(wages, facts=own, year=year)


def _form(assessment: Any, name: str, entity: str) -> dict[str, Any]:
    return form_engine(assessment).value(name, entity).value


# -- benefits paid by the employer and from abroad (§ 32b) ---------------------------------------------------


def _benefit(amount: str, year: int = 2026) -> Any:
    """Wages of 30,000, so a taxable income of 28,734, and a benefit paid by the employer."""
    return single(28734, facts={"src.s1.benefit_employer": amount}, year=year)


@pytest.mark.parametrize(("year", "tax"), [(2026, 4389), (2025, 4470)])
def test_short_time_work_benefit_raises_the_rate(year: int, tax: int) -> None:
    # Taxable income 30,000 - 1,230 - 36 = 28,734; with the benefit of 4,000: 32,734.
    # 2026: z = 1.4935: (173.10 z + 2,397) z + 1,034.87 = 5,000.90 -> 5,000; 15.2746 % x 28,734 = 4,389.00.
    # 2025: z = (32,734 - 17,443) / 10,000 = 1.5291: (176.64 z + 2,397) z + 1,015.13 = 5,093.39 -> 5,093;
    # 15.5587 % x 28,734 = 4,470.64.
    case = _benefit("4000", year)
    assert euro(case, "taxable_income") == 28734
    assert euro(case, "tariff_tax") == tax
    reason = value(case, "assessment_reason").value
    assert reason.kind == "mandatory" and "1" in reason.numbers


def test_short_time_work_benefit_up_to_410_does_not_oblige() -> None:
    assert value(_benefit("410"), "assessment_reason").value.kind == "application"
    assert value(_benefit("411"), "assessment_reason").value.kind == "mandatory"


def test_benefits_of_all_kinds_are_added() -> None:
    case = _job(30000, person={"benefit_foreign": "700", "benefit_other": "50"}, benefit_employer="1000")
    assert euro(case, "benefits_gross", "a") == 1750


def test_negative_benefit_is_refused() -> None:
    assert status(_job(30000, benefit_employer="-1"), "benefits_gross", "a") == "unsupported"


# -- side job as an employee (§ 3 Nr. 26, 26a) ---------------------------------------------------------------


def _trainer(year: int = 2026, **facts: Any) -> Any:
    """Main job 50,000 and a club that paid 1,200 tax-free and 4,000 as wages."""
    person = {
        "birth_date": "1990-01-01",
        "volunteer_as_employee": True,
        "volunteer_conditions_met": True,
        "volunteer_instructor_paid_tax_free": "1200",
        "volunteer_honorary_paid_tax_free": "0",
        "side_job_instructor_pay": "4000",
        "side_job_on_certificate": True,
        **facts,
    }
    values = {f"tp.a.{key}": val for key, val in person.items()}
    values |= {"src.s1.gross_wage": "50000", "src.s2.gross_wage": "4000"}
    if not person["side_job_on_certificate"]:
        values["src.s2.gross_wage"] = "0"
    return build(sources=(("s1", "a"), ("s2", "a")), facts=values, year=year)


@pytest.mark.parametrize(("year", "wages", "income"), [(2026, 51900, 50670), (2025, 52200, 50970)])
def test_trainer_of_a_club_with_a_partly_used_allowance(year: int, wages: int, income: int) -> None:
    # 2026: 3,300 - 1,200 = 2,100 are left: 54,000 - 2,100 = 51,900 - 1,230 = 50,670.
    # 2025: 3,000 - 1,200 = 1,800: 54,000 - 1,800 = 52,200 - 1,230 = 50,970.
    for on_certificate in (True, False):
        case = _trainer(year, side_job_on_certificate=on_certificate)
        assert euro(case, "wages", "a") == wages
        assert euro(case, "employment_income", "a") == income
        assert euro(case, "volunteer_income", "a") == 0


def test_costs_of_the_side_job_count_above_the_tax_free_pay() -> None:
    # 5,000 - 2,100 = 2,900 of the costs count, more than the lump sum of 1,230.
    case = _trainer(side_job_instructor_costs="5000")
    assert euro(case, "side_job_costs", "a") == 2900
    assert euro(case, "work_expenses", "a") == 2900


def test_honorary_allowance_exists_beside_the_one_for_trainers() -> None:
    # 2,100 as trainer and 960 for other honorary work, of pay of 4,000 and 1,000.
    case = _trainer(side_job_honorary_pay="1000", side_job_on_certificate=False)
    assert euro(case, "side_job_exempt", "a") == 3060
    assert euro(case, "wages", "a") == 51940


def test_allowance_is_shared_with_the_work_without_an_employment() -> None:
    # 2,100 are left for 1,000 + 900 together; with 1,000 + 1,200 the split is not stated.
    fits = _trainer(side_job_instructor_pay="1000", volunteer_instructor_income="900")
    assert euro(fits, "side_job_exempt", "a") == 1000
    assert euro(fits, "volunteer_income", "a") == 0
    split = _trainer(side_job_instructor_pay="1000", volunteer_instructor_income="1200")
    assert status(split, "side_job_exempt", "a") == "unsupported"


def test_side_job_pay_above_the_wages_and_unmet_conditions() -> None:
    assert status(_trainer(side_job_instructor_pay="60000"), "wages", "a") == "unsupported"
    assert euro(_trainer(volunteer_conditions_met=False), "wages", "a") == 54000


def test_form_lines_of_the_side_job() -> None:
    classes = {"src.s1.tax_class": "1", "src.s2.tax_class": "1"}
    apart = _form(with_facts(_trainer(side_job_on_certificate=False), classes), "form_wage_certificate", "a")
    assert apart["gross"].betrag == 50000
    assert apart["without_wage_tax"].betrag == 1900
    assert apart["side_job_exempt"].betrag == 2100
    inside = _form(with_facts(_trainer(), classes), "form_wage_certificate", "a")
    assert inside["gross"].betrag == 51900
    assert inside["side_job_exempt"].betrag == 0


# -- way to work (§ 9 Abs. 1 Satz 3 Nr. 4, Abs. 2) -----------------------------------------------------------

DISABLED = {"disability_degree": 60, "disability_mark_g": True}
ACTUAL = {
    "commuting_km": 45,
    "commuting_days": 220,
    "commuting_own_car": True,
    "commuting_special": True,
    "commuting_disability_costs": True,
    "commuting_disability_all_year": True,
}


@pytest.mark.parametrize("year", [2025, 2026])
def test_actual_car_costs_with_a_severe_disability(year: int) -> None:
    # 45 km x 220 days x 2 ways x 0.30 = 5,940, plus parking 600, minus the flat-taxed subsidy of 500 = 6,040.
    # The allowance would be 45 x 220 x 0.38 = 3,762 (2026) or (20 x 0.30 + 25 x 0.38) x 220 = 3,410 (2025).
    extra = {"commuting_other_costs": "600", "commuting_flat_taxed_reimbursement": "500"}
    case = _job(50000, year, DISABLED, **ACTUAL, **extra)
    assert euro(case, "commuting_allowance", "a") == 6040
    assert euro(case, "employment_income", "a") == 43960
    form = _form(case, "form_commuting", "a")
    assert form["disability_1"] and form["days_1"] == 220 and form["km_car_1"] == 45
    assert _form(case, "form_work_expenses", "a")["other"].betrag == 600


def test_proven_rate_and_trips_of_a_driver_who_returns() -> None:
    # Proven 0.45: 9,900 x 2 x 0.45 = 8,910. Brought and fetched: 9,900 x 4 x 0.30 = 11,880.
    proven = _job(50000, person=DISABLED, **ACTUAL, commuting_car_rate="0.45")
    assert euro(proven, "commuting_allowance", "a") == 8910
    assert "days_1" not in _form(proven, "form_commuting", "a")  # all of it stands in line 64
    assert _form(proven, "form_work_expenses", "a")["other"].betrag == 8910
    brought = _job(50000, person=DISABLED, **ACTUAL, commuting_empty_trips=True)
    assert euro(brought, "commuting_allowance", "a") == 11880
    assert _form(brought, "form_work_expenses", "a")["other"].betrag == 5940


def test_allowance_stays_if_it_is_higher_than_the_actual_costs() -> None:
    # By bus, tickets 300: the allowance 30 x 220 x 0.38 = 2,508 is higher.
    facts = ACTUAL | {"commuting_km": 30, "commuting_own_car": False, "public_transport_costs": "300"}
    case = _job(50000, person=DISABLED, **facts)
    assert euro(case, "commuting_allowance", "a") == 2508
    assert not _form(case, "form_commuting", "a")["disability_1"]


@pytest.mark.parametrize(
    ("person", "facts", "code"),
    [
        ({"disability_degree": 60}, {}, "disability_costs_not_met"),
        ({"disability_degree": 40, "disability_mark_g": True}, {}, "disability_costs_not_met"),
        (DISABLED, {"commuting_disability_all_year": False}, "disability_costs_part_of_year"),
    ],
)
def test_actual_costs_are_refused(person: dict[str, Any], facts: dict[str, Any], code: str) -> None:
    result = value(_job(50000, person=person, **(ACTUAL | facts)), "commuting_allowance", "a")
    assert result.status.label == "unsupported" and code in str(result)


def test_ferry_comes_on_top_and_subsidies_reduce() -> None:
    # BMF 18.11.2021, Rz. 22 example 9: 220 x 10 x 0.30 = 660, plus the ferry 1,470 = 2,130 (2025).
    way = {"commuting_km": 10, "commuting_days": 220, "commuting_own_car": True, "commuting_special": True}
    ferry = {"commuting_ferry_costs": "1470"}
    assert euro(_job(50000, 2025, **way, **ferry), "commuting_allowance", "a") == 2130
    # Minus 100 from the employment agency, 200 flat-taxed and 300 tax-free = 1,530.
    subsidies = {
        "commuting_agency_subsidy": "100",
        "commuting_flat_taxed_reimbursement": "200",
        "commuting_tax_free_reimbursement": "300",
    }
    assert euro(_job(50000, 2025, **way, **ferry, **subsidies), "commuting_allowance", "a") == 1530
    assert euro(_job(50000, 2025, **way, commuting_agency_subsidy="9000"), "commuting_allowance", "a") == 0


def test_subsidies_also_reduce_ticket_costs() -> None:
    # Allowance 20 x 200 x 0.38 = 1,520, tickets 1,800, paid back 600: 1,200.
    way = {"commuting_km": 20, "commuting_days": 200, "public_transport_costs": "1800"}
    case = _job(50000, **way, commuting_tax_free_reimbursement="600")
    assert euro(case, "commuting_allowance", "a") == 1200


# -- drivers who sleep in the vehicle (§ 9 Abs. 1 Satz 3 Nr. 5b) ---------------------------------------------

DRIVER = {
    "business_travel": True,
    "travel_three_month_limit_ok": True,
    "travel_days_full": 100,
    "travel_days_partial": 90,
    "travel_driver": True,
    "travel_driver_days": 190,
}


@pytest.mark.parametrize("year", [2025, 2026])
def test_truck_driver_with_lump_sum_and_meal_allowances(year: int) -> None:
    # Meals 100 x 28 + 90 x 14 = 4,060, nights 190 x 9 = 1,710, paid back tax-free 3,000: 2,770.
    case = _job(38000, year, **DRIVER, travel_reimbursement="3000")
    assert euro(case, "business_travel_expenses", "a") == 2770
    assert euro(case, "employment_income", "a") == 35230


def test_driver_days_need_a_meal_allowance() -> None:
    assert status(_job(38000, **DRIVER | {"travel_driver_days": 191}), "business_travel_expenses", "a") == (
        "unsupported"
    )
    # A trip to Austria of 10 full days and 2 travel days adds 12 possible nights.
    abroad = {
        "travel_abroad": True,
        "trip_abroad_items": 1,
        "trip_abroad_1_place": "Österreich",
        "trip_abroad_1_days_full": 10,
        "trip_abroad_1_days_partial": 2,
        "travel_driver_days": 202,
    }
    plain = euro(_job(38000, **DRIVER | abroad | {"travel_driver": False}), "business_travel_expenses", "a")
    case = _job(38000, **DRIVER | abroad)
    assert euro(case, "business_travel_expenses", "a") - plain == 1818  # 202 x 9
    # The line of the meals abroad does not contain the lump sum: Austria 50 and 33 EUR: 500 + 66.
    assert _form(case, "form_travel_meals", "s1")["abroad"].betrag == 566


# -- double household (§ 9 Abs. 1 Satz 3 Nr. 5, Abs. 2 Satz 3, Abs. 4a) --------------------------------------

HOME = {
    "double_household": True,
    "dhh_own_household": True,
    "dhh_months": 12,
    "dhh_trip_km": 300,
    "dhh_family_trips": 40,
}


@pytest.mark.parametrize(
    ("facts", "person", "costs"),
    [
        ({}, {}, 4560),  # 300 x 40 x 0.38
        ({"second_home_trip_details": True, "second_home_tickets": "5000"}, {}, 5000),
        # Tickets below the allowance do not count, the flights of 800 come on top.
        (
            {
                "second_home_trip_details": True,
                "second_home_tickets": "900",
                "second_home_flight_costs": "800",
            },
            {},
            5360,
        ),
        # First and last trip: 600 km by motorcycle x 0.20 = 120 and a ticket of 90.
        (
            {
                "second_home_trip_details": True,
                "second_home_motorcycle_km": 600,
                "second_home_first_last_tickets": "90",
            },
            {},
            4770,
        ),
        # Proven 0.42 per km by car: 300 x 2 x 0.42 = 252.
        (
            {"second_home_trip_details": True, "second_home_car_rate": "0.42", "dhh_first_last_trips": 2},
            {},
            4812,
        ),
        # Severe disability: 280 of 300 km by car: 280 x 2 x 40 x 0.30 = 6,720, tickets 100.
        (
            {
                "second_home_trip_details": True,
                "second_home_disability_costs": True,
                "second_home_disability_all_year": True,
                "second_home_car_km": 280,
                "second_home_tickets": "100",
            },
            {"disability_degree": 70},
            6820,
        ),
        # 10 of the 40 trips without the company car: 300 x 10 x 0.38.
        ({"dhh_company_car": True, "second_home_own_trips": 10}, {}, 1140),
        # Several trips home per week claimed as commuting: nothing here.
        ({"second_home_commute_instead": True, "dhh_rent_monthly": "500"}, {}, 0),
        # 40 days of a work trip before, 50 days with 28 EUR: 90 of 92 days.
        (
            {"second_home_prior_trip": True, "second_home_prior_trip_days": 40, "dhh_meal_days_28": 50},
            {},
            5960,
        ),
    ],
)
def test_double_household_trips(facts: dict[str, Any], person: dict[str, Any], costs: int) -> None:
    assert euro(_job(50000, person=person, **HOME, **facts), "double_household_expenses", "a") == costs


def test_work_trip_before_uses_up_the_three_months() -> None:
    facts = {"second_home_prior_trip": True, "second_home_prior_trip_days": 100}
    assert euro(_job(50000, **HOME, **facts), "double_household_expenses", "a") == 4560
    case = _job(50000, **HOME, **facts, dhh_meal_days_28=1)
    assert status(case, "double_household_expenses", "a") == "unsupported"


def test_more_own_trips_than_trips_is_refused() -> None:
    case = _job(50000, **HOME, dhh_company_car=True, second_home_own_trips=41)
    assert status(case, "double_household_expenses", "a") == "unsupported"


def test_form_lines_of_the_trips_home() -> None:
    partly = _form(
        _job(50000, **HOME, dhh_company_car=True, second_home_own_trips=10), "form_double_household", "s1"
    )
    assert (partly["company_car"], partly["trip_km"], partly["trips"]) == (3, 300, 10)
    disabled = {
        "second_home_trip_details": True,
        "second_home_disability_costs": True,
        "second_home_disability_all_year": True,
        "second_home_car_km": 280,
    }
    form = _form(
        _job(50000, person={"disability_degree": 70}, **HOME, **disabled), "form_double_household", "s1"
    )
    assert (form["trips"], form["disability_trips"], form["disability_car_km"]) == (0, 40, 280)


# -- service pensions: one-off payments and costs (§ 19 Abs. 2, § 34) ----------------------------------------


def _pension(wages: str, year: int = 2026, **facts: Any) -> Any:
    own = {f"src.s1.service_pension_{key}": val for key, val in facts.items()}
    return salaried(wages, facts=own, year=year)


def test_death_grant_beside_a_widows_pension() -> None:
    # BMF 19.08.2013, Rz. 183: start 2007 (36.8 %, 2,760, 828), 1,200 per month from May, death grant 3,000.
    # Monthly: 8/12 of 2,760 = 1,840 and of 828 = 552. Grant: 1,104 and 828. Together 2,760 and 828 = 3,588.
    case = _pension(
        "12600",
        gross="12600",
        start_year=2007,
        base="14400",
        gap_months=4,
        one_off=True,
        special="3000",
    )
    assert euro(case, "service_pension_relief", "a") == 3588
    assert euro(case, "service_pension_income", "a") == 8910  # 12,600 - 3,588 - 102


def test_death_grant_alone_has_the_full_relief() -> None:
    # LStH 2025, H 19.9: start 2025: 13.2 % of 4,000 = 528 plus 297 = 825.
    case = _pension("4000", 2025, gross="4000", start_year=2025, one_off=True, special="4000")
    assert euro(case, "service_pension_relief", "a") == 825


def test_months_without_payment_also_reduce_a_relief_below_the_maximum() -> None:
    # Start 2020: 16 % of 3,000 = 480, Zuschlag 360; 9/12: 360 + 270 = 630.
    case = _pension("2250", gross="2250", start_year=2020, base="3000", gap_months=3)
    assert euro(case, "service_pension_relief", "a") == 630


ARREARS = {
    "gross": "24000",
    "start_year": 2020,
    "base": "24000",
    "one_off": True,
    "multi_year": "6000",
    "concentrated": True,
}


def test_arrears_for_several_years_get_the_five_year_rule() -> None:
    # Relief 1,200 + 360 = 1,560 and the lump sum 102 are covered by the 24,000 of the year.
    case = _pension("30000", **ARREARS)
    assert euro(case, "service_pension_income", "a") == 28338  # 30,000 - 1,560 - 102
    assert euro(case, "service_pension_extraordinary", "a") == 6000
    assert euro(case, "extraordinary_income_own", "a") == 6000
    apart = _pension("30000", **ARREARS | {"concentrated": False})
    assert euro(apart, "service_pension_extraordinary", "a") == 0


def test_costs_of_service_pensions_replace_the_lump_sum() -> None:
    # 500 for the arrears and 40 for the pension: 30,000 - 1,560 - 540 = 27,900; arrears 6,000 - 500.
    case = _pension("30000", **ARREARS, costs="40", multi_year_costs="500")
    assert euro(case, "service_pension_income", "a") == 27900
    assert euro(case, "service_pension_extraordinary", "a") == 5500


def test_union_fees_beside_the_lump_sum_of_service_pensions() -> None:
    # § 9a Satz 3 from 2026: 30,000 - 1,560 - 102 - 200; in 2025 they only replace the lump sum (200 > 102).
    case = _pension("30000", **ARREARS, union_fees="200")
    assert euro(case, "service_pension_income", "a") == 28138
    assert euro(case, "service_pension_extraordinary", "a") == 6000
    # With own costs of the arrears (500) the union fees are covered by the pension of the year.
    both = _pension("30000", **ARREARS, union_fees="200", multi_year_costs="500")
    assert euro(both, "service_pension_income", "a") == 27740
    assert euro(both, "service_pension_extraordinary", "a") == 5500
    earlier = {"gross": "24000", "start_year": 2020, "base": "24000", "union_fees": "200"}
    assert euro(_pension("24000", 2025, **earlier), "service_pension_income", "a") == 22240


@pytest.mark.parametrize(
    "facts",
    [
        {"gross": "1000", "one_off": True, "special": "2000"},
        {"gross": "25000", "one_off": True, "multi_year": "6000"},
    ],
)
def test_one_off_payments_have_to_be_part_of_the_wages(facts: dict[str, Any]) -> None:
    case = _pension("30000", start_year=2020, base="24000", **facts)
    assert status(case, "service_pension_gross", "a") == "unsupported"
