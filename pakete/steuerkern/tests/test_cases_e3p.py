"""Synthetic people with maintenance received, foreign pensions, the opening clause or staking, end to end.

All persons are invented. The tax is computed by hand from § 32a Abs. 1 EStG (result cut to full euros).
2025: z = (X - 17,443) / 10,000: (176.64 z + 2,397) z + 1,015.13.
2026: z = (X - 17,799) / 10,000: (173.10 z + 2,397) z + 1,034.87.
"""

from __future__ import annotations

from typing import Any

import pytest
from builders import build, salaried
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro

_WORKER = {"tp.a.church_member": False, "src.s1.wage_tax": "4000", "src.s1.tax_class": "1"}
_RETIREE = {
    "tp.a.birth_date": "1955-01-11",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    # Since 2020: 20 % of 17,400 = 3,480 stay free: 21,600 - 3,480 = 18,120.
    "src.p.pension_kind": "statutory",
    "src.p.pension_annual": "21600",
    "src.p.pension_start_year": 2020,
    "src.p.pension_reference_annual": "17400",
}


def _retiree(facts: dict[str, Any]) -> Any:
    return calculate(
        build(
            year=2025,
            other_sources=(("p", "a", "pension"), ("q", "a", "pension")),
            facts={**_RETIREE, **facts},
        )
    )


@pytest.mark.parametrize(("year", "tax"), [(2025, "7523"), (2026, "7410")])
def test_divorced_employee_with_maintenance(year: int, tax: str) -> None:
    # 30,000 - 1,230 = 28,770; maintenance 12,000 - 102 = 11,898; together 40,668 - 36 = 40,632.
    # 2025: z = 2.3189: (409.61050 + 2,397) x 2.3189 = 6,508.25; + 1,015.13 = 7,523.38 -> 7,523.
    # 2026: z = 2.2833: (395.23923 + 2,397) x 2.2833 = 6,375.52; + 1,034.87 = 7,410.39 -> 7,410.
    result = calculate(
        salaried(
            30000,
            year=year,
            facts={
                **_WORKER,
                "tp.a.maintenance_receives": True,
                "tp.a.maintenance_received": "12000",
                "tp.a.maintenance_received_insurance": "0",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("40668")
    assert result.values["taxable_income"] == Euro("40632")
    assert result.values["assessed_income_tax"] == Euro(tax)


def test_retiree_with_an_austrian_pension_exempt_with_progression() -> None:
    # Austria: 9,600 since 2020, 20 % of 8,400 = 1,680 free: 7,920, only for the rate. The lump sum of 102 is
    # used up by the German pension: 18,120 - 102 - 36 = 17,982.
    # Rate: 17,982 + 7,920 = 25,902, z = 0.8459: (149.41978 + 2,397) x 0.8459 + 1,015.13 = 3,169.15 -> 3,169;
    # 3,169 / 25,902 = 12.2345 %. 17,982 x 12.2345 % = 2,200.008 -> 2,200.
    result = _retiree(
        {
            "src.q.pension_kind": "statutory",
            "src.q.pension_annual": "9600",
            "src.q.pension_start_year": 2020,
            "src.q.pension_reference_annual": "8400",
            "src.q.pension_abroad": True,
            "src.q.pension_abroad_state": "Österreich",
            "src.q.pension_abroad_method": "exempt",
            "src.q.pension_abroad_insurance": False,
            "src.q.pension_abroad_lump_sum": False,
            "src.q.pension_foreign_currency": False,
        }
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("17982")
    assert result.values["assessed_income_tax"] == Euro("2200")


def test_retiree_with_a_swiss_pension_taxed_in_germany() -> None:
    # Paid in francs: 14,000 EUR with 1,000 of increases. The free part follows the exchange rate:
    # 20 % of 13,000 = 2,600, so 11,400 are taxed. 18,120 + 11,400 - 102 - 36 = 29,382.
    # z = 1.1939: (210.89050 + 2,397) x 1.1939 = 3,113.56; + 1,015.13 = 4,128.69 -> 4,128.
    result = _retiree(
        {
            "src.q.pension_kind": "statutory",
            "src.q.pension_annual": "14000",
            "src.q.pension_start_year": 2020,
            "src.q.pension_abroad": True,
            "src.q.pension_abroad_state": "Schweiz",
            "src.q.pension_abroad_method": "only_germany",
            "src.q.pension_abroad_lump_sum": False,
            "src.q.pension_foreign_currency": True,
            "src.q.pension_adjustment": "1000",
        }
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("29382")
    assert result.values["assessed_income_tax"] == Euro("4128")


def test_retiree_with_the_opening_clause_and_costs() -> None:
    # Professional scheme since 2015 (70 %), 32,000, reference 28,000, certified share 20 %, 65 at the start.
    # 80 %: 25,600 - 30 % of 22,400 (6,720) = 18,880. 20 %: 6,400 x 18 % = 1,152. Together 20,032.
    # Costs 400 instead of 102: 19,632 - 36 = 19,596.
    # z = 0.2153: (38.03059 + 2,397) x 0.2153 = 524.26; + 1,015.13 = 1,539.39 -> 1,539.
    result = calculate(
        build(
            year=2025,
            other_sources=(("p", "a", "pension"),),
            facts={
                "tp.a.birth_date": "1950-02-02",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": True,
                "src.p.pension_kind": "statutory",
                "src.p.pension_annual": "32000",
                "src.p.pension_start_year": 2015,
                "src.p.pension_start_age": 65,
                "src.p.pension_reference_annual": "28000",
                "src.p.pension_opening_clause": True,
                "src.p.pension_opening_share": 20,
                "src.p.pension_costs": "400",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("19596")
    assert result.values["assessed_income_tax"] == Euro("1539")


@pytest.mark.parametrize(
    ("staking", "taxable", "tax"), [("255.99", "29964", "4293"), ("256", "30220", "4366")]
)
def test_freelancer_with_staking_below_and_at_the_limit(staking: str, taxable: str, tax: str) -> None:
    # 30,000 - 36 = 29,964: z = 1.2521: (221.17094 + 2,397) x 1.2521 = 3,278.21; + 1,015.13 = 4,293.34 ->
    # 4,293. From 256 on everything counts: 30,220: z = 1.2777: (225.69293 + 2,397) x 1.2777 = 3,351.01;
    # + 1,015.13 = 4,366.14 -> 4,366.
    result = calculate(
        build(
            year=2025,
            other_sources=(("s", "a", "self_employed"),),
            facts={
                "tp.a.birth_date": "1990-01-01",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                "src.s.profit": "30000",
                "tp.a.crypto_services_income": staking,
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro(taxable)
    assert result.values["assessed_income_tax"] == Euro(tax)


def test_employee_with_little_staking_income_pays_nothing_for_it() -> None:
    # 256 are income, but § 46 Abs. 3 EStG deducts side income of an employee up to 410 again:
    # 30,000 - 1,230 + 256 - 36 - 256 = 28,734.
    result = calculate(salaried(30000, year=2025, facts={**_WORKER, "tp.a.crypto_services_income": "256"}))
    assert result.values["sum_of_income"] == Euro("29026")
    assert result.values["taxable_income"] == Euro("28734")
