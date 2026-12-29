"""Insurance paid outside the wage certificate: own statutory and foreign insurance, children, prepayments,
occupational schemes, reductions of the caps. All expected values are computed by hand in the comments."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest
from builders import build, child_facts, euro, link_fact, salaried, status, value


def _refused(assessment: Any, node: str, entity: str | None = None) -> str:
    result = value(assessment, node, entity)
    assert result.refusal is not None
    return result.refusal.code


@pytest.mark.parametrize("year", [2025, 2026])
@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        # Pensioner: no claim to sick pay, nothing is cut: 1,846.80 + 777.60
        (
            {
                "statutory_health_paid": "1846.80",
                "statutory_sick_pay": "none",
                "statutory_care_paid": "777.60",
            },
            "2624.40",
        ),
        # Claim to sick pay for all of it: 8,000 - 320 + 1,900
        (
            {"statutory_health_paid": "8000", "statutory_sick_pay": "all", "statutory_care_paid": "1900"},
            "9580",
        ),
        # For 3,000 of 8,000: 8,000 - 120
        (
            {
                "statutory_health_paid": "8000",
                "statutory_sick_pay": "part",
                "statutory_health_with_sick_pay": "3000",
            },
            "7880",
        ),
        # The subsidy lowers the base of the 4 %: 5,000 - 2,000 = 3,000, - 120 = 2,880
        ({"statutory_health_paid": "5000", "statutory_sick_pay": "all", "statutory_subsidy": "2000"}, "2880"),
        # The refund as well, here with sick pay for 500 of 600:
        # 5,000 + 1,000 - 600 = 5,400; 4 % of 5,000 - 500 = 4,500 is 180; 5,220
        (
            {
                "statutory_health_paid": "5000",
                "statutory_sick_pay": "all",
                "statutory_care_paid": "1000",
                "statutory_refunds": "600",
                "statutory_refunds_with_sick_pay": "500",
            },
            "5220",
        ),
        # A subsidy above the contributions leaves nothing, it is no refund
        ({"statutory_health_paid": "500", "statutory_sick_pay": "none", "statutory_subsidy": "800"}, "0"),
        # Private insurance with a subsidy of a third party: 4,500 - 3,000 (BMF 24.05.2017, Rz. 116)
        ({"private_basic_health": "4500", "private_subsidy": "3000"}, "1500"),
    ],
)
def test_own_contributions(year: int, facts: dict[str, str], expected: str) -> None:
    a = build(year=year, facts={f"tp.a.{key}": val for key, val in facts.items()})
    assert euro(a, "basic_health_provisions", "a") == D(expected)


def test_own_statutory_insurance_asks_for_sick_pay_and_checks_the_parts() -> None:
    a = build(facts={"tp.a.statutory_health_paid": "100"})
    assert "tp.a.statutory_sick_pay" in value(a, "basic_health_provisions", "a").missing
    facts = {
        "tp.a.statutory_health_paid": "100",
        "tp.a.statutory_sick_pay": "part",
        "tp.a.statutory_health_with_sick_pay": "101",
    }
    assert _refused(build(facts=facts), "basic_health_provisions", "a") == "insurance_part_too_high"


def test_employer_subsidies_of_the_wage_certificate() -> None:
    # Voluntarily insured in the statutory scheme: number 25 shows 10,000, 24 a 5,000; 26 shows 2,000, 24 c
    # 900.
    # 5,000 - 4 % (200) = 4,800; 2,000 - 900 = 1,100
    facts = {
        "src.s1.health_employee": "10000",
        "src.s1.care_employee": "2000",
        "src.s1.health_sick_pay": True,
        "src.s1.employer_subsidy": True,
        "src.s1.employer_subsidy_statutory": "5000",
        "src.s1.employer_subsidy_care": "900",
    }
    assert euro(salaried(90000, facts=facts), "basic_health_provisions", "a") == D(5900)
    # Private: 6,000 - 3,000 - 400 = 2,600. The subsidy sets the cap to 1,900 whatever the answer says.
    facts = {
        "tp.a.private_basic_health": "6000",
        "src.s1.employer_subsidy": True,
        "src.s1.employer_subsidy_private": "3000",
        "src.s1.employer_subsidy_care": "400",
        "tp.a.health_cost_support": False,
    }
    assert euro(salaried(90000, facts=facts), "basic_health_provisions", "a") == D(2600)
    facts = {**facts, "tp.a.private_basic_health": "4400", "tp.a.other_insurance": "5000"}
    assert euro(salaried(90000, facts=facts), "other_provisions") == D(1900)


def test_refund_of_an_employee_lowers_the_base_of_the_sick_pay_reduction() -> None:
    # 3,000 - 500 = 2,500, - 4 % (100) = 2,400
    facts = {"src.s1.health_employee": "3000", "src.s1.health_sick_pay": True, "tp.a.health_refunds": "500"}
    assert euro(salaried(50000, facts=facts), "basic_health_provisions", "a") == D(2400)


def test_share_for_sick_pay_counts_as_further_insurance() -> None:
    # 1,500 - 60 = 1,440 basic; the 60 belong to Nr. 3a (Rz. 121): 1,440 + 60 + 100 = 1,600, cap 1,900
    facts = {"src.s1.health_employee": "1500", "src.s1.health_sick_pay": True, "tp.a.other_insurance": "100"}
    assert euro(salaried(50000, facts=facts), "other_provisions") == D(1600)


def test_excess_refund_is_added_to_the_income() -> None:
    # BMF 24.05.2017, Rz. 204: basic insurance 1,200 paid and 1,600 refunded, care 300: 100 are added.
    facts = {
        "tp.a.statutory_health_paid": "1200",
        "tp.a.statutory_sick_pay": "none",
        "tp.a.statutory_care_paid": "300",
        "tp.a.statutory_refunds": "1600",
        "tp.a.health_cost_support": True,
    }
    a = salaried(50000, facts=facts)
    assert euro(a, "excess_health_refund") == D(100)
    assert euro(a, "other_provisions") == D(0)
    # 50,000 - 1,230 = 48,770 total income; - 36 lump sum + 100
    assert euro(a, "total_income") == D(48770)
    assert euro(a, "income") == D(48834)


def test_excess_refund_is_offset_between_spouses() -> None:
    # a: 100 - 400 = -300; b: 1,000; together 700
    a = build(
        filing="joint",
        taxpayers=("a", "b"),
        facts={
            "tp.a.private_basic_health": "100",
            "tp.a.health_refunds": "400",
            "tp.b.private_basic_health": "1000",
            "tp.a.health_cost_support": False,
            "tp.b.health_cost_support": False,
        },
    )
    assert euro(a, "excess_health_refund") == D(0)
    assert euro(a, "other_provisions") == D(700)


def _prepaid(**extra: str) -> dict[str, Any]:
    return {f"tp.a.insurance_{key}": val for key, val in extra.items()} | {"tp.a.insurance_prepaid": True}


def test_prepayments_count_up_to_three_annual_contributions() -> None:
    # 4,000 for the year and 14,000 for later years: limit 3 x 4,000 = 12,000, so 2,000 count later: 16,000
    facts = {"tp.a.private_basic_health": "18000", **_prepaid(prepaid_health="14000", annual_health="4000")}
    assert euro(build(facts=facts), "basic_health_provisions", "a") == D(16000)
    # Health and care are compared separately: health 11,000 <= 12,000; care 900 - 3 x 200 = 300
    # 4,000 + 11,000 + 200 + 900 = 16,100, - 300
    facts = {
        "tp.a.private_basic_health": "16100",
        **_prepaid(prepaid_health="11000", annual_health="4000", prepaid_care="900", annual_care="200"),
    }
    assert euro(build(facts=facts), "basic_health_provisions", "a") == D(15800)
    # Statutory insurance with sick pay: 10,000 - 1,000 = 9,000, - 360 (limit 3 x 2,000 = 6,000 of 7,000)
    facts = {
        "tp.a.statutory_health_paid": "10000",
        "tp.a.statutory_sick_pay": "all",
        **_prepaid(prepaid_health="7000", annual_health="2000"),
    }
    assert euro(build(facts=facts), "basic_health_provisions", "a") == D(8640)
    facts = {"tp.a.private_basic_health": "10", **_prepaid(prepaid_health="100", annual_health="10")}
    assert _refused(build(facts=facts), "basic_health_provisions", "a") == "prepayment_too_high"


_FOREIGN = {
    "tp.a.foreign_insurer": "social",
    "tp.a.foreign_insurance_tax_free": "no",
    "tp.a.foreign_health": "3000",
    "tp.a.foreign_health_without_sick_pay": "1000",
    "tp.a.foreign_care": "400",
    "tp.a.foreign_refunds": "300",
    "tp.a.foreign_refunds_without_sick_pay": "100",
    "tp.a.foreign_extra": "250",
}


def test_foreign_insurance() -> None:
    # 3,000 + 400 - 300 = 3,100; with sick pay 2,000 - 200 = 1,800, 4 % = 72: 3,028
    assert euro(build(facts=_FOREIGN), "foreign_health_provisions", "a") == D(3028)
    # Small amounts: 1,000 - 40 = 960; further 250 + 40 = 290; 1,250 in all
    facts = {
        **_FOREIGN,
        "tp.a.foreign_health": "1000",
        "tp.a.foreign_health_without_sick_pay": "0",
        "tp.a.foreign_care": "0",
        "tp.a.foreign_refunds": "0",
        "tp.a.health_cost_support": False,
    }
    assert euro(build(facts=facts), "other_provisions") == D(1250)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"foreign_insurer": "private_eu", "foreign_insurance_tax_free": "eu"}, "3028"),
        ({"foreign_insurer": "other"}, "0"),  # insurer outside EU and EEA without a German licence
        ({"foreign_insurance_tax_free": "other"}, "0"),  # tied to tax-free income
    ],
)
def test_foreign_insurance_by_insurer_and_income(change: dict[str, str], expected: str) -> None:
    facts = {**_FOREIGN, **{f"tp.a.{key}": val for key, val in change.items()}}
    assert euro(build(facts=facts), "foreign_health_provisions", "a") == D(expected)


@pytest.mark.parametrize(
    ("key", "answer", "code"),
    [
        ("foreign_insurer", "global", "foreign_global_contribution"),
        ("foreign_insurance_tax_free", "partly", "contributions_partly_tax_free"),
    ],
)
def test_foreign_insurance_refusals(key: str, answer: str, code: str) -> None:
    a = build(facts={**_FOREIGN, f"tp.a.{key}": answer})
    assert _refused(a, "foreign_health_provisions", "a") == code


def _child(benefit_months: int = 12, **extra: str) -> Any:
    facts = {
        "tp.a.health_cost_support": False,
        **child_facts("k", "2015-05-05", **extra),
        **link_fact("k", "a"),
    }
    facts["child.k.child_benefit_months"] = benefit_months
    birth = "2015-05-05" if benefit_months else "1985-05-05"
    facts["child.k.birth_date"] = birth
    return build(children=("k",), links=(("k", "a", "own"),), facts=facts)


_POLICY = {"insurance_health": "1500", "insurance_care": "200", "insurance_refunds": "100"}
_CHILDS = {
    "own_insurance_health": "1200",
    "own_insurance_sick_pay": "500",
    "own_insurance_care": "350",
    "own_insurance_refunds": "100",
    "own_insurance_refunds_sick_pay": "0",
    "own_insurance_subsidy": "150",
}


@pytest.mark.parametrize(
    ("facts", "months", "expected"),
    [
        ({"insurance_policy": "mine", **_POLICY}, 12, "1600"),  # 1,500 + 200 - 100
        (
            {"insurance_policy": "mine", **_POLICY},
            0,
            "1600",
        ),  # own contract: no claim to child benefit needed
        ({"insurance_policy": "other_parent", **_POLICY}, 12, "1600"),  # Nr. 3 Satz 3
        ({"insurance_policy": "other_parent", **_POLICY}, 0, "0"),
        # 1,200 + 350 - 150 - 100 = 1,300; sick pay for 500 (the subsidy fits into the other 700): 20
        ({"insurance_policy": "own", **_CHILDS}, 12, "1280"),
        ({"insurance_policy": "own", **_CHILDS}, 0, "0"),
        ({"insurance_policy": "mixed", **_POLICY, **_CHILDS}, 12, "2880"),  # 1,600 + 1,280
        # Foreign insurer: 1,000, sick pay for 250: - 10
        (
            {
                "insurance_policy": "foreign",
                "foreign_insurance_health": "1000",
                "foreign_insurance_sick_pay": "250",
            },
            12,
            "990",
        ),
        ({}, 12, "0"),
    ],
)
def test_insurance_of_a_child(facts: dict[str, str], months: int, expected: str) -> None:
    assert euro(_child(months, **facts), "dependants_health_provisions") == D(expected)


def test_additional_cover_only_in_the_own_policy() -> None:
    # 1,600 + 300 = 1,900 below the cap of 2,800; in the policy of the other parent only the 1,600
    extra = {**_POLICY, "insurance_extra": "300"}
    assert euro(_child(insurance_policy="mine", **extra), "other_provisions") == D(1900)
    assert euro(_child(insurance_policy="other_parent", **extra), "other_provisions") == D(1600)


def test_other_persons_in_the_own_policy() -> None:
    # 2,000 + 250 - 50 = 2,200; + 90 additional cover
    facts = {
        "hh.others_health": "2000",
        "hh.others_care": "250",
        "hh.others_refunds": "50",
        "hh.others_extra": "90",
        "tp.a.health_cost_support": False,
    }
    a = build(facts=facts)
    assert euro(a, "dependants_health_provisions") == D(2200)
    assert euro(a, "other_provisions") == D(2290)


def test_further_insurance_with_contracts_from_before_2005() -> None:
    # 100 + 40 + 60 + 300 + 50 = 550; endowment 1,000 x 88 % = 880; pension insurance 200: 1,630
    facts = {
        "tp.a.other_insurance": "100",
        "tp.a.extra_statutory_health": "40",
        "tp.a.extra_private_health": "60",
        "tp.a.disability_insurance": "300",
        "tp.a.private_unemployment_insurance": "50",
        "tp.a.old_life_insurance": True,
        "tp.a.old_endowment_insurance": "1000",
        "tp.a.old_pension_insurance": "200",
    }
    assert euro(build(facts=facts), "further_insurance", "a") == D(1630)


@pytest.mark.parametrize(("year", "cap"), [(2025, "29344"), (2026, "30826")])
def test_occupational_scheme_voluntary_contributions_and_refunds(year: int, cap: str) -> None:
    # 12,000 + 3,000 - 500
    facts = {
        "tp.a.occupational_scheme": "12000",
        "tp.a.voluntary_pension_contributions": "3000",
        "tp.a.pension_refunds": "500",
    }
    assert euro(build(year=year, facts=facts), "pension_provisions") == D(14500)
    assert euro(
        build(year=year, facts={**facts, "tp.a.occupational_scheme": "40000"}), "pension_provisions"
    ) == D(cap)
    # More refunded than paid: nothing to deduct
    assert euro(
        build(year=year, facts={**facts, "tp.a.pension_refunds": "16000"}), "pension_provisions"
    ) == D(0)


def test_cap_of_a_managing_shareholder() -> None:
    # 30,826 - 18.6 % of 80,000 (14,880) = 15,946
    facts = {"tp.a.basic_pension_contributions": "25000", "tp.a.pension_exempt": "managing"}
    assert "tp.a.pension_from_job" in value(salaried(80000, facts=facts), "pension_provisions").missing
    promised = {**facts, "tp.a.pension_from_job": True}
    assert euro(salaried(80000, facts=promised), "pension_provisions") == D(15946)
    # 10,000 of the wages come without current work: 18.6 % of 70,000 = 13,020; 17,806
    a = salaried(80000, facts={**promised, "tp.a.inactive_wages": "10000"})
    assert euro(a, "pension_provisions") == D(17806)
    # Without a promised pension nothing is cut
    a = salaried(80000, facts={**facts, "tp.a.pension_from_job": False})
    assert euro(a, "pension_provisions") == D(25000)


def test_cap_with_a_second_employer_uses_the_wages_of_the_exempt_job() -> None:
    # 30,826 - 18.6 % of 50,000 (9,300) = 21,526
    facts = {
        "tp.a.civil_servant": True,
        "tp.a.basic_pension_contributions": "25000",
        "src.s1.gross_wage": "50000",
        "src.s2.gross_wage": "6000",
    }
    sources = (("s1", "a"), ("s2", "a"))
    a = build(sources=sources, facts=facts)
    assert "tp.a.pension_exempt_wages" in value(a, "pension_provisions").missing
    a = build(sources=sources, facts={**facts, "tp.a.pension_exempt_wages": "50000"})
    assert euro(a, "pension_provisions") == D(21526)


def test_maintenance_cap_rises_by_the_insurance_of_the_recipient() -> None:
    # Insurance 3,000, of it 2,500 with sick pay: 2,900; cap 13,805 + 2,900 = 16,705
    facts = {
        "tp.a.maintenance_paid": "18000",
        "tp.a.maintenance_insurance": "3000",
        "tp.a.maintenance_insurance_sick_pay": "2500",
    }
    assert euro(build(facts=facts), "maintenance_deduction") == D(16705)
    # Second recipient with a cap of its own: 14,000 -> 13,805
    facts |= {"tp.a.maintenance_second_recipient": True, "tp.a.maintenance_second_paid": "14000"}
    assert euro(build(facts=facts), "maintenance_deduction") == D(30510)
    facts = {"tp.a.maintenance_paid": "100", "tp.a.maintenance_insurance": "200"}
    assert _refused(build(facts=facts), "maintenance_deduction") == "insurance_part_too_high"


def test_negative_amounts_are_refused() -> None:
    assert status(build(facts={"tp.a.occupational_scheme": "-1"}), "pension_provisions") == "unsupported"
