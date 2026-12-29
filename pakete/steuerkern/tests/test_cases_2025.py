"""Synthetic families for tax year 2025, end to end through `calculate`.

All persons are invented. The tax is computed by hand from § 32a Abs. 1 EStG for 2025 (X = taxable income,
result cut to full euros): with y = (X - 12,096) / 10,000 up to 17,443: (932.30 y + 1,400) y;
with z = (X - 17,443) / 10,000 up to 68,480: (176.64 z + 2,397) z + 1,015.13. No case reaches the
solidarity surcharge (tax up to 19,950, jointly 39,900).
"""

from __future__ import annotations

from builders import build, child_facts, couple, link_fact, salaried
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.model import Assessment


def _couple_with_child(wage_a: int, wage_b: int, *, wage_tax: tuple[str, str]) -> Assessment:
    return couple(
        wage_a,
        wage_b,
        year=2025,
        classes=("4", "4"),
        children=("k",),
        links=(("k", "a", "own"), ("k", "b", "own")),
        facts={
            "src.s1.wage_tax": wage_tax[0],
            "src.s2.wage_tax": wage_tax[1],
            **child_facts("k", "2019-04-08"),
            **link_fact("k", "a"),
            **link_fact("k", "b"),
        },
    )


def test_employee_with_a_commute_over_20_km() -> None:
    # 32 km on 220 days: 20 km x 0.30 + 12 km x 0.38 = 10.56 a day = 2,323.20 (more than 1,230).
    # Income 54,000 - 2,323.20 = 51,676.80.
    # Pension: 5,022 + 5,022 employer - 5,022 = 5,022. Health 4,617 less 4 % for sick pay (184.68, cut to 184
    # as the tax offices do, provisions.health_sick_pay_reduction_rounding) = 4,433; care 1,296: 5,729, above
    # 1,900, so unemployment insurance does not count. Together 10,751.
    # Taxable 51,676.80 - 36 - 10,751 = 40,889.80 -> 40,889.
    # z = 2.3446: (176.64 z + 2,397) z = 2,811.150144 x 2.3446 = 6,591.023; + 1,015.13 = 7,606.15 -> 7,606.
    result = calculate(
        salaried(
            54000,
            year=2025,
            facts={
                "tp.a.church_member": False,
                "src.s1.tax_class": "1",
                "src.s1.wage_tax": "8000",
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
    assert result.values["assessed_income_tax"] == Euro("7606")
    assert result.values["balance"].total == Euro("-394")  # 7,606 - 8,000


def test_couple_with_child_benefit_better() -> None:
    # 78,000 - 2 x 1,230 - 72 = 75,468; half 37,734: z = 2.0291, 2,755.420224 z + 1,015.13 = 6,606.15,
    # tax 2 x 6,606 = 13,212. With the allowances 2 x (3,336 + 1,464) = 9,600: 65,868; half 32,934:
    # z = 1.5491, 2,670.633024 z + 1,015.13 = 5,152.20, tax 10,304. Saving 2,908 < benefit 12 x 255 = 3,060.
    result = calculate(_couple_with_child(48000, 30000, wage_tax=("9000", "4500")))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("75468")
    assert result.values["child_allowances"] == Euro("0")
    assert result.values["assessed_income_tax"] == Euro("13212")
    assert result.values["balance"].total == Euro("-288")  # 13,212 - 13,500


def test_couple_with_child_allowance_better() -> None:
    # 110,000 - 2,532 = 107,468; half 53,734: z = 3.6291, 3,038.044224 z + 1,015.13 = 12,040.49,
    # tax 24,080. With 9,600: 97,868; half 48,934: z = 3.1491, 2,953.257024 z + 1,015.13 = 10,315.23,
    # tax 20,630. Saving 3,450 > 3,060, so 20,630 + 3,060 = 23,690.
    result = calculate(_couple_with_child(70000, 40000, wage_tax=("14000", "6000")))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("97868")
    assert result.values["child_allowances"] == Euro("9600")
    assert result.values["assessed_income_tax"] == Euro("23690")
    assert result.values["balance"].total == Euro("3690")  # 23,690 - 20,000


def test_pensioner() -> None:
    # Pension since 2020: 80 % taxable, so 20 % of 17,400 = 3,480 stay free for good. 21,600 - 3,480 = 18,120;
    # - 102 lump sum = 18,018; - 36 - 1,846.80 health and 777.60 care = 15,357.60 -> 15,357.
    # y = 0.3261: (932.30 y + 1,400) y = 1,704.02303 x 0.3261 = 555.68 -> 555. Nothing withheld.
    result = calculate(
        build(
            year=2025,
            other_sources=(("p", "a", "pension"),),
            facts={
                "tp.a.birth_date": "1955-01-11",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                "tp.a.private_basic_health": "2624.40",
                "src.p.pension_kind": "statutory",
                "src.p.pension_annual": "21600",
                "src.p.pension_start_year": 2020,
                "src.p.pension_reference_annual": "17400",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("18018")
    assert result.values["taxable_income"] == Euro("15357")
    assert result.values["assessed_income_tax"] == Euro("555")
    assert result.values["balance"].total == Euro("555")
