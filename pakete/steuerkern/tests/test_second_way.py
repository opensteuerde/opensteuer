"""Results of 2025 and 2026 computed a second way and compared to the cent.

The expected side uses fractions and the wording of the law only: no node, no rule file and no rounding helper
of the program. Every amount of a year stands in `LAW`: 2026 as read on 01.01.2027 in the EStG and SolzG on
gesetze-im-internet.de, 2025 in the wording before BGBl. 2025 I Nr. 363. All people are invented.
The tariff written here is itself held against the recorded answers of the calculator of the BMF.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from math import floor
from typing import Any

import pytest
from builders import child_facts, couple, person, salaried
from hilfen import BMF_VERZEICHNIS
from steuerkern import calculate
from steuerkern.engine import Status

F = Fraction
NOTHING = Fraction(0)
LAW: dict[int, dict[str, Any]] = {
    2025: {
        # § 32a Abs. 1: basic allowance, end and factor of zone 2, end, factor and constant of zone 3,
        # end and constant of zone 4, constant of zone 5
        "tariff": (12096, 17443, "932.30", 68480, "176.64", "1015.13", 277825, "10911.92", "19246.67"),
        "soli_limit": 19950,
        "child": (3336, 1464, 255),
        "per_km": ("0.30", "0.38"),
        "pension_share": "0.835",
        "service_relief": ("0.132", 990, 297),
        "age_relief": ("0.132", 627),
        "party": 1650,
        "union_beside": False,
    },
    2026: {
        "tariff": (12348, 17799, "914.51", 69878, "173.10", "1034.87", 277825, "11135.63", "19470.38"),
        "soli_limit": 20350,
        "child": (3414, 1464, 259),
        "per_km": ("0.38", "0.38"),
        "pension_share": "0.84",
        "service_relief": ("0.128", 960, 288),
        "age_relief": ("0.128", 608),
        "party": 3300,
        "union_beside": True,
    },
}


@dataclass(frozen=True)
class Expected:
    taxable: Fraction
    tax: Fraction
    soli: Fraction
    church: Fraction = NOTHING


def cents_down(amount: Fraction) -> Fraction:
    return F(floor(amount * 100), 100)


def euro_up(amount: Fraction) -> Fraction:
    return F(-floor(-amount))


def tariff(year: int, taxable: Fraction, people: int = 1) -> int:
    """§ 32a Abs. 1 and 5."""
    free, end2, a2, end3, a3, c3, end4, c4, c5 = LAW[year]["tariff"]
    x = floor(max(F(0), F(floor(taxable), people)))
    if x <= free:
        tax = F(0)
    elif x <= end2:
        y = F(x - free, 10000)
        tax = (F(a2) * y + 1400) * y
    elif x <= end3:
        z = F(x - end2, 10000)
        tax = (F(a3) * z + 2397) * z + F(c3)
    elif x <= end4:
        tax = F("0.42") * x - F(c4)
    else:
        tax = F("0.45") * x - F(c5)
    return floor(tax) * people


def soli(year: int, base: Fraction, people: int = 1) -> Fraction:
    """§ 3 Abs. 3, § 4 SolzG."""
    limit = LAW[year]["soli_limit"] * people
    if base <= limit:
        return F(0)
    return cents_down(min(F("0.055") * base, F("0.119") * (base - limit)))


Case = tuple[Any, Expected]


def employee(year: int) -> Case:
    """Commuter with a union, home office and paid contributions, Protestant in North Rhine-Westphalia."""
    law = LAW[year]
    wage, pension, health, care, unemployment = (
        F(61350),
        F("5705.55"),
        F("5245.43"),
        F("1472.40"),
        F("797.55"),
    )
    facts = {
        "src.s1.wage_tax": "9500",
        "src.s1.church_tax_withheld": "855",
        "src.s1.tax_class": "1",
        "tp.a.church_member": True,
        "tp.a.state": "NW",
        "src.s1.commuting_days": 190,
        "src.s1.commuting_km": 35,
        "src.s1.commuting_own_car": True,
        "src.s1.home_office_days": 40,
        "src.s1.union_fees": "613.50",
        "src.s1.pension_employee": str(float(pension)),
        "src.s1.pension_employer": str(float(pension)),
        "src.s1.health_employee": str(float(health)),
        "src.s1.health_sick_pay": True,
        "src.s1.care_employee": str(float(care)),
        "src.s1.unemployment_employee": str(float(unemployment)),
    }
    first, further = law["per_km"]
    way = 190 * (20 * F(first) + 15 * F(further))
    # Costs above the lump sum of 1,230: the union fees count in full in both years.
    costs = way + 40 * 6 + F("613.50")
    # § 10 Abs. 1 Nr. 3: 4 percent of the health contributions are for sick pay, cut to euros in practice.
    basic = health - floor(health * F("0.04")) + care
    provisions = pension + max(basic, min(F(1900), basic + unemployment + health * F("0.04")))
    taxable = floor(wage - costs - provisions - 855)
    tax = tariff(year, F(taxable))
    return salaried("61350", facts=facts, year=year), Expected(
        F(taxable), F(tax), soli(year, F(tax)), cents_down(F("0.09") * tax)
    )


def small_costs(year: int) -> Case:
    """Costs of 700 below the lump sum beside union fees of 240 (§ 9a Satz 3)."""
    facts = {
        "src.s1.wage_tax": "4000",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "src.s1.training_costs": "700",
        "src.s1.union_fees": "240",
    }
    used = 1230 + 240 if LAW[year]["union_beside"] else max(1230, 700 + 240)
    taxable = F(38000 - used - 36)
    return salaried("38000", facts=facts, year=year), Expected(taxable, F(tariff(year, taxable)), F(0))


def couple_case(year: int, wage_a: int, wage_b: int) -> Case:
    """Two children of 8 and 4, care for the younger one 3,000: child allowance or child benefit."""
    children: dict[str, Any] = {
        **child_facts("k", f"{year - 8}-03-10"),
        **child_facts("m", f"{year - 4}-07-21", childcare_costs="3000"),
    }
    assessment = couple(
        wage_a,
        wage_b,
        year=year,
        children=("k", "m"),
        links=(("k", "a", "own"), ("k", "b", "own"), ("m", "a", "own"), ("m", "b", "own")),
        church=(True, "BY"),
        facts=children,
    )
    allowance, care, benefit = LAW[year]["child"]
    before = F(wage_a + wage_b - 2 * 1230 - 2400)  # 80 percent of 3,000; above the lump sum of § 10c
    reduced = before - 2 * 2 * (allowance + care)
    plain, lowered, paid = tariff(year, before, 2), tariff(year, reduced, 2), 2 * 12 * benefit
    better = plain - lowered > paid
    tax = lowered + paid if better else plain
    # § 51a Abs. 2 EStG, § 3 Abs. 2 SolzG: the tax after the child allowances in any case.
    return assessment, Expected(
        reduced if better else before,
        F(tax),
        soli(year, F(lowered), 2),
        2 * cents_down(F("0.08") * lowered / 2),
    )


def pensioner(year: int) -> Case:
    """First pension in January of the year, 50 degrees of disability, union, craftsmen in the flat."""
    facts = {
        "src.p.pension_kind": "statutory",
        "src.p.pension_annual": "26400",
        "src.p.pension_start_year": year,
        "src.p.pension_reference_annual": "26400",
        "tp.a.disability_degree": 50,
        "hh.craftsmen_labour": "900",
    }
    if year == 2026:
        facts["src.p.pension_union_fees"] = "96"
    taxed = euro_up(26400 * F(LAW[year]["pension_share"]))
    taxable = taxed - 102 - (96 if year == 2026 else 0) - 36 - 1140
    tax = max(0, tariff(year, taxable) - 180)
    return person(
        facts=facts, birth=f"{year - 66}-01-01", other_sources=(("p", "a", "pension"),), year=year
    ), Expected(taxable, F(tax), F(0))


def retired_official(year: int) -> Case:
    """Pension of a civil servant since January of the year (§ 19 Abs. 2)."""
    facts = {
        "src.s1.service_pension_gross": "39600",
        "src.s1.service_pension_start_year": year,
        "src.s1.service_pension_base": "39600",
        "src.s1.wage_tax": "5600",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "tp.a.birth_date": f"{year - 65}-06-01",
    }
    share, top, extra = LAW[year]["service_relief"]
    relief = min(39600 * F(share), F(top)) + extra
    taxable = 39600 - relief - 102 - 36
    return salaried("39600", facts=facts, year=year), Expected(taxable, F(tariff(year, taxable)), F(0))


def trader(year: int) -> Case:
    """Shop with a profit of 110,000: relief for the trade tax (§ 35)."""
    base_amount = floor((110000 - 24500) * F("0.035"))
    facts = {
        "src.b1.profit": "110000",
        "src.b1.trade_tax_base_amount": str(base_amount),
        "src.b1.trade_tax_payable": str(base_amount * 41 // 10),
    }
    taxable = F(110000 - 36)
    full = tariff(year, taxable)
    # Four times the base amount, at most the trade tax; all positive income is from the business.
    tax = F(full) - min(4 * base_amount, base_amount * 41 // 10, full)
    return person(facts=facts, other_sources=(("b1", "a", "business"),), year=year), Expected(
        taxable, tax, soli(year, tax)
    )


def high_earner(year: int) -> Case:
    """Highest rate, gift to a charity and to a party (§§ 10b, 34g)."""
    facts = {
        "src.s1.wage_tax": "120000",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "hh.donations": "5000",
        "hh.party_donations": "4000",
    }
    half = LAW[year]["party"]  # § 34g: half of at most this sum; what is above goes to § 10b Abs. 2
    above = min(F(4000 - half), F(half))
    taxable = 330000 - 1230 - 5000 - above
    tax = F(tariff(year, taxable)) - F(half, 2)
    return salaried("330000", facts=facts, year=year), Expected(taxable, tax, soli(year, tax))


def out_of_work(year: int) -> Case:
    """Wage of some months and unemployment benefit (§ 32b): the rate has four decimals, cut."""
    facts = {
        "src.s1.wage_tax": "1500",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "tp.a.benefit_unemployment": "9300",
    }
    taxable = F(23000 - 1230 - 36)
    with_benefit = taxable + 9300
    rate = F(floor(F(tariff(year, with_benefit)) / with_benefit * 100 * 10000), 10000)
    return salaried("23000", facts=facts, year=year), Expected(taxable, F(floor(taxable * rate / 100)), F(0))


def sick_year(year: int) -> Case:
    """Illness of 7,500 with the burden in steps of § 33 Abs. 3: 5, 6 and 7 percent without children."""
    facts = {
        "src.s1.wage_tax": "9000",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "hh.illness_costs": "7500",
    }
    income = F(57230 - 1230)
    own = 15340 * F("0.05") + (51130 - 15340) * F("0.06") + (income - 51130) * F("0.07")
    taxable = F(floor(income - 36 - (7500 - own)))
    tax = F(tariff(year, taxable))
    return salaried("57230", facts=facts, year=year), Expected(taxable, tax, soli(year, tax))


def dismissed(year: int) -> Case:
    """Severance of 45,000 in the wage of 91,266 (§ 34 Abs. 1: five times the tax on a fifth)."""
    facts = {
        "src.s1.wage_tax": "18000",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "src.s1.severance": "45000",
        "src.s1.extraordinary_concentrated": True,
    }
    taxable = F(91266 - 1230 - 36)
    rest = taxable - 45000
    low = tariff(year, rest)
    tax = F(low + 5 * (tariff(year, rest + 9000) - low))
    return salaried("91266", facts=facts, year=year), Expected(taxable, tax, soli(year, tax))


def older_freelancer(year: int) -> Case:
    """Born 64 years before the year began: age relief (§ 24a) on a profit of 24,000."""
    share, top = LAW[year]["age_relief"]
    relief = min(euro_up(24000 * F(share)), F(top))
    taxable = 24000 - relief - 36
    return person(
        facts={"src.b1.profit": "24000"},
        birth=f"{year - 65}-05-05",
        other_sources=(("b1", "a", "self_employed"),),
        year=year,
    ), Expected(taxable, F(tariff(year, taxable)), F(0))


CASES: dict[str, Callable[[int], Case]] = {
    "employee": employee,
    "small costs and a union": small_costs,
    "couple, child benefit": lambda year: couple_case(year, 42000, 24000),
    "couple, child allowance": lambda year: couple_case(year, 118000, 64000),
    "pensioner": pensioner,
    "retired official": retired_official,
    "trader": trader,
    "high earner": high_earner,
    "out of work": out_of_work,
    "sick year": sick_year,
    "dismissed": dismissed,
    "older freelancer": older_freelancer,
}


@pytest.mark.parametrize("year", [2025, 2026])
@pytest.mark.parametrize("name", CASES)
def test_the_second_way_gives_the_same(name: str, year: int) -> None:
    assessment, expected = CASES[name](year)
    result = calculate(assessment)
    assert result.status == Status.COMPLETE, result.missing
    found = tuple(
        F(result.values[node].betrag)
        for node in ("taxable_income", "assessed_income_tax", "solidarity_surcharge", "church_tax")
    )
    assert found == (expected.taxable, expected.tax, expected.soli, expected.church)


@pytest.mark.parametrize("year", [2025, 2026])
def test_the_tariff_written_here_is_the_one_of_the_ministry(year: int) -> None:
    records = json.loads((BMF_VERZEICHNIS / f"{year}.json").read_text(encoding="utf-8"))["records"]
    for record in records:
        asked = record["input"]
        people = 2 if asked["split"] else 1
        assert tariff(year, F(str(asked["taxable"])), people) == record["expected"]["income"], asked["id"]
