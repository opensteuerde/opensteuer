"""Pension, basic health and other provisions (§ 10 EStG)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build, euro, salaried, value

D = Decimal


def _joint(facts: dict, sources=(("s1", "a"), ("s2", "b"))):
    return build(filing="joint", taxpayers=("a", "b"), sources=sources, facts=facts)


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (
            {"src.s1.pension_employee": "4000", "src.s1.pension_employer": "4000"},
            "4000",
        ),  # 8000 paid - 4000 free
        ({}, "0"),  # nothing paid
        ({"tp.a.basic_pension_contributions": "10000"}, "10000"),  # only basic pension, below the cap
        (
            {
                "tp.a.basic_pension_contributions": "40000",
                "src.s1.pension_employee": "5000",
                "src.s1.pension_employer": "5000",
            },
            "25826",  # 50000 paid, cap 30826, minus employer share 5000
        ),
        ({"tp.a.basic_pension_contributions": "30826"}, "30826"),  # exactly at the cap
        ({"tp.a.basic_pension_contributions": "30827"}, "30826"),  # one euro above the cap
    ],
)
def test_pension_provisions_single(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "pension_provisions") == D(expected)


def test_pension_provisions_joint_cap_is_doubled() -> None:
    facts = {
        "tp.a.basic_pension_contributions": "40000",
        "tp.b.basic_pension_contributions": "40000",
        "src.s1.gross_wage": "1",
        "src.s2.gross_wage": "1",
    }
    assert euro(_joint(facts), "pension_provisions") == D(61652)  # 80000 paid, cap 2 * 30826 = 61652


def test_pension_provisions_joint_adds_both_taxpayers() -> None:
    facts = {
        "src.s1.pension_employee": "4000",
        "src.s1.pension_employer": "4000",
        "src.s2.pension_employee": "1000",
        "src.s2.pension_employer": "1000",
    }
    assert euro(_joint(facts), "pension_provisions") == D(5000)  # 10000 paid - 5000 employer shares


def test_pension_provisions_civil_servant_cap_is_cut_by_the_fictitious_contribution() -> None:
    # § 10 Abs. 3 Satz 3: cap 30,826 - 18.6 % of the wages 50,000 (9,300) = 21,526; Basisrente 25,000
    # is capped.
    facts = {"tp.a.civil_servant": True, "tp.a.basic_pension_contributions": "25000"}
    assert euro(salaried(50000, facts=facts), "pension_provisions") == D(21526)
    # Below the cap everything counts.
    facts = {"tp.a.civil_servant": True, "tp.a.basic_pension_contributions": "10000"}
    assert euro(salaried(50000, facts=facts), "pension_provisions") == D(10000)


def test_pension_provisions_civil_servant_wages_count_up_to_the_assessment_ceiling() -> None:
    # Wages 120,000 count only up to 101,400: 101,400 x 18.6 % = 18,860.40; cap 30,826 - 18,860.40 =
    # 11,965.60.
    facts = {"tp.a.civil_servant": True, "tp.a.basic_pension_contributions": "20000"}
    assert euro(salaried(120000, facts=facts), "pension_provisions") == D("11965.60")


def test_pension_provisions_joint_civil_servant_and_employee() -> None:
    # Joint cap 61,652 - 9,300 = 52,352. Paid: Basisrente 10,000 + employee 4,000 + employer 4,000 = 18,000
    # (below the cap) minus the employer share 4,000.
    facts = {
        "tp.a.civil_servant": True,
        "tp.a.basic_pension_contributions": "10000",
        "src.s2.pension_employee": "4000",
        "src.s2.pension_employer": "4000",
        "src.s1.gross_wage": "50000",
        "src.s2.gross_wage": "60000",
    }
    assert euro(_joint(facts), "pension_provisions") == D(14000)


def test_pension_recipient_who_is_no_civil_servant_is_not_cut() -> None:
    facts = {"tp.a.basic_pension_contributions": "25000"}
    assert euro(salaried(50000, facts=facts), "pension_provisions") == D(25000)


def test_other_provisions_civil_servant_has_the_reduced_cap_without_a_fact() -> None:
    facts = {"tp.a.private_basic_health": "1500", "tp.a.other_insurance": "1000"}
    civil = salaried(50000, health_support=False, facts={**facts, "tp.a.civil_servant": True})
    assert euro(civil, "other_provisions") == D(1900)  # Beihilfe: cap 1,900
    other = salaried(50000, health_support=False, facts={**facts, "tp.a.health_cost_support": False})
    assert euro(other, "other_provisions") == D(2500)  # no subsidy: cap 2,800 not reached


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (
            {"src.s1.health_employee": "3000", "src.s1.health_sick_pay": True, "src.s1.care_employee": "600"},
            "3480",
        ),
        # 3000 - 4 % (120) = 2880, + 600 care
        (
            {
                "src.s1.health_employee": "3000",
                "src.s1.health_sick_pay": False,
                "src.s1.care_employee": "600",
            },
            "3600",
        ),
        # no sick pay: 3000 + 600
        ({"src.s1.health_employee": "3333.33", "src.s1.health_sick_pay": True}, "3200.33"),
        # reduction 133.3332 rounded down to a full euro (133): 3333.33 - 133
        ({"tp.a.private_basic_health": "5000", "tp.a.health_refunds": "1000"}, "4000"),  # 5000 - 1000
        ({}, "0"),  # nothing
    ],
)
def test_basic_health_provisions(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "basic_health_provisions", "a") == D(expected)


def test_sick_pay_flag_is_required_with_health_contributions() -> None:
    result = value(salaried(50000, facts={"src.s1.health_employee": "3000"}), "basic_health_provisions", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("src.s1.health_sick_pay",)


def test_refunds_above_contributions_leave_an_excess() -> None:
    # 100 - 200 = -100: offset within Nr. 3 and added to the income (§ 10 Abs. 4b EStG)
    assessment = salaried(50000, facts={"tp.a.private_basic_health": "100", "tp.a.health_refunds": "200"})
    assert euro(assessment, "basic_health_provisions", "a") == D(-100)
    assert euro(assessment, "excess_health_refund") == D(100)


_EMPLOYEE_HEALTH = {"src.s1.health_sick_pay": False}


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (
            {
                **_EMPLOYEE_HEALTH,
                "src.s1.health_employee": "2000",
                "src.s1.care_employee": "400",
                "src.s1.unemployment_employee": "300",
                "tp.a.other_insurance": "500",
            },
            "2400",  # basic 2400 is above the cap 1900: deducted in full, nothing else
        ),
        (
            {
                **_EMPLOYEE_HEALTH,
                "src.s1.health_employee": "800",
                "src.s1.care_employee": "200",
                "src.s1.unemployment_employee": "300",
                "tp.a.other_insurance": "400",
            },
            "1700",  # basic 1000 + other 700 (cap room 900)
        ),
        (
            {**_EMPLOYEE_HEALTH, "src.s1.health_employee": "1000", "tp.a.other_insurance": "1500"},
            "1900",  # 1000 + 1500 = 2500 capped at 1900
        ),
        (
            {**_EMPLOYEE_HEALTH, "src.s1.health_employee": "1900", "tp.a.other_insurance": "1"},
            "1900",  # basic exactly at the cap: Nr. 3a gets no room
        ),
        ({}, "0"),
    ],
)
def test_other_provisions_employee(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "other_provisions") == D(expected)


def test_other_provisions_without_employment_uses_full_cap() -> None:
    assessment = build(
        facts={
            "tp.a.private_basic_health": "1000",
            "tp.a.other_insurance": "2000",
            "tp.a.health_cost_support": False,
        }
    )
    assert euro(assessment, "other_provisions") == D(2800)  # 1000 + 2000 = 3000 capped at 2800


def test_other_provisions_joint_adds_the_caps() -> None:
    facts = {
        "src.s1.health_employee": "500",
        "src.s1.health_sick_pay": False,
        "tp.b.other_insurance": "5000",
        "tp.b.health_cost_support": False,
        "src.s1.gross_wage": "1",
    }
    assessment = build(filing="joint", taxpayers=("a", "b"), sources=(("s1", "a"),), facts=facts)
    assert euro(assessment, "other_provisions") == D(4700)  # cap 1900 + 2800 = 4700; 500 + min(4200, 5000)


def test_other_provisions_cap_needs_health_cost_support_fact() -> None:
    assessment = build(facts={"tp.a.other_insurance": "100"})
    result = value(assessment, "other_provisions")
    assert result.status.label == "incomplete"
    assert "tp.a.health_cost_support" in result.missing  # an employer alone does not decide the cap


def test_other_provisions_cap_is_derived_from_statutory_health_contributions() -> None:
    facts = {
        "src.s1.health_employee": "100",
        "src.s1.health_sick_pay": False,
        "tp.a.other_insurance": "3000",
        "src.s1.gross_wage": "50000",
    }
    assessment = build(sources=(("s1", "a"),), facts=facts, health_support=False)
    assert euro(assessment, "other_provisions") == D(1900)  # contributions on the statement: reduced cap 1900


def test_other_provisions_explicit_fact_overrides_derivation() -> None:
    facts = {
        "src.s1.health_employee": "100",
        "src.s1.health_sick_pay": False,
        "tp.a.other_insurance": "3000",
        "tp.a.health_cost_support": False,
        "src.s1.gross_wage": "50000",
    }
    assessment = build(sources=(("s1", "a"),), facts=facts)
    assert euro(assessment, "other_provisions") == D(2800)  # no support: full cap 2800 despite statement


def test_sick_pay_reduction_is_rounded_down_to_full_euro() -> None:
    # 4 % of 2,999.99 = 119.9996 -> 119 (not 119.99): 2,999.99 - 119 = 2,880.99
    a = salaried(50000, facts={"src.s1.health_employee": "2999.99", "src.s1.health_sick_pay": True})
    assert euro(a, "basic_health_provisions", "a") == D("2880.99")
