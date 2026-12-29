"""Company car of an employee, calculated by hand (docs/engine/e4e-company-car.md).

Rn. = marginal number of the BMF letter of 03.03.2022, IV C 5 - S 2334/21/10004 :001 (BStBl I 2022 S. 232).
The usual car: list price 40,000, 20 km to work. Private 1 % = 400.00 a month; way to work
0.03 % x 40,000 x 20 = 240.00 a month; one trip 0.002 % x 40,000 x 20 = 16.00.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest
from builders import build, value
from steuerkern.form_lines import form_engine
from steuerkern.geld import Euro

YEARS = (2023, 2024, 2025, 2026)


def days(*months: tuple[int, int], year: int = 2026) -> str:
    """`(month, count)`: the first `count` days of the month."""
    return ",".join(
        (date(year, month, 1) + timedelta(days=n)).isoformat()
        for month, count in months
        for n in range(count)
    )


def car(source: str = "s1", **changes: Any) -> dict[str, Any]:
    facts = {
        "gross_wage": "60000",
        "tax_class": "1",
        "company_car": True,
        "company_car_method": "flat",
        "company_car_payslips": True,
        "company_car_contract": False,
        "company_car_special": "none",
        "company_car_periods": 1,
        "company_car_1_from": 1,
        "company_car_1_to": 12,
        "company_car_1_private": "400",
        "company_car_1_commute": "240",
        **changes,
    }
    return {f"src.{source}.{key}": given for key, given in facts.items() if given is not None}


def reduction(facts: dict[str, Any], *sources: str, year: int = 2026) -> Any:
    case = build(year=year, sources=tuple((s, "a") for s in sources or ("s1",)), facts=facts)
    return value(case, "company_car_reduction", "a")


@pytest.mark.parametrize("year", YEARS)
def test_single_trips_instead_of_the_monthly_rate_rn_13_g(year: int) -> None:
    # Taxed 12 x 240 = 2,880; 80 trips x 16 = 1,280; difference 1,600.
    given = days((1, 20), (2, 20), (3, 20), (4, 20), year=year)
    assert reduction(car(company_car_days=given), year=year).value == Euro("1600")


def test_the_wage_falls_by_the_difference() -> None:
    case = build(sources=(("s1", "a"),), facts=car(company_car_days=days((1, 20), (2, 20), (3, 20), (4, 20))))
    assert value(case, "wages", "a").value == Euro("58400")


def test_no_trip_at_all_leaves_only_the_private_use() -> None:
    assert reduction(car(company_car_days="none")).value == Euro("2880")


def test_example_1_of_rn_13_c_first_180_trips_count() -> None:
    # 6 x 14 + 5 x 19 = 179 trips until November, 4 in December, of which 1 counts: 180 x 16 = 2,880 as taxed.
    given = days(*((m, 14) for m in range(1, 7)), *((m, 19) for m in range(7, 12)), (12, 4))
    assert reduction(car(company_car_days=given)).value == Euro("0")


def test_example_2_of_rn_13_c_another_car_in_december() -> None:
    # 10 km. Until November 30,000: 90.00 a month, 6.00 a trip; December 60,000: 180.00 a month, 12.00 a trip.
    # Taxed 11 x 90 + 180 = 1,170. Trips 179 x 6 + 1 x 12 = 1,086. Difference 84.
    given = days(*((m, 14) for m in range(1, 7)), *((m, 19) for m in range(7, 12)), (12, 4))
    facts = car(
        company_car_days=given,
        company_car_periods=2,
        company_car_1_to=11,
        company_car_1_private="300",
        company_car_1_commute="90",
        company_car_2_from=12,
        company_car_2_to=12,
        company_car_2_private="600",
        company_car_2_commute="180",
    )
    assert reduction(facts).value == Euro("84")


def test_more_than_15_trips_a_month_keep_the_monthly_rate() -> None:
    # One month: 240 taxed, 20 trips x 16 = 320. The employee is not bound to switch (Rn. 13 g).
    facts = car(company_car_1_to=1, company_car_days=days((1, 20)))
    assert reduction(facts).value == Euro("0")


def test_cents_are_rounded_to_the_disadvantage() -> None:
    # 100.01 a month, one trip = 100.01 / 15 = 6.6673.. -> 6.67; 100.01 - 6.67 = 93.34.
    facts = car(company_car_1_to=1, company_car_1_private="0", company_car_1_commute="100.01")
    assert reduction({**facts, "src.s1.company_car_days": days((1, 1))}).value == Euro("93.34")


def test_own_payments_lower_the_benefit_rn_53() -> None:
    # 1,500 of fuel paid under the contract; without days no switch.
    facts = car(company_car_contract=True, company_car_1_paid="1500", company_car_1_deducted="0")
    assert reduction(facts).value == Euro("1500")


def test_own_payments_down_to_zero_rn_56() -> None:
    # Benefit 12 x 640 = 7,680, of which 1,200 are taken off on the payslips: 6,480 are left at most.
    facts = car(company_car_contract=True, company_car_1_paid="9000", company_car_1_deducted="1200")
    assert reduction(facts).value == Euro("6480")


def test_trips_and_payments_together_stop_at_zero() -> None:
    # Taxed 7,680. With no trip 4,800 are left, minus 5,000 paid = 0. The whole 7,680 fall away.
    facts = car(
        company_car_contract=True,
        company_car_1_paid="5000",
        company_car_1_deducted="0",
        company_car_days="none",
    )
    assert reduction(facts).value == Euro("7680")


def test_payments_of_one_car_do_not_lower_another_rn_66() -> None:
    # January to June: benefit 6 x 640 = 3,840, 5,000 paid: 3,840. July to December: nothing paid.
    facts = car(
        company_car_contract=True,
        company_car_periods=2,
        company_car_1_to=6,
        company_car_1_paid="5000",
        company_car_1_deducted="0",
        company_car_2_from=7,
        company_car_2_to=12,
        company_car_2_private="400",
        company_car_2_commute="240",
        company_car_2_paid="0",
        company_car_2_deducted="0",
    )
    assert reduction(facts).value == Euro("3840")


def test_payments_where_the_employer_counts_the_days() -> None:
    # Only the private part is known: 12 x 400 = 4,800 are the limit for 6,000 paid.
    facts = car(
        company_car_method="days",
        company_car_1_commute=None,
        company_car_contract=True,
        company_car_1_paid="6000",
        company_car_1_deducted="0",
    )
    assert reduction(facts).value == Euro("4800")


@pytest.mark.parametrize(
    "changes",
    [
        {"company_car": False},
        {"company_car_payslips": False},
        {"company_car_method": "unknown"},
        {"company_car_method": "logbook"},
        {"company_car_method": "days"},
        {"company_car_special": "shared"},
        {"company_car_special": "several_cars,homes"},
        # § 40 Abs. 2 Satz 2 Nr. 1 EStG: a part was taxed at the flat rate (Nr. 18 of the certificate).
        {"commuting_flat_taxed_reimbursement": "500"},
        {"company_car_days": None},
    ],
)
def test_without_proof_or_rule_nothing_is_corrected(changes: dict[str, Any]) -> None:
    result = reduction(car(**{"company_car_days": "none", **changes}))
    assert (result.status.label, result.value) == ("complete", Euro("0"))


def test_all_employers_switch_or_none_rn_13_g() -> None:
    second = car("s2", company_car_1_from=7, company_car_1_to=12)
    first = car(company_car_1_to=6, company_car_days="none")
    # The second employer taxed the monthly rate as well, but its days are not known.
    assert reduction({**first, **second}, "s1", "s2").value == Euro("0")
    # 6 x 240 + (6 x 240 - 10 x 16) = 2,720.
    known = {**first, **second, "src.s2.company_car_days": days((7, 10))}
    assert reduction(known, "s1", "s2").value == Euro("2720")


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"company_car_1_from": 5, "company_car_1_to": 4}, "company_car_months"),
        ({"company_car_1_from": 0}, "company_car_months"),
        # 640 is the sum of both amounts: 1 % and 20 km give 240.
        ({"company_car_1_commute": "640", "commuting_km": 20}, "company_car_amounts"),
        ({"company_car_1_to": 3, "company_car_days": days((4, 1))}, "company_car_days_outside"),
        ({"company_car_days": "2025-12-31"}, "company_car_days_outside"),
        ({"company_car_days": "2026-02-30"}, "company_car_days_unreadable"),
        ({"company_car_days": "none", "gross_wage": "2000"}, "company_car_exceeds_wage"),
        ({"company_car_method": "guess"}, "unknown_choice"),
    ],
)
def test_contradictions_are_refused(changes: dict[str, Any], code: str) -> None:
    result = reduction(car(**{"company_car_days": days((1, 5)), **changes}))
    assert result.refusal is not None and result.refusal.code == code


def test_more_than_180_trips_over_two_employers() -> None:
    half = days(*((m, 20) for m in range(1, 7)))
    late = days(*((m, 20) for m in range(7, 13)))
    facts = {
        **car(company_car_1_to=6, company_car_days=half),
        **car("s2", company_car_1_from=7, company_car_days=late),
    }
    result = reduction(facts, "s1", "s2")
    assert result.refusal is not None and result.refusal.code == "company_car_trips_two_jobs"


@pytest.mark.parametrize("km", [19, 20, 21])
def test_a_distance_of_one_kilometre_more_or_less_fits(km: int) -> None:
    facts = car(company_car_days="none", commuting_km=km)
    assert reduction(facts).value == Euro("2880")


def test_missing_amounts_are_named() -> None:
    result = reduction(car(company_car_1_commute=None, company_car_days="none"))
    assert result.missing == ("src.s1.company_car_1_commute",)


@pytest.mark.parametrize("year", (2023, 2024, 2025))
def test_form_lines_5_and_10_of_anlage_n(year: int) -> None:
    # Guide to Anlage N, lines 4 to 20: the lower wage in line 5 and a 1 in line 10.
    case = build(year=year, sources=(("s1", "a"),), facts=car(company_car_days="none"))
    lines = form_engine(case).value("form_wage_certificate", "a").value
    assert (lines["gross"], lines["company_car"]) == (Euro("57120"), True)
    without = build(year=year, sources=(("s1", "a"),), facts=car(company_car=False))
    lines = form_engine(without).value("form_wage_certificate", "a").value
    assert (lines["gross"], lines["company_car"]) == (Euro("60000"), False)


def test_the_statement_shows_the_method_that_is_used() -> None:
    def lines(given: str) -> Any:
        case = build(sources=(("s1", "a"),), facts=car(company_car_1_to=1, company_car_days=given))
        return form_engine(case).value("form_company_car", "a").value.lines

    # 5 trips x 16 = 80 instead of 240; 20 trips would cost more, so the monthly rate stays.
    assert [(line.trips, line.by_trips) for line in lines(days((1, 5)))] == [(5, Euro("80"))]
    assert [(line.trips, line.by_trips) for line in lines(days((1, 20)))] == [(None, None)]
