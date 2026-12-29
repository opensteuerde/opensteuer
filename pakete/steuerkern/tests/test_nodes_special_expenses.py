"""Childcare, school fees, church tax, donations, maintenance, lump sum and the total."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build, child_facts, euro, link_fact, salaried, status

D = Decimal


def _childcare(birth: str, costs: str, *, joint: bool = False, both: bool = False, **extra: object):
    facts = {**child_facts("k1", birth, childcare_costs=costs, **extra), **link_fact("k1", "a")}
    if both:
        facts.update(link_fact("k1", "a", costs_borne_by_both=True))
    if joint:
        return build(
            filing="joint", taxpayers=("a", "b"), children=("k1",), links=(("k1", "a", "own"),), facts=facts
        )
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_childcare("2020-01-01", "3000"), "2400"),  # 80 % of 3000
        (_childcare("2020-01-01", "7000"), "4800"),  # 80 % = 5600, capped at 4800
        (_childcare("2020-01-01", "6000"), "4800"),  # 80 % = 4800, exactly at the cap
        (_childcare("2020-01-01", "7000", both=True), "2400"),  # both parents bore costs: half cap 2400
        (_childcare("2020-01-01", "2000", both=True), "1600"),  # 80 % = 1600 below half cap
        (
            _childcare("2020-01-01", "7000", joint=True, both=True),
            "4800",
        ),  # joint: full cap, who paid is irrelevant
        (_childcare("2026-04-01", "1000"), "800"),  # born in 2026: counts
        (_childcare("2013-01-01", "1000"), "800"),  # turns 14 on 1.1.2027: under 14 all of 2026
        (_childcare("2012-01-01", "1000"), "0"),  # turned 14 on 1.1.2026: no deduction
        (_childcare("2020-01-01", "0"), "0"),  # no costs
    ],
)
def test_childcare_expenses(assessment, expected: str) -> None:
    assert euro(assessment, "childcare_expenses") == D(expected)


def test_childcare_two_children_each_with_own_cap() -> None:
    facts = {
        **child_facts("k1", "2018-01-01", childcare_costs="7000"),
        **child_facts("k2", "2021-01-01", childcare_costs="1000"),
        **link_fact("k1", "a"),
        **link_fact("k2", "a"),
    }
    assessment = build(children=("k1", "k2"), links=(("k1", "a", "own"), ("k2", "a", "own")), facts=facts)
    assert euro(assessment, "childcare_expenses") == D(5600)  # 4800 (capped) + 800


def test_childcare_unlinked_child_is_ignored() -> None:
    assessment = build(children=("k1",), facts=child_facts("k1", "2020-01-01", childcare_costs="3000"))
    assert euro(assessment, "childcare_expenses") == D(0)


def _fees(fees: str, birth: str = "2015-01-01", both: bool = False):
    facts = {**child_facts("k1", birth, school_fees=fees), **link_fact("k1", "a", costs_borne_by_both=both)}
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_fees("10000"), "3000"),  # 30 % of 10000
        (_fees("20000"), "5000"),  # 30 % = 6000, capped at 5000
        (_fees("20000", both=True), "2500"),  # both parents: half cap
        (_fees("10000", birth="2004-01-01"), "0"),  # adult child without allowance claim: child_months 0
        (_fees("0"), "0"),
    ],
)
def test_school_fees(assessment, expected: str) -> None:
    assert euro(assessment, "school_fees") == D(expected)


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (
            {
                "src.s1.church_tax_withheld": "1500",
                "hh.church_tax_paid_other": "200",
                "hh.church_tax_refunded": "100",
            },
            "1600",
        ),  # 1500 + 200 - 100
        ({}, "0"),
        ({"src.s1.church_tax_withheld": "1500"}, "1500"),
    ],
)
def test_church_tax_special_expense(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "church_tax_special_expense") == D(expected)


def test_church_tax_joint_adds_both_certificates() -> None:
    facts = {"src.s1.church_tax_withheld": "800", "src.s2.church_tax_withheld": "700"}
    assessment = build(filing="joint", taxpayers=("a", "b"), sources=(("s1", "a"), ("s2", "b")), facts=facts)
    assert euro(assessment, "church_tax_special_expense") == D(1500)  # 800 + 700


def test_church_tax_refund_above_payments_is_unsupported() -> None:
    assessment = salaried(50000, facts={"hh.church_tax_refunded": "10"})
    assert status(assessment, "church_tax_special_expense") == "unsupported"


@pytest.mark.parametrize(
    ("wages", "facts", "expected"),
    [
        (50000, {"hh.donations": "5000"}, "5000"),  # below 20 % of 48770 = 9754
        (50000, {"hh.donations": "9754"}, "9754"),  # exactly at the cap
        (50000, {}, "0"),  # none
        (
            50000,
            {"hh.party_donations": "1000"},
            "0",
        ),  # party donations are reduced under 34g, no special expense
    ],
)
def test_donations_deduction(wages: int, facts: dict, expected: str) -> None:
    assert euro(salaried(wages, facts=facts), "donations_deduction") == D(expected)


@pytest.mark.parametrize(
    ("paid", "expected"),
    [("20000", "13805"), ("5000", "5000"), ("13805", "13805"), ("0", "0")],  # capped at 13805 per payer
)
def test_maintenance_deduction(paid: str, expected: str) -> None:
    assert euro(salaried(50000, facts={"tp.a.maintenance_paid": paid}), "maintenance_deduction") == D(
        expected
    )


def test_maintenance_joint_caps_each_payer() -> None:
    facts = {"tp.a.maintenance_paid": "10000", "tp.b.maintenance_paid": "15000"}
    assessment = build(filing="joint", taxpayers=("a", "b"), facts=facts)
    assert euro(assessment, "maintenance_deduction") == D(23805)  # 10000 + min(15000, 13805)


@pytest.mark.parametrize(
    ("church", "expected"),
    [
        ("0", "36"),  # no expenses: lump sum 36
        ("35", "36"),  # 35 < 36
        ("36", "0"),  # 36 not lower than 36: single expenses are used
        ("100", "0"),  # higher expenses replace it
    ],
)
def test_special_expenses_lump_sum_single(church: str, expected: str) -> None:
    facts = {"src.s1.church_tax_withheld": church}
    assert euro(salaried(50000, facts=facts), "special_expenses_lump_sum") == D(expected)


@pytest.mark.parametrize(("church", "expected"), [("71.99", "72"), ("72", "0")])  # joint lump sum 2 * 36
def test_special_expenses_lump_sum_joint(church: str, expected: str) -> None:
    facts = {"src.s1.church_tax_withheld": church}
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        sources=(("s1", "a"),),
        facts={
            **facts,
            "src.s1.gross_wage": "1",
            "tp.a.birth_date": "1990-01-01",
            "tp.b.birth_date": "1990-01-01",
        },
    )
    assert euro(assessment, "special_expenses_lump_sum") == D(expected)


def test_special_expenses_sum_uses_single_expenses() -> None:
    facts = {
        "src.s1.pension_employee": "4000",
        "src.s1.pension_employer": "4000",
        "src.s1.health_employee": "2000",
        "src.s1.health_sick_pay": False,
        "src.s1.care_employee": "300",
        "src.s1.church_tax_withheld": "800",
    }
    # pension 8000 - 4000 = 4000; other: basic 2300 above cap 1900, deducted in full; church 800 above 36
    assert euro(salaried(50000, facts=facts), "special_expenses") == D(7100)  # 4000 + 2300 + 800


def test_special_expenses_sum_uses_lump_sum_when_expenses_are_low() -> None:
    assert euro(salaried(50000), "special_expenses") == D(36)  # no provisions, no expenses: lump sum


def test_special_expenses_sum_with_childcare_and_donations() -> None:
    facts = {
        **child_facts("k1", "2020-01-01", childcare_costs="3000"),
        **link_fact("k1", "a"),
        "hh.donations": "1000",
    }
    assessment = salaried(50000, facts=facts, children=("k1",), links=(("k1", "a", "own"),))
    assert euro(assessment, "special_expenses") == D(3400)  # childcare 2400 + donations 1000


@pytest.mark.parametrize(
    ("party", "expected"),
    [
        ("3300", "0"),  # exactly the § 34g basis (1,650 / 50 %): everything is reduced, nothing deducted
        ("5000", "1700"),  # 5,000 - 3,300
        ("10000", "3300"),  # excess 6,700 capped at 3,300 (§ 10b Abs. 2)
    ],
)
def test_party_donations_above_reduction_basis(party: str, expected: str) -> None:
    assessment = salaried(50000, facts={"hh.party_donations": party})
    assert euro(assessment, "donations_deduction") == Decimal(expected)


@pytest.mark.parametrize(
    ("party", "expected"),
    [
        ("6600", "0"),  # doubled basis
        ("8000", "1400"),  # 8,000 - 6,600
        ("20000", "6600"),  # excess 13,400 capped at the doubled 6,600
    ],
)
def test_party_donations_joint_doubles_basis_and_cap(party: str, expected: str) -> None:
    from builders import couple

    assessment = couple(40000, 40000, facts={"hh.party_donations": party})
    assert euro(assessment, "donations_deduction") == Decimal(expected)


def test_party_and_ordinary_donations_add_up() -> None:
    # Ordinary 1,000 (below 20 % of 48,770) + party excess 5,000 - 3,300 = 1,700 -> 2,700.
    assessment = salaried(50000, facts={"hh.donations": "1000", "hh.party_donations": "5000"})
    assert euro(assessment, "donations_deduction") == Decimal("2700")


def test_donations_above_the_limit_are_deducted_up_to_the_cap_and_carried_forward() -> None:
    # 20 % of 48,770 = 9,754 are deducted; 12,000 - 9,754 = 2,246 go into the carry-forward (E1c)
    assessment = salaried(50000, facts={"hh.donations": "12000"})
    assert euro(assessment, "donations_deduction") == Decimal("9754")
    assert euro(assessment, "donation_carryforward_closing", "a") == Decimal("2246")


def test_donations_without_income_are_carried_forward() -> None:
    # income 1,000 - 1,230 is below 0: nothing deductible, 500 are carried forward
    assessment = salaried(1000, facts={"hh.donations": "500"})
    assert euro(assessment, "donations_deduction") == Decimal("0")
    assert euro(assessment, "donation_carryforward_closing", "a") == Decimal("500")
