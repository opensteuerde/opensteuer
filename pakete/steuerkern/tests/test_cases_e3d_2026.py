"""Synthetic families with pensions, Versorgungsbezuege, civil servants and Riester, end to end (E3d).

All persons are invented. Tariff 2026: 20,750 -> 1,757 (z = 0.2951); 30,000 -> 4,217; 27,900 -> 3,632;
44,734 -> 8,747; 46,834 -> 9,453; every case works out its numbers below.
"""

from __future__ import annotations

from builders import build, person
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro


def test_family_pensioner_couple_with_all_pension_kinds() -> None:
    # a (born 1955): statutory pension since 2015 (70 %), reference annual 20,000 -> exempt 20,000 - 14,000 =
    # 6,000; annual 21,000 -> taxable 15,000. Private temporary pension (term 10 years, age 50 at the
    # start:
    #    12 %): 5,000 x 12 % = 600. Payout notice of 5,500: 3,000 fully taxable, 2,000 lifelong from unfunded
    #    contributions at age 66 (18 % = 360): 3,360. Together 18,960 - lump sum 102 = 18,858.
    # b (born 1957): retired civil servant, Versorgungsbezuege 25,000 (start 2016: 22.4 %, max 1,680,
    # Zuschlag 504;
    #    base 24,000: 22.4 % = 5,376 -> 1,680; relief 2,184): 25,000 - 2,184 - 102 = 22,714. No wages, so no
    #    employee lump sum.
    # Sum 18,858 + 22,714 = 41,572. Age relief of a (first year 2020: 16 %, at most 760): only the 3,000 that
    # are taxed in full count, the lump sum is used up by the Leibrenten: 480. Nothing for b.
    # 41,572 - 480 - 72 (special expenses, joint) = 41,020; half 20,510: z = 0.2711:
    # (46.92741 + 2,397) x 0.2711 + 1,034.87 = 1,697.42 -> 1,697; splitting tax 3,394.
    # Wage tax withheld for b: 2,500 -> balance 894.
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        sources=(("s1", "b"),),
        other_sources=(("p1", "a", "pension"), ("p2", "a", "pension"), ("p3", "a", "pension")),
        facts={
            "tp.a.birth_date": "1955-03-03",
            "tp.b.birth_date": "1957-02-02",
            "tp.a.church_member": False,
            "tp.b.church_member": False,
            "tp.a.health_cost_support": False,
            "src.p1.pension_kind": "statutory",
            "src.p1.pension_annual": "21000",
            "src.p1.pension_start_year": 2015,
            "src.p1.pension_reference_annual": "20000",
            "src.p2.pension_kind": "payout",
            "src.p2.pension_annual": "5500",
            "src.p2.pension_payout_full": "3000",
            "src.p2.pension_payout_life_annuity": "2000",
            "src.p2.pension_start_age": 66,
            "src.p3.pension_kind": "temporary",
            "src.p3.pension_annual": "5000",
            "src.p3.pension_start_age": 50,
            "src.p3.pension_term_years": 10,
            "src.s1.gross_wage": "25000",
            "src.s1.wage_tax": "2500",
            "src.s1.tax_class": "4",
            "src.s1.service_pension_gross": "25000",
            "src.s1.service_pension_start_year": 2016,
            "src.s1.service_pension_base": "24000",
        },
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("41572")
    assert result.values["taxable_income"] == Euro("41020")
    assert result.values["assessed_income_tax"] == Euro("3394")
    assert result.values["balance"].income_tax == Euro("894")


def test_family_active_civil_servant_with_basic_pension_and_riester() -> None:
    # Wages 60,000 - lump sum 1,230 = 58,770. Civil servant: pension cap 30,826 - 18.6 % of 60,000 (11,160) =
    # 19,666; Basisrente 10,000 counts in full. Other provisions: Beihilfe cap 1,900; 1,500 basic health + 800
    # other insurance = 2,300 -> 1,900. Special expenses 10,000 + 1,900 + lump sum 36 = 11,936.
    # Riester: prior-year income 56,000 -> minimum 2,100 - 175 = 1,925, paid 1,925 -> allowance 175; claim
    # 1,925 + 175 = 2,100. Income without it 46,834 (tariff 9,453); with it 44,734 (tariff 8,747): saving 706
    # > 175, so the deduction applies. Assessed tax 8,747 + 175 = 8,922; withheld 8,000 -> balance 922.
    assessment = build(
        sources=(("s1", "a"),),
        facts={
            "tp.a.birth_date": "1985-05-05",
            "tp.a.church_member": False,
            "tp.a.civil_servant": True,
            "tp.a.basic_pension_contributions": "10000",
            "tp.a.private_basic_health": "1500",
            "tp.a.other_insurance": "800",
            "tp.a.riester_status": "direct",
            "tp.a.riester_contributions": "1925",
            "tp.a.riester_prior_year_income": "56000",
            "src.s1.gross_wage": "60000",
            "src.s1.wage_tax": "8000",
            "src.s1.tax_class": "1",
        },
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["special_expenses"] == Euro("11936")
    assert result.values["taxable_income"] == Euro("44734")
    assert result.values["assessed_income_tax"] == Euro("8922")
    assert result.values["balance"].income_tax == Euro("922")


def test_family_pensioner_2025() -> None:
    # Statutory pension started 2025 (83.5 %): 12,000 x 83.5 % = 10,020 - 102 = 9,918; special-
    # expenses lump sum
    # 36 -> taxable 9,882, below the basic allowance of 2025: no tax.
    assessment = person(
        year=2025,
        other_sources=(("p1", "a", "pension"),),
        facts={
            "src.p1.pension_kind": "statutory",
            "src.p1.pension_annual": "12000",
            "src.p1.pension_start_year": 2025,
        },
        birth="1960-01-01",
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("9882")
    assert result.values["assessed_income_tax"] == Euro("0")
