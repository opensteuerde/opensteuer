"""Synthetic families for tax year 2024, end to end through `calculate`, and rules that end with 2024.

All persons are invented. The tax is computed by hand from § 32a Abs. 1 EStG for 2024 (X = taxable income,
result cut to full euros): with y = (X - 11,784) / 10,000 up to 17,005: (954.80 y + 1,400) y;
with z = (X - 17,005) / 10,000 up to 66,760: (181.19 z + 2,397) z + 991.21. No case reaches the
solidarity surcharge (tax up to 18,130, jointly 36,260).
"""

from __future__ import annotations

from typing import Any

import pytest
from builders import build, child_facts, couple, euro, link_fact, salaried, value
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.model import Assessment

PLAIN = {"tp.a.church_member": False, "src.s1.tax_class": "1", "src.s1.wage_tax": "0"}


def test_employee_with_a_commute_over_20_km() -> None:
    # 32 km on 220 days: 20 km x 0.30 + 12 km x 0.38 = 10.56 a day = 2,323.20 (more than 1,230).
    # Income 54,000 - 2,323.20 = 51,676.80. Pension 5,022, health 4,617 - 184 = 4,433, care 1,296 = 10,751.
    # Taxable 51,676.80 - 36 - 10,751 = 40,889.80 -> 40,889.
    # z = 2.3884: (181.19 z + 2,397) z = 2,829.754196 x 2.3884 = 6,758.58; + 991.21 = 7,749.79 -> 7,749.
    result = calculate(
        salaried(
            54000,
            year=2024,
            facts=PLAIN
            | {
                "src.s1.wage_tax": "8200",
                "src.s1.pension_employee": "5022",
                "src.s1.pension_employer": "5022",
                "src.s1.health_employee": "4617",
                "src.s1.care_employee": "1296",
                "src.s1.unemployment_employee": "702",
                "src.s1.health_sick_pay": True,
                "src.s1.commuting_km": "32",
                "src.s1.commuting_days": "220",
                "src.s1.commuting_own_car": True,
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("51676.80")
    assert result.values["taxable_income"] == Euro("40889")
    assert result.values["assessed_income_tax"] == Euro("7749")
    assert result.values["balance"].total == Euro("-451")  # 7,749 - 8,200


def _severance(**facts: Any) -> Assessment:
    """48,000 in Nr. 3 of the certificate, a severance of 20,000 taxed at the reduced rate in Nr. 10."""
    own = {
        "wage_tax": "7000",
        "reduced_wages": "20000",
        "reduced_wage_tax": "4000",
        "severance": "20000",
        "extraordinary_concentrated": True,
    } | facts
    return salaried(48000, year=2024, facts=PLAIN | {f"src.s1.{key}": val for key, val in own.items()})


def test_severance_beside_the_gross_wage() -> None:
    # 48,000 + 20,000 - 1,230 - 36 = 66,734; without the severance 46,734.
    # 46,734: z = 2.9729, 2,935.659751 z = 8,727.42; + 991.21 = 9,718.63 -> 9,718.
    # With a fifth 50,734: z = 3.3729, 3,008.135751 z = 10,146.14; + 991.21 = 11,137.35 -> 11,137.
    # 9,718 + 5 x 1,419 = 16,813 (66,734 without the reduced rate: 17,392).
    result = calculate(_severance())
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("66770")
    assert result.values["taxable_income"] == Euro("66734")
    assert result.values["assessed_income_tax"] == Euro("16813")
    assert result.values["balance"].total == Euro("5813")  # 16,813 - 7,000 - 4,000
    # Nr. 3: no health contributions, so the minimum lump sum of 1,900 is higher; Nr. 5: the severance.
    assert result.values["assessment_reason"].numbers == ("3", "5")


def test_reduced_wages_without_a_severance_are_refused() -> None:
    result = value(_severance(severance="19999.99"), "assessed_income_tax")
    assert result.status == Status.UNSUPPORTED
    assert result.refusal.code == "reduced_wages_unexplained"


def test_the_wage_tax_on_reduced_wages_is_needed() -> None:
    case = salaried(
        48000, year=2024, facts=PLAIN | {"src.s1.reduced_wages": "20000", "src.s1.severance": "20000"}
    )
    assert value(case, "withheld_income_tax").missing == ("src.s1.reduced_wage_tax",)


def test_from_2025_on_the_severance_is_part_of_the_gross_wage() -> None:
    facts = PLAIN | {"src.s1.severance": "20000", "src.s1.extraordinary_concentrated": True}
    # 68,000 - 1,230 in both years.
    assert euro(salaried(68000, year=2025, facts=facts), "sum_of_income") == 66770
    assert euro(_severance(), "sum_of_income") == 66770


def _family(wage_a: int, wage_b: int, *, wage_tax: tuple[str, str], childcare: str = "0") -> Assessment:
    return couple(
        wage_a,
        wage_b,
        year=2024,
        classes=("4", "4"),
        children=("k",),
        links=(("k", "a", "own"), ("k", "b", "own")),
        facts={
            "src.s1.wage_tax": wage_tax[0],
            "src.s2.wage_tax": wage_tax[1],
            **child_facts("k", "2019-04-08", childcare_costs=childcare),
            **link_fact("k", "a"),
            **link_fact("k", "b"),
        },
    )


def test_couple_with_childcare_and_the_child_allowances_of_2024() -> None:
    # 110,000 - 2,460 = 107,540; two thirds of 4,500 = 3,000 (instead of the lump sum of 72) = 104,540;
    # half 52,270: z = 3.5265, 3,035.966535 z = 10,706.34; + 991.21 = 11,697.55, tax 23,394.
    # With 6,612 + 2,928 = 9,540: 95,000; half 47,500: z = 3.0495, 2,949.538905 z = 8,994.62; + 991.21 =
    # 9,985.83, tax 19,970. Saving 3,424 > 12 x 250 = 3,000, so 19,970 + 3,000.
    result = calculate(_family(70000, 40000, wage_tax=("14000", "6000"), childcare="4500"))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("95000")
    assert result.values["child_allowances"] == Euro("9540")
    assert result.values["assessed_income_tax"] == Euro("22970")
    assert result.values["balance"].total == Euro("2970")


def test_couple_with_child_benefit_better() -> None:
    # 78,000 - 2,460 - 72 = 75,468; half 37,734: z = 2.0729, 2,772.588751 z = 5,747.30; + 991.21 = 6,738.51,
    # tax 13,476. With 9,540: 65,928; half 32,964: z = 1.5959, 2,686.161121 z = 4,286.84; + 991.21 =
    # 5,278.05, tax 10,556. Saving 2,920 < 3,000.
    result = calculate(_family(48000, 30000, wage_tax=("9000", "4500")))
    assert result.status == Status.COMPLETE
    assert result.values["child_allowances"] == Euro("0")
    assert result.values["assessed_income_tax"] == Euro("13476")
    assert result.values["balance"].total == Euro("-24")


def test_pensioner_since_2024() -> None:
    # Pension since January 2024: 83 % taxable (§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. aa EStG since the
    # Wachstumschancengesetz), 17 % of 21,600 = 3,672 free. 17,928 - 102 = 17,826; - 36 - 2,624.40 =
    # 15,165.60 -> 15,165. y = 0.3381: 1,722.81788 y = 582.48 -> 582.
    result = calculate(
        build(
            year=2024,
            other_sources=(("p", "a", "pension"),),
            facts={
                "tp.a.birth_date": "1958-01-11",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                "tp.a.private_basic_health": "2624.40",
                "src.p.pension_kind": "statutory",
                "src.p.pension_annual": "21600",
                "src.p.pension_start_year": 2024,
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("17826")
    assert result.values["taxable_income"] == Euro("15165")
    assert result.values["assessed_income_tax"] == Euro("582")


def test_self_employed_with_an_electric_car_and_a_declining_asset() -> None:
    # Electric car of 2024, list price 70,000 (limit since 2024): a quarter is 17,500, 1 % x 12 = 2,100.
    # Machine of April 2024 for 10,000 over 10 years: declining 2 x 10 % = 20 % (window 04 to 12/2024),
    # 9 of 12 months: 1,500. 50,000 + 2,100 - 5,000 - 1,500 = 45,600; - 36 = 45,564.
    # z = 2.8559: 2,914.460521 z = 8,323.41; + 991.21 = 9,314.62 -> 9,314.
    facts = {
        "cash_accounting": True,
        "eur_small_business": True,
        "eur_special_items": False,
        "eur_revenue": "50000",
        "eur_vehicle": "business",
        "eur_vehicle_private_use": True,
        "eur_vehicle_costs": "5000",
        "eur_cars": 1,
        "eur_car_1_fuel": "electric",
        "eur_car_1_list_price": "70000",
        "eur_car_1_acquired": "2024-01-02",
        "eur_car_1_method": "flat",
        "eur_car_1_mostly_business": True,
        "eur_car_1_asset": 0,
        "eur_car_1_private_months": 12,
        "eur_car_1_running_costs": "5000",
        "eur_assets": 1,
        "eur_asset_1_kind": "movable",
        "eur_asset_1_month": 4,
        "eur_asset_1_year": 2024,
        "eur_asset_1_method": "declining",
        "eur_asset_1_net_price": "10000",
        "eur_asset_1_life_years": 10,
    }
    result = calculate(
        build(
            year=2024,
            other_sources=(("f", "a", "self_employed"),),
            facts={
                "tp.a.birth_date": "1975-01-01",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                **{f"src.f.{key}": val for key, val in facts.items()},
            },
        )
    )
    assert result.status == Status.COMPLETE, (result.missing, result.reason)
    assert result.values["sum_of_income"] == Euro("45600")
    assert result.values["taxable_income"] == Euro("45564")
    assert result.values["assessed_income_tax"] == Euro("9314")


# --- rules of earlier years --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("health", "refund", "numbers"),
    [
        # Minimum lump sum of 12 % of 54,000, at most 1,900; more than the contributions of 1,500.
        ("1500", "0", ("3",)),
        ("1900", "0", ()),
        # Until 2025 every refund counts, whatever its amount.
        ("4000", "0.01", ("3",)),
    ],
)
def test_mandatory_assessment_for_health_contributions(
    health: str, refund: str, numbers: tuple[str, ...]
) -> None:
    facts = PLAIN | {
        "tp.a.private_basic_health": health,
        "tp.a.health_refunds": refund,
        "tp.a.health_cost_support": True,
    }
    assert value(salaried(54000, year=2024, facts=facts), "assessment_reason").value.numbers == numbers
