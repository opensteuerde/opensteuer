"""Synthetic households with insurance paid outside the wage certificate, end to end through `calculate`.

All persons are invented. The tax is computed by hand from § 32a Abs. 1 EStG (result cut to full euros).
2025: y = (X - 12,096) / 10,000: (932.30 y + 1,400) y; z = (X - 17,443) / 10,000: (176.64 z + 2,397) z +
1,015.13.
2026: z = (X - 17,799) / 10,000: (173.10 z + 2,397) z + 1,034.87.
"""

from __future__ import annotations

from builders import build, child_facts, euro, link_fact
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro


def test_pensioner_with_statutory_insurance() -> None:
    # Pension since 2020: 20 % of 17,400 = 3,480 stay free. 21,600 - 3,480 - 102 = 18,018.
    # Withheld from the pension: 1,846.80 health (no sick pay, not cut) and 777.60 care, 100 refunded:
    # 2,524.40.
    # The pension insurance pays its half: cap 1,900, already used up, so the liability insurance (300) is
    # lost.
    # 18,018 - 36 - 2,524.40 = 15,457.60 -> 15,457. y = 0.3361: (313.34603 + 1,400) x 0.3361 = 575.85 -> 575.
    result = calculate(
        build(
            year=2025,
            other_sources=(("p", "a", "pension"),),
            facts={
                "tp.a.birth_date": "1955-01-11",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": True,
                "tp.a.statutory_health_paid": "1846.80",
                "tp.a.statutory_sick_pay": "none",
                "tp.a.statutory_care_paid": "777.60",
                "tp.a.statutory_refunds": "100",
                "tp.a.other_insurance": "300",
                "src.p.pension_kind": "statutory",
                "src.p.pension_annual": "21600",
                "src.p.pension_start_year": 2020,
                "src.p.pension_reference_annual": "17400",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("15457")
    assert result.values["assessed_income_tax"] == Euro("575")


def test_self_employed_with_voluntary_insurance_and_occupational_scheme() -> None:
    # 2026: health 8,000 with sick pay: - 320 = 7,680; care 1,900: 9,580, above the cap of 2,800, so the
    # further 500 are lost. Occupational scheme 12,000, below the cap of 30,826.
    # 60,000 - 36 - 9,580 - 12,000 = 38,384. z = 2.0585: (356.32635 + 2,397) x 2.0585 = 5,667.72;
    # + 1,034.87 = 6,702.59 -> 6,702.
    result = calculate(
        build(
            other_sources=(("s", "a", "self_employed"),),
            facts={
                "tp.a.birth_date": "1980-02-02",
                "tp.a.church_member": False,
                "tp.a.health_cost_support": False,
                "src.s.profit": "60000",
                "tp.a.statutory_health_paid": "8000",
                "tp.a.statutory_sick_pay": "all",
                "tp.a.statutory_care_paid": "1900",
                "tp.a.occupational_scheme": "12000",
                "tp.a.other_insurance": "500",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("38384")
    assert result.values["assessed_income_tax"] == Euro("6702")


def test_privately_insured_employee_with_subsidy_spouse_and_child() -> None:
    # 2025. Employee: 6,000 - 3,000 (24 b) - 400 (24 c) = 2,600. Spouse 3,600. Child in his policy
    # 1,500 + 200 = 1,700. Together 7,900, above 1,900 + 2,800, so nothing else counts.
    # Pension: 7,440 + 7,440 - 7,440 = 7,440. 80,000 - 1,230 - 72 - 7,440 - 7,900 = 63,358.
    # Half 31,679: z = 1.4236: (251.46470 + 2,397) x 1.4236 + 1,015.13 = 4,785.48 -> 4,785, twice 9,570.
    # With the child allowance of 9,600: 53,758, half 26,879: z = 0.9436: (166.67750 + 2,397) x 0.9436
    # + 1,015.13 = 3,434.21 -> 6,868. It saves 2,702, less than the child benefit of 3,060.
    result = calculate(
        build(
            year=2025,
            filing="joint",
            taxpayers=("a", "b"),
            children=("k",),
            links=(("k", "a", "own"), ("k", "b", "own")),
            sources=(("s1", "a"),),
            facts={
                "tp.a.birth_date": "1985-03-03",
                "tp.b.birth_date": "1986-04-04",
                "tp.a.church_member": False,
                "tp.b.church_member": False,
                "src.s1.gross_wage": "80000",
                "src.s1.wage_tax": "10000",
                "src.s1.tax_class": "3",
                "src.s1.pension_employee": "7440",
                "src.s1.pension_employer": "7440",
                "src.s1.unemployment_employee": "1040",
                "src.s1.employer_subsidy": True,
                "src.s1.employer_subsidy_private": "3000",
                "src.s1.employer_subsidy_care": "400",
                "tp.a.private_basic_health": "6000",
                "tp.a.extra_private_health": "900",
                "tp.b.private_basic_health": "3600",
                "tp.b.health_cost_support": False,
                **child_facts("k", "2016-06-06"),
                **link_fact("k", "a"),
                **link_fact("k", "b"),
                "child.k.insurance_policy": "mine",
                "child.k.insurance_health": "1500",
                "child.k.insurance_care": "200",
                "child.k.insurance_extra": "120",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("63358")
    assert result.values["assessed_income_tax"] == Euro("9570")
    assert result.values["balance"].total == Euro("-430")


def test_divorced_couple_with_maintenance_including_insurance() -> None:
    # 2025. The payer: 18,000 with 3,000 insurance, of it 2,500 health with sick pay (- 100): cap
    # 13,805 + 2,900 = 16,705. 70,000 - 1,230 - 16,705 = 52,065 (above the lump sum of 36).
    # z = 3.4622: (611.56301 + 2,397) x 3.4622 = 10,416.24; + 1,015.13 = 11,431.37 -> 11,431.
    result = calculate(
        build(
            year=2025,
            sources=(("s1", "a"),),
            facts={
                "tp.a.birth_date": "1975-05-05",
                "tp.a.church_member": False,
                "src.s1.gross_wage": "70000",
                "src.s1.wage_tax": "0",
                "src.s1.tax_class": "1",
                "tp.a.maintenance_paid": "18000",
                "tp.a.maintenance_insurance": "3000",
                "tp.a.maintenance_insurance_sick_pay": "2500",
            },
        )
    )
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("52065")
    assert result.values["assessed_income_tax"] == Euro("11431")
    # The other side deducts the same contributions as its own (§ 10 Abs. 1 Nr. 3 Satz 4): 2,400 + 500
    recipient = build(
        year=2025,
        facts={
            "tp.a.statutory_health_paid": "2500",
            "tp.a.statutory_sick_pay": "all",
            "tp.a.statutory_care_paid": "500",
        },
    )
    assert euro(recipient, "basic_health_provisions", "a") == 2900
