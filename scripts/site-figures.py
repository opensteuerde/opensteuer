"""Every figure on the public site, from the rule files and the engine (docs/product/public-site.md).

`site-figures.py` writes web/src/site/figures.json and web/src/landing/worth.json, `site-figures.py --check`
fails if one of them is not current. The build of the site checks first, so a page can never show an amount
the rules no longer have.
All people are invented.
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
from collections.abc import Callable
from datetime import date
from decimal import ROUND_FLOOR, Decimal
from itertools import product
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opensteuer_app import laundry
from opensteuer_app.catalogue import load_catalogue
from opensteuer_app.forms import _full_key, load_forms
from opensteuer_app.overview import filing_deadline, next_working_day
from opensteuer_app.rule_data import current
from steuerkern.calculation import calculate
from steuerkern.engine import Engine
from steuerkern.geld import Euro
from steuerkern.model import Assessment, Child, ChildLink, Fact, IncomeSource, Taxpayer
from steuerkern.parameters import Parameter, load_parameters
from steuerkern.regeln import lade_regeljahr
from steuerkern.yaml_loader import load_file

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "web" / "src" / "site" / "figures.json"
# The start page runs in the browser and is to stay small: it gets only the figures of its own charts.
START = ROOT / "web" / "src" / "landing" / "worth.json"
YEARS = (2025, 2026)
DEADLINE_YEARS = (2023, 2024, 2025, 2026)

# What the texts may name. A table is flattened: `employment.commuting_allowance_tiers.1`.
PARAMETERS = (
    "burdens.reasonable_burden_income_thresholds",
    "burdens.reasonable_burden_rates",
    "business.flat_side_job_cap",
    "business.volunteer_honorary_allowance",
    "business.volunteer_instructor_allowance",
    "capital.saver_allowance",
    "children.child_age_limit_education",
    "children.child_benefit_per_month",
    "children.single_parent_relief",
    "children.single_parent_relief_per_additional_child",
    "crypto.private_sale_period",
    "employment.account_fee_flat",
    "employment.business_travel_car_rate",
    "employment.commuting_allowance_cap",
    "employment.commuting_allowance_tiers",
    "employment.double_household_accommodation_cap",
    "employment.driver_night_lump_sum",
    "employment.employee_lump_sum",
    "employment.home_office_daily_rate",
    "employment.home_office_max_days",
    "employment.home_office_room_lump_sum",
    "employment.low_value_asset_limit_net",
    "employment.mandatory_assessment_side_income_threshold",
    "employment.meal_allowance_full_day",
    "employment.meal_allowance_partial_day",
    "employment.meal_reduction_breakfast",
    "employment.meal_reduction_main_meal",
    "employment.mobility_premium_first_km",
    "employment.mobility_premium_rate",
    "employment.motorcycle_travel_rate",
    "employment.moving_amounts",
    "employment.vat_rates",
    "employment.work_phone_monthly_cap",
    "employment.work_phone_share",
    "filing.adviser_months",
    "filing.mandatory_months",
    "filing.voluntary_years",
    "guide.donation_simple_proof_limit",
    "guide.late_filing_minimum",
    "guide.late_filing_months",
    "guide.late_filing_rate",
    "guide.meal_absence_hours",
    "guide.meal_restart_weeks",
    "guide.meal_same_place_months",
    "laundry.boil_wash",
    "laundry.colour_wash",
    "laundry.condenser_dryer",
    "laundry.easy_care_wash",
    "laundry.ironing",
    "laundry.load_few",
    "laundry.load_full",
    "laundry.load_half",
    "laundry.vented_dryer",
    "other-income.other_services_limit",
    "other-income.private_sales_limit",
    "pensions.pension_lump_sum",
    "pensions.statutory_taxable_share",
    "reductions.craftsmen_cap",
    "reductions.household_minijob_cap",
    "reductions.household_reduction_rate",
    "reductions.household_services_cap",
    "reductions.party_donation_reduction_cap",
    "reductions.party_donation_reduction_rate",
    "rental.completion_old_before_year",
    "rental.near_acquisition_percent",
    "rental.private_sale_years",
    "rental.rate_new",
    "rental.rate_old",
    "rental.rate_standard",
    "rental.reduced_rent_full_from",
    "special-expenses.childcare_age_limit",
    "special-expenses.childcare_cap_per_child",
    "special-expenses.childcare_share",
    "special-expenses.donations_cap_rate",
    "special-expenses.school_fee_cap_per_child",
    "special-expenses.school_fee_rate",
    "special-expenses.special_expenses_lump_sum",
    "special-expenses.vocational_training_cap",
)

# The invented employee of the start page: single, no church, wages with the contributions for them.
EMPLOYEE: dict[str, Any] = {
    "tp.a.birth_date": "1990-04-12",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    "src.s1.gross_wage": "51266",
    "src.s1.wage_tax": "7321",
    "src.s1.solidarity_withheld": "0",
    "src.s1.tax_class": "1",
    "src.s1.employer_subsidy": False,
    "src.s1.pension_employee": "4767.74",
    "src.s1.pension_employer": "4767.74",
    "src.s1.health_employee": "4485.78",
    "src.s1.care_employee": "922.79",
    "src.s1.unemployment_employee": "666.46",
    "src.s1.health_sick_pay": True,
}
COMMUTE: dict[str, Any] = {
    "src.s1.commuting_km": "28",
    "src.s1.commuting_days": "200",
    "src.s1.commuting_own_car": True,
}
PENSIONER: dict[str, Any] = {
    "tp.a.birth_date": "1959-03-02",
    "tp.a.church_member": False,
    "src.r1.pension_kind": "statutory",
    "src.r1.pension_annual": "21600",
    "src.r1.pension_start_year": "2025",
    "src.r1.pension_reference_annual": "21600",
    "tp.a.statutory_health_paid": "1900",
    "tp.a.statutory_sick_pay": "none",
    "tp.a.statutory_care_paid": "780",
    "tp.a.statutory_subsidy": "0",
}


def employee(year: int, facts: dict[str, Any]) -> Assessment:
    return Assessment(
        year=year,
        filing="single",
        taxpayers=(Taxpayer(id="a"),),
        sources=(IncomeSource(id="s1", taxpayer_id="a", kind="employment"),),
        facts=_facts(EMPLOYEE | facts),
    )


def parents(year: int, facts: dict[str, Any]) -> Assessment:
    """Both parents file together; one of them has the wages of the employee."""
    child = {
        "tp.b.birth_date": "1991-08-30",
        "tp.b.church_member": False,
        "tp.b.health_cost_support": True,
        "child.k1.birth_date": f"{year - 4}-05-10",
        "child.k1.child_benefit_months": "12",
    }
    return Assessment(
        year=year,
        filing="joint",
        taxpayers=(Taxpayer(id="a"), Taxpayer(id="b")),
        children=(Child(id="k1"),),
        child_links=tuple(ChildLink(child_id="k1", taxpayer_id=t, relation="own") for t in ("a", "b")),
        sources=(IncomeSource(id="s1", taxpayer_id="a", kind="employment"),),
        facts=_facts(EMPLOYEE | {"src.s1.tax_class": "3"} | child | facts),
    )


def pensioner(year: int, facts: dict[str, Any]) -> Assessment:
    return Assessment(
        year=year,
        filing="single",
        taxpayers=(Taxpayer(id="a"),),
        sources=(IncomeSource(id="r1", taxpayer_id="a", kind="pension"),),
        facts=_facts(PENSIONER | facts),
    )


def _facts(values: dict[str, Any]) -> tuple[Fact, ...]:
    return tuple(Fact(key=key, value=value, origin="user") for key, value in values.items())


def balance(case: Assessment) -> Decimal:
    result = calculate(case, trace=False)
    if str(result.status.name) != "COMPLETE":
        raise SystemExit(f"{case.year}: {result.status} {result.missing} {result.refusals}")
    total: Decimal = result.values["balance"].total.betrag
    return total


def value(case: Assessment, node: str, entity: str | None = None) -> Any:
    found = Engine(case, trace=False).value(node, entity)
    if found.value is None:
        raise SystemExit(f"{case.year}: {node} has no value {found.missing} {found.refusal}")
    return found.value


def text(number: Decimal) -> str:
    return f"{number.normalize():f}"


def amount(number: Any) -> str:
    exact = number.betrag if isinstance(number, Euro) else number
    return f"{exact:.2f}"


# -- rules ---------------------------------------------------------------------------------------------------


def flat(name: str, found: Any) -> dict[str, str]:
    if isinstance(found, Decimal):
        return {name: text(found)}
    pairs = found.items() if isinstance(found, dict) else enumerate(found)
    return {key: one for part, inner in pairs for key, one in flat(f"{name}.{part}", inner).items()}


def entry(parameter: Parameter) -> dict[str, Any]:
    # Estimates and practice of the tax offices without a law of their own; the pages say so.
    estimated = ("laundry.", "employment.account_fee_flat", "employment.vat_rates")
    if not parameter.checked and not parameter.key.startswith(estimated):
        raise SystemExit(f"{parameter.key} is not checked against its source")
    return {
        "unit": parameter.unit,
        "citation": parameter.citation,
        "source": parameter.source,
        "values": flat(parameter.key, parameter.value),
    }


def rules(year: int) -> dict[str, Any]:
    parameters = load_parameters(year)
    found = {key: entry(parameters.get(key)) for key in PARAMETERS}
    basic = lade_regeljahr(year).einkommensteuer.zonen[0].bis
    found["tariff.basic_allowance"] = {
        "unit": "EUR",
        "citation": "§ 32a Abs. 1 EStG",
        "source": "https://www.gesetze-im-internet.de/estg/__32a.html",
        "values": {"tariff.basic_allowance": str(basic)},
    }
    return found


def derived(year: int) -> dict[str, str]:
    """Amounts that follow from the rules by one step and are easier to use in a sentence."""
    get = load_parameters(year).get

    def number(key: str) -> Decimal:
        found = get(key).value
        assert isinstance(found, Decimal)
        return found

    share = get("special-expenses.childcare_share").value
    vat = get("employment.vat_rates").value
    assert isinstance(share, dict) and isinstance(vat, dict)
    rate = number("reductions.household_reduction_rate") / 100
    full = number("employment.meal_allowance_full_day")
    percent = share["numerator"] / share["denominator"] * 100  # type: ignore[operator]
    tiers = get("employment.commuting_allowance_tiers").value
    assert isinstance(tiers, dict)
    lump_sum, days = number("employment.employee_lump_sum"), COMMUTE["src.s1.commuting_days"]

    def commuting(km: int) -> Decimal:
        return Decimal(
            amount(
                value(employee(year, COMMUTE | {"src.s1.commuting_km": str(km)}), "commuting_allowance", "a")
            )
        )

    last = max(int(first) for first in tiers)
    return {
        # Kilometre up to which the first rate counts, and the distance from which the way to work alone
        # beats the lump sum.
        "commute_first_until": str(last - 1),
        "commute_second_from": str(last),
        "commute_worth_km": str(next(km for km in range(1, 200) if commuting(km) > lump_sum)),
        "commute_worth_days": str(days),
        "home_office_max": amount(
            number("employment.home_office_daily_rate") * number("employment.home_office_max_days")
        ),
        "craftsmen_labour_max": amount(number("reductions.craftsmen_cap") / rate),
        "household_services_max": amount(number("reductions.household_services_cap") / rate),
        "asset_limit_gross": amount(
            number("employment.low_value_asset_limit_net") * (1 + vat["standard"] / 100)
        ),  # type: ignore[operator]
        "breakfast_cut": amount(full * number("employment.meal_reduction_breakfast") / 100),
        "main_meal_cut": amount(full * number("employment.meal_reduction_main_meal") / 100),
        "childcare_percent": text(percent),
        "childcare_costs_max": amount(number("special-expenses.childcare_cap_per_child") / percent * 100),
        "party_donation_max": amount(
            number("reductions.party_donation_reduction_cap")
            / number("reductions.party_donation_reduction_rate")
            * 100
        ),
    }


def deadlines(year: int) -> dict[str, str]:
    found = filing_deadline(year)
    assert found is not None
    months = load_parameters(year).get("filing.adviser_months").value
    assert isinstance(months, Decimal)
    end_year, month = year + 1 + (int(months) - 1) // 12, (int(months) - 1) % 12 + 1
    adviser = next_working_day(date(end_year, month, calendar.monthrange(end_year, month)[1]))
    return {"mandatory": found["mandatory"], "voluntary": found["voluntary"], "adviser": adviser.isoformat()}


# -- examples ------------------------------------------------------------------------------------------------

Case = Callable[[int, dict[str, Any]], Assessment]


def laundry_cost(year: int, **body: Any) -> dict[str, str]:
    app = FastAPI()
    app.include_router(laundry.create_router())
    response = TestClient(app).post("/laundry", json={"year": year, **body})
    response.raise_for_status()
    found: dict[str, str] = response.json()
    return found


WASH = {"loads_per_week": 1, "fill": "half", "wash": "colour", "weeks": 46, "household": 2}


def examples(year: int) -> dict[str, dict[str, str]]:
    """For each page: what goes in, what the engine deducts, and how much less tax that is for this person."""
    found: dict[str, dict[str, str]] = {}

    def add(
        name: str,
        case: Case,
        base: dict[str, Any],
        more: dict[str, Any],
        node: str,
        entity: str | None,
        **inputs: str,
    ) -> Assessment:
        before, after = case(year, base), case(year, base | more)
        found[name] = {
            **inputs,
            "amount": amount(value(after, node, entity)),
            "saving": amount(balance(before) - balance(after)),
        }
        return after

    fewer_days = COMMUTE | {"src.s1.commuting_days": "150"}
    add("commute", employee, {}, COMMUTE, "commuting_allowance", "a", km="28", days="200")
    add(
        "home_office",
        employee,
        fewer_days,
        {"src.s1.home_office_days": "70"},
        "home_office_allowance",
        "a",
        days="70",
        office_days="150",
        km="28",
    )
    add(
        "equipment",
        employee,
        COMMUTE,
        {
            "src.s1.equipment_items": "2",
            "src.s1.equipment_1_price": "1199",
            "src.s1.equipment_1_month": "3",
            "src.s1.equipment_1_year": str(year),
            "src.s1.equipment_1_computer": True,
            "src.s1.equipment_1_vat": "standard",
            "src.s1.equipment_1_private_share": "40",
            "src.s1.equipment_2_price": "329",
            "src.s1.equipment_2_month": "9",
            "src.s1.equipment_2_year": str(year),
            "src.s1.equipment_2_computer": False,
            "src.s1.equipment_2_vat": "standard",
            "src.s1.equipment_2_private_share": "0",
        },
        "work_equipment_expenses",
        "a",
        laptop="1199",
        private="40",
        chair="329",
    )
    wash = laundry_cost(year, **WASH)
    add(
        "laundry",
        employee,
        COMMUTE,
        {"src.s1.other_work_expenses": wash["amount"]},
        "work_expenses",
        "a",
        kilograms=wash["kilograms"],
        per_kilogram=wash["per_kilogram"],
        weeks="46",
        household="2",
    )
    found["laundry"]["amount"] = wash["amount"]
    add(
        "craftsmen",
        employee,
        {},
        {"hh.craftsmen_labour": "1180"},
        "household_reduction",
        None,
        labour="1180",
        material="740",
    )
    add(
        "services",
        employee,
        {},
        {"hh.household_services": "1560"},
        "household_reduction",
        None,
        costs="1560",
        monthly="130",
    )
    add(
        "service_charges",
        employee,
        {},
        {"hh.household_services": "230", "hh.craftsmen_labour": "95"},
        "household_reduction",
        None,
        caretaker="140",
        stairs="90",
        services="230",
        chimney="95",
    )
    moved = {
        "src.s1.moving": True,
        "src.s1.moving_date": f"{year}-09-01",
        "src.s1.moving_own_dwelling": True,
        "src.s1.moving_other_persons": "0",
        "src.s1.moving_transport": "1450",
        "src.s1.moving_double_rent": "780",
    }
    add("moving", employee, COMMUTE, moved, "moving_expenses", "a", transport="1450", rent="780")
    trips = {
        "src.s1.business_travel": True,
        "src.s1.travel_abroad": False,
        "src.s1.travel_three_month_limit_ok": True,
        "src.s1.travel_car_km": "860",
        "src.s1.travel_days_full": "1",
        "src.s1.travel_days_partial": "6",
    }
    add(
        "travel",
        employee,
        COMMUTE,
        trips,
        "business_travel_expenses",
        "a",
        km="860",
        full="1",
        partial="6",
        single="4",
    )
    found["travel"]["meals"] = amount(
        value(
            employee(year, COMMUTE | trips | {"src.s1.travel_car_km": "0"}), "business_travel_expenses", "a"
        )
    )
    found["travel"]["car"] = amount(Decimal(found["travel"]["amount"]) - Decimal(found["travel"]["meals"]))
    add(
        "training",
        employee,
        COMMUTE,
        {"src.s1.training_costs": "1400"},
        "training_expenses",
        "a",
        fee="1290",
        books="110",
        costs="1400",
    )
    add(
        "childcare",
        parents,
        {},
        {"child.k1.childcare_costs": "3600"},
        "childcare_expenses",
        None,
        costs="3600",
        monthly="300",
    )
    ill = employee(year, {"hh.illness_costs": "3900"})
    add(
        "illness",
        employee,
        {},
        {"hh.illness_costs": "3900"},
        "illness_burden",
        None,
        costs="3900",
        implant="3650",
        glasses="250",
    )
    found["illness"]["own"] = amount(value(ill, "reasonable_burden"))
    found["illness"]["income"] = amount(value(ill, "total_income"))
    add("donation", employee, {}, {"hh.donations": "250"}, "donations_deduction", None, donation="250")
    if year == 2026:
        case = pensioner(year, {})
        tax = balance(case)
        found["pension"] = {
            "annual": "21600",
            "monthly": "1800",
            "start": "2025",
            "income": amount(value(case, "pension_income", "a")),
            "insurance": "2680",
            "tax": amount(tax),
            "after": amount(
                balance(pensioner(year, {"hh.household_services": "230", "hh.craftsmen_labour": "95"}))
            ),
        }
        found |= groups(year)
    return found


# What the employee pays into the social insurances, in proportion to the wages.
CONTRIBUTIONS = (
    "pension_employee",
    "pension_employer",
    "health_employee",
    "care_employee",
    "unemployment_employee",
)
RENTED: dict[str, Any] = {
    "src.r1.rental_property_type": "building",
    "src.r1.rental_acquired_date": "2019-03-01",
    "src.r1.rental_completion_date": "1984-06-01",
    "src.r1.rental_cost_total": "168000",
    "src.r1.rental_land_cost": "33600",
    "src.r1.rental_abroad": False,
    "src.r1.rental_rent": "8160",
    "src.r1.rental_loan_interest": "3350",
    "src.r1.rental_management": "384",
    "src.r1.rental_repairs": "890",
}


def wages(gross: str, wage_tax: str | None = None) -> dict[str, Any]:
    """Other wages than those of the employee, with the contributions for them."""
    share = Decimal(gross) / Decimal(EMPLOYEE["src.s1.gross_wage"])
    found = {"src.s1.gross_wage": gross} | {
        f"src.s1.{name}": amount((Decimal(EMPLOYEE[f"src.s1.{name}"]) * share).quantize(Decimal("0.01")))
        for name in CONTRIBUTIONS
    }
    return found if wage_tax is None else found | {"src.s1.wage_tax": wage_tax}


def withheld(year: int, monthly: str, months: int) -> str:
    """Wage tax of some months: the employer withholds each month as if the wages came all year."""
    whole = employee(year, wages(str(Decimal(monthly) * 12), "0"))
    return str((balance(whole) * months / 12).to_integral_value(rounding=ROUND_FLOOR))


def with_source(year: int, kind: Any, facts: dict[str, Any]) -> Assessment:
    """The employee with one more source of income, `x1`."""
    return Assessment(
        year=year,
        filing="single",
        taxpayers=(Taxpayer(id="a"),),
        sources=(
            IncomeSource(id="s1", taxpayer_id="a", kind="employment"),
            IncomeSource(id="x1", taxpayer_id="a", kind=kind),
        ),
        facts=_facts(EMPLOYEE | facts),
    )


def alone_with_child(year: int, facts: dict[str, Any]) -> Assessment:
    return Assessment(
        year=year,
        filing="single",
        taxpayers=(Taxpayer(id="a"),),
        children=(Child(id="k1"),),
        child_links=(ChildLink(child_id="k1", taxpayer_id="a", relation="own"),),
        sources=(IncomeSource(id="s1", taxpayer_id="a", kind="employment"),),
        facts=_facts(
            EMPLOYEE
            | wages("38000")
            | {
                "src.s1.tax_class": "2",
                "child.k1.birth_date": f"{year - 5}-05-10",
                "child.k1.child_benefit_months": "12",
                "link.k1.a.other_parent_full_share": False,
            }
            | facts
        ),
    )


def groups(year: int) -> dict[str, dict[str, str]]:
    """One worked example for each page that speaks to a group of people (web/src/site/groups.ts)."""
    found: dict[str, dict[str, str]] = {}
    base = balance(employee(year, {}))

    def less(facts: dict[str, Any]) -> str:
        return amount(base - balance(employee(year, facts)))

    def expenses(facts: dict[str, Any], node: str = "work_expenses") -> str:
        return amount(value(employee(year, facts), node, "a"))

    office = {
        "src.s1.commuting_km": "14",
        "src.s1.commuting_days": "140",
        "src.s1.commuting_own_car": True,
        "src.s1.home_office_days": "80",
        "src.s1.work_phone_monthly_costs": "45",
        "src.s1.work_phone_months": "12",
        "src.s1.account_fee_flat": True,
        "src.s1.training_costs": "240",
    }
    found["office"] = {
        "km": "14",
        "days": "140",
        "home": "80",
        "course": "240",
        "commute": expenses(office, "commuting_allowance"),
        "home_office": expenses(office, "home_office_allowance"),
        "amount": expenses(office),
        "saving": less(office),
    }
    far = {"src.s1.commuting_km": "64", "src.s1.commuting_days": "185", "src.s1.commuting_own_car": True}
    found["far"] = {"km": "64", "days": "185", "amount": expenses(far), "saving": less(far)}
    premium = wages("13200", "0") | {
        "src.s1.commuting_km": "45",
        "src.s1.commuting_days": "200",
        "src.s1.commuting_own_car": True,
        "hh.mobility_premium_request": True,
    }
    found["premium"] = {"gross": "13200", "km": "45", "amount": amount(-balance(employee(year, premium)))}
    fitter = {
        "src.s1.business_travel": True,
        "src.s1.travel_abroad": False,
        "src.s1.travel_three_month_limit_ok": True,
        "src.s1.travel_days_full": "66",
        "src.s1.travel_days_partial": "88",
        "src.s1.travel_reimbursement": "1100",
    }
    found["fitter"] = {
        "trips": "44",
        "full": "66",
        "partial": "88",
        "paid": "1100",
        "amount": expenses(fitter, "business_travel_expenses"),
        "saving": less(fitter),
    }
    lorry = fitter | {
        "src.s1.travel_days_full": "120",
        "src.s1.travel_days_partial": "90",
        "src.s1.travel_reimbursement": "3000",
    }
    sleeps = lorry | {"src.s1.travel_driver": True, "src.s1.travel_driver_days": "210"}
    found["lorry"] = {
        "days": "210",
        "amount": amount(
            Decimal(expenses(sleeps, "business_travel_expenses"))
            - Decimal(expenses(lorry, "business_travel_expenses"))
        ),
        "saving": amount(Decimal(less(sleeps)) - Decimal(less(lorry))),
    }
    monthly = "2400"
    student = wages("7200", withheld(year, monthly, 3)) | {
        f"src.s1.{name}": "0" for name in ("health_employee", "care_employee", "unemployment_employee")
    }
    found["student"] = {
        "monthly": monthly,
        "months": "3",
        "gross": "7200",
        "wage_tax": str(student["src.s1.wage_tax"]),
        "amount": amount(-balance(employee(year, student))),
    }
    starter = wages("17000", withheld(year, "3400", 5))
    found["starter"] = {
        "monthly": "3400",
        "months": "5",
        "gross": "17000",
        "wage_tax": str(starter["src.s1.wage_tax"]),
        "income": amount(value(employee(year, starter), "taxable_income")),
        "amount": amount(-balance(employee(year, starter))),
    }
    relief = alone_with_child(year, {"tp.a.single_parent_months": "12"})
    care = alone_with_child(year, {"tp.a.single_parent_months": "12", "child.k1.childcare_costs": "2400"})
    without = alone_with_child(year, {"tp.a.single_parent_months": "0"})
    found["alone"] = {
        "gross": "38000",
        "care": "2400",
        "relief": amount(balance(without) - balance(relief)),
        "childcare": amount(balance(relief) - balance(care)),
        "saving": amount(balance(without) - balance(care)),
    }
    side = {
        "src.x1.cash_accounting": True,
        "src.x1.eur_small_business": True,
        "src.x1.eur_special_items": False,
        "src.x1.eur_revenue": "6400",
        "src.x1.eur_office": "620",
        "src.x1.eur_advertising": "180",
        "src.x1.eur_other_costs": "1100",
    }
    shop = with_source(year, "self_employed", side)
    found["side"] = {
        "revenue": "6400",
        "costs": "1900",
        "profit": "4500",
        "amount": amount(balance(shop) - base),
    }
    flat = with_source(year, "rental", {key.replace(".r1.", ".x1."): one for key, one in RENTED.items()})
    found["rented"] = {
        "monthly": "680",
        "rent": RENTED["src.r1.rental_rent"],
        "interest": RENTED["src.r1.rental_loan_interest"],
        "management": RENTED["src.r1.rental_management"],
        "repairs": RENTED["src.r1.rental_repairs"],
        "depreciation": amount(value(flat, "rental_depreciation", "x1")),
        "amount": amount(balance(flat) - base),
    }
    coin = {"tp.a.private_sales_gains": "1400"}
    found["coin"] = {"gain": "1400", "amount": amount(balance(employee(year, coin)) - base)}
    bank = {"tp.a.cap_other": "640", "tp.a.capital_tax_withheld": "160", "tp.a.capital_soli_withheld": "8.80"}
    found["bank"] = {"interest": "640", "amount": less(bank)}
    wash = laundry_cost(year, loads_per_week=3, fill="few", wash="boil", weeks=44, household=2)
    nurse = {
        "src.s1.commuting_km": "19",
        "src.s1.commuting_days": "205",
        "src.s1.commuting_own_car": True,
        "src.s1.training_costs": "480",
        "src.s1.other_work_expenses": wash["amount"],
    }
    found["nurse"] = {
        "km": "19",
        "days": "205",
        "training": "480",
        "laundry": wash["amount"],
        "commute": expenses(nurse, "commuting_allowance"),
        "amount": expenses(nurse),
        "saving": less(nurse),
    }
    teacher = {
        "src.s1.commuting_km": "16",
        "src.s1.commuting_days": "185",
        "src.s1.commuting_own_car": True,
        "src.s1.home_office_days": "205",
        "src.s1.training_costs": "310",
    }
    found["teacher"] = {
        "km": "16",
        "days": "185",
        "home": "205",
        "books": "310",
        "commute": expenses(teacher, "commuting_allowance"),
        "home_office": expenses(teacher, "home_office_allowance"),
        "amount": expenses(teacher),
        "saving": less(teacher),
    }
    both = balance(parents(year, {}))
    found["parental"] = {
        "benefit": "9000",
        "amount": amount(balance(parents(year, {"tp.b.benefit_parental": "9000"})) - both),
    }
    nine_months = wages("38448", withheld(year, "4272", 9))
    found["short_time"] = {
        "gross": "38448",
        "months": "3",
        "benefit": "4950",
        "amount": amount(-balance(employee(year, nine_months | {"src.s1.benefit_employer": "4950"}))),
        "plain": amount(-balance(employee(year, nine_months))),
    }
    return found


# -- samples for the calculators -----------------------------------------------------------------------------


def washing(year: int) -> list[list[str]]:
    found = []
    for loads, fill, weeks, household, dryer in product(
        (1, 3), ("few", "half", "full"), (20, 46), (1, 2, 4), ("none", "vented", "condenser")
    ):
        cost = laundry_cost(
            year,
            loads_per_week=loads,
            fill=fill,
            weeks=weeks,
            household=household,
            dryer=dryer,
            wash="colour",
        )
        found.append([str(loads), fill, str(weeks), str(household), dryer, cost["amount"]])
    return found


def samples(year: int) -> dict[str, list[list[str]]]:
    """Inputs and the amount of the engine: the small calculators on the pages have to give the same."""
    commute = [
        [
            km,
            days,
            "car" if car else "other",
            amount(
                value(
                    employee(
                        year,
                        {
                            "src.s1.commuting_km": km,
                            "src.s1.commuting_days": days,
                            "src.s1.commuting_own_car": car,
                        },
                    ),
                    "commuting_allowance",
                    "a",
                )
            ),
        ]
        for km, days, car in product(
            ("1", "7", "20", "21", "35", "90", "150"), ("1", "133", "230"), (True, False)
        )
    ]
    home = [
        [days, amount(value(employee(year, {"src.s1.home_office_days": days}), "home_office_allowance", "a"))]
        for days in ("1", "70", "209", "210", "211", "300")
    ]
    household = [
        [
            craft,
            service,
            amount(
                value(
                    employee(
                        year,
                        {
                            "src.s1.gross_wage": "95000",
                            "hh.shared_household": False,
                            "hh.craftsmen_labour": craft,
                            "hh.household_services": service,
                        },
                    ),
                    "household_reduction",
                )
            ),
        ]
        for craft, service in product(
            ("0", "95", "1183", "6000", "7001"), ("0", "333", "1560", "20000", "21000")
        )
    ]
    meals = [
        [
            km,
            partial,
            full,
            amount(
                value(
                    employee(
                        year,
                        {
                            "src.s1.business_travel": True,
                            "src.s1.travel_abroad": False,
                            "src.s1.travel_three_month_limit_ok": True,
                            "src.s1.travel_car_km": km,
                            "src.s1.travel_days_partial": partial,
                            "src.s1.travel_days_full": full,
                        },
                    ),
                    "business_travel_expenses",
                    "a",
                )
            ),
        ]
        for km, partial, full in product(("0", "333", "860"), ("0", "7"), ("0", "3"))
    ]
    care = [
        [costs, amount(value(parents(year, {"child.k1.childcare_costs": costs}), "childcare_expenses"))]
        for costs in ("1", "333", "3600", "5999", "6000", "6001", "9000")
    ]
    burden = []
    for wage, costs in product(("22000", "51266", "80000"), ("500", "3900", "9000")):
        for kind, case in (("none", employee), ("few", parents)):
            built = case(year, {"src.s1.gross_wage": wage, "hh.illness_costs": costs})
            burden.append(
                [amount(value(built, "total_income")), kind, costs, amount(value(built, "illness_burden"))]
            )
    return {
        "commute": commute,
        "home_office": home,
        "household": household,
        "travel": meals,
        "childcare": care,
        "illness": burden,
        "laundry": washing(year),
    }


# -- forms and certificate -----------------------------------------------------------------------------------

LINES = {
    "commute": ("employment", "src.commuting_km"),
    "home_office": ("employment", "src.home_office_days"),
    "equipment": ("employment", "src.equipment_{n}_price"),
    "laundry": ("employment", "src.other_work_expenses"),
    "craftsmen": ("household_services", "hh.craftsmen_labour"),
    "services": ("household_services", "hh.household_services"),
    "moving": ("employment", "src.moving_transport"),
    "travel": ("employment", "src.travel_car_km"),
    "meals": ("employment", "src.travel_days_partial"),
    "training": ("employment", "src.training_costs"),
    "childcare": ("child", "child.childcare_costs"),
    "illness": ("burdens", "hh.illness_costs"),
    "donation": ("special_expenses", "hh.donations"),
    "pension": ("pension", "src.pension_annual"),
    "wage": ("employment", "src.gross_wage"),
}


def form_lines() -> dict[str, dict[str, str]]:
    """Annex and line of 2025, the newest forms that were read."""
    register = load_forms(2025)
    assert register is not None
    found = {}
    for name, (wanted, key) in LINES.items():
        form = next(form for form in register.forms if form.id == wanted)
        line = next(line for line in form.lines if _full_key(key) in line.keys)
        number = line.line if isinstance(line.line, str) else (line.line or ("",))[0]
        found[name] = {"form": form.name, "line": number}
    return found


def certificate() -> list[list[str]]:
    """The printed lines most people find on their wage tax certificate of 2026."""
    raw = load_file(current().catalogue.joinpath("de", "wage-certificate.yaml"))["lines"]
    wanted = ("3", "4", "5", "6", "10", "15", "17", "18", "20", "22a", "23a", "25", "26", "27")
    return [[number, raw[number].get("long", raw[number]["label"])] for number in wanted]


def build() -> dict[str, Any]:
    return {
        "rules": {str(year): rules(year) for year in YEARS},
        "derived": {str(year): derived(year) for year in YEARS},
        "deadlines": {str(year): deadlines(year) for year in DEADLINE_YEARS},
        "examples": {str(year): examples(year) for year in YEARS},
        "samples": {str(year): samples(year) for year in YEARS},
        "person": {"gross": EMPLOYEE["src.s1.gross_wage"]},
        "lines": form_lines(),
        "form_years": [year for year in DEADLINE_YEARS if load_forms(year) is not None],
        "certificate": certificate(),
    }


def worth() -> dict[str, Any]:
    """How much less tax the way to work means for the employee, by distance, and until when to file."""
    year = YEARS[-1]
    base = balance(employee(year, {}))
    return {
        "year": year,
        "gross": EMPLOYEE["src.s1.gross_wage"],
        "days": COMMUTE["src.s1.commuting_days"],
        "lump_sum": text(Decimal(str(load_parameters(year).get("employment.employee_lump_sum").value))),
        "commute": [
            [km, amount(base - balance(employee(year, COMMUTE | {"src.s1.commuting_km": str(km)})))]
            for km in range(5, 61, 5)
        ],
        "deadlines": {str(one): deadlines(one)["voluntary"] for one in DEADLINE_YEARS[:-1]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="only compare, exit 1 if the file is not current"
    )
    check = parser.parse_args().check
    load_catalogue(YEARS[-1])
    for target, found in ((TARGET, build()), (START, worth())):
        wanted = json.dumps(found, ensure_ascii=False, indent=1) + "\n"
        if not check:
            target.write_text(wanted, encoding="utf-8")
        elif not target.exists() or target.read_text(encoding="utf-8") != wanted:
            name = target.relative_to(ROOT)
            print(f"{name} is not current: run uv run python scripts/site-figures.py", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
