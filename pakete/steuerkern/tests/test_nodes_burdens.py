"""Reasonable burden, illness, disability and care lump sums, training allowance (§ 33 to 33b EStG)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build, child_facts, euro, link_fact, salaried, status, value

D = Decimal
BIRTH = {"tp.a.birth_date": "1990-01-01", "tp.b.birth_date": "1990-01-01"}


def _income(total: str, *, facts: dict | None = None, **kwargs: object):
    """Single taxpayer with total income `total` (wages = total + 1230 lump sum)."""
    return salaried(D(total) + 1230, facts=facts, **kwargs)


def _kids(births: dict[str, str], *, joint: bool = False, total: str = "40000", facts: dict | None = None):
    merged = dict(facts or {})
    links = []
    for cid, birth in births.items():
        merged.update(child_facts(cid, birth))
        merged.update(link_fact(cid, "a"))
        links.append((cid, "a", "own"))
    wages = D(total) + 1230
    if joint:
        return build(
            filing="joint",
            taxpayers=("a", "b"),
            sources=(("s1", "a"),),
            children=tuple(births),
            links=tuple(links),
            facts={**BIRTH, "src.s1.gross_wage": str(wages), **merged},
        )
    return _income(total, facts=merged, children=tuple(births), links=tuple(links))


def test_children_for_reasonable_burden_counts_children_with_status() -> None:
    births = {"k1": "2015-01-01", "k2": "2004-01-01", "k3": "2026-06-01"}
    assert value(_kids(births), "children_for_reasonable_burden").value == 2  # k2 is adult without education


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        # BFH 19.01.2017 VI R 75/14 and the usual examples for single people without children:
        (_income("40000"), "2246.60"),  # 5 % of 15340 = 767.00, 6 % of 24660 = 1479.60
        (_income("45000"), "2546.60"),  # 767.00 + 6 % of 29660 = 1779.60
        (_income("15340"), "767.00"),  # exactly the first threshold: 5 % of 15340
        (_income("15340.10"), "767.00"),  # 6 % of 0.10 = 0.006 is rounded down
        (_income("15341"), "767.06"),  # 767.00 + 6 % of 1
        (_income("51130"), "2914.40"),  # second threshold: 767.00 + 6 % of 35790 = 2147.40
        (_income("0"), "0"),
        (_income("-500", facts={"src.s1.other_work_expenses": "2000"}), "0"),  # negative income: no burden
    ],
)
def test_reasonable_burden_single_no_children(assessment, expected: str) -> None:
    assert euro(assessment, "reasonable_burden") == D(expected)


def test_reasonable_burden_bfh_example_couple_with_children() -> None:
    """BFH 19.01.2017 VI R 75/14: couple, one or two children, total income 51,835 EUR: 1,408.70 EUR."""
    assessment = _kids({"k1": "2015-01-01"}, joint=True, total="51835")
    # 2 % of 15340 = 306.80; 3 % of 35790 = 1073.70; 4 % of 705 = 28.20
    assert euro(assessment, "reasonable_burden") == D("1408.70")


def test_reasonable_burden_joint_without_children_uses_splitting_row() -> None:
    assessment = _kids({}, joint=True, total="60000")
    # 4 % of 15340 = 613.60; 5 % of 35790 = 1789.50; 6 % of 8870 = 532.20
    assert euro(assessment, "reasonable_burden") == D("2935.30")


def test_reasonable_burden_three_children() -> None:
    births = {"k1": "2010-01-01", "k2": "2012-01-01", "k3": "2014-01-01"}
    assert euro(_kids(births, total="20000"), "reasonable_burden") == D(200)  # 1 % of 20000


def test_reasonable_burden_two_children_single_filing() -> None:
    births = {"k1": "2010-01-01", "k2": "2012-01-01"}
    # 2 % of 15340 = 306.80; 3 % of 4660 = 139.80
    assert euro(_kids(births, total="20000"), "reasonable_burden") == D("446.60")


@pytest.mark.parametrize(
    ("costs", "expected"),
    [
        ("5000", "2753.40"),
        ("2246.60", "0"),
        ("2246.61", "0.01"),
        ("1000", "0"),
    ],  # costs - 2246.60, not below 0
)
def test_illness_burden(costs: str, expected: str) -> None:
    assessment = _income("40000", facts={"hh.illness_costs": costs})
    assert euro(assessment, "illness_burden") == D(expected)


def test_illness_burden_includes_travel_lump_sum_before_reasonable_burden() -> None:
    facts = {"hh.illness_costs": "3000", "tp.a.disability_degree": 80}
    assert euro(_income("40000", facts=facts), "illness_burden") == D("1653.40")  # 3000 + 900 - 2246.60


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"tp.a.disability_degree": 20}, "384"),
        ({"tp.a.disability_degree": 30}, "620"),
        ({"tp.a.disability_degree": 50}, "1140"),
        ({"tp.a.disability_degree": 100}, "2840"),
        ({"tp.a.disability_degree": 50, "tp.a.disability_helpless_or_blind": True}, "7400"),  # H, Bl or TBl
        ({"tp.a.disability_degree": 0}, "0"),
        ({}, "0"),
    ],
)
def test_disability_lump_sum(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "disability_lump_sum", "a") == D(expected)


@pytest.mark.parametrize("degree", [25, 10, 110, 55])
def test_disability_degree_not_in_steps_of_ten_is_unsupported(degree: int) -> None:
    # § 152 Abs. 1 Satz 4 SGB IX: degrees are set in steps of ten, and not below 20
    assert (
        status(salaried(50000, facts={"tp.a.disability_degree": degree}), "disability_lump_sum", "a")
        == "unsupported"
    )


def _child_disability(share_full: bool, joint: bool = False, **child: object):
    facts = {
        **child_facts("k1", "2015-01-01", **child),
        **link_fact("k1", "a", other_parent_full_share=share_full),
    }
    if joint:
        facts.update(link_fact("k1", "b", other_parent_full_share=share_full))
        return build(
            filing="joint",
            taxpayers=("a", "b"),
            children=("k1",),
            links=(("k1", "a", "own"), ("k1", "b", "own")),
            facts=facts,
        )
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


@pytest.mark.parametrize(
    ("assessment", "taxpayer", "expected"),
    [
        (_child_disability(False, disability_degree=50), "a", "570"),  # 1140 shared with the other parent
        (_child_disability(True, disability_degree=50), "a", "1140"),  # the other parent has no claim
        (_child_disability(False, joint=True, disability_degree=50), "a", "570"),  # joint: 1140 / 2 each
        (_child_disability(False, joint=True, disability_degree=50), "b", "570"),  # sum for the couple 1140
        (_child_disability(False, disability_helpless_or_blind=True), "a", "3700"),  # 7400 / 2
        (_child_disability(False), "a", "0"),  # child not disabled
    ],
)
def test_child_disability_transfer(assessment, taxpayer: str, expected: str) -> None:
    assert euro(assessment, "child_disability_transfer", taxpayer) == D(expected)


def test_child_disability_transfer_needs_child_status() -> None:
    facts = {**child_facts("k1", "2004-01-01", disability_degree=50), **link_fact("k1", "a")}
    assessment = build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)
    assert euro(assessment, "child_disability_transfer", "a") == D(0)  # adult child, no allowance or benefit


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"tp.a.care_grade": 2}, "600"),
        ({"tp.a.care_grade": 3}, "1100"),
        ({"tp.a.care_grade": 4}, "1800"),
        ({"tp.a.care_grade": 5}, "1800"),
        ({"tp.a.care_grade": 1}, "0"),  # grade 1 has no lump sum
        ({}, "0"),
        ({"tp.a.care_grade": 3, "tp.a.care_persons_sharing": 2}, "550"),  # 1100 / 2 carers
        ({"tp.a.care_grade": 4, "tp.a.care_persons_sharing": 3}, "600"),  # 1800 / 3
    ],
)
def test_care_lump_sum(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "care_lump_sum", "a") == D(expected)


def test_care_grade_out_of_range_is_unsupported() -> None:
    assert status(salaried(50000, facts={"tp.a.care_grade": 6}), "care_lump_sum", "a") == "unsupported"


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"tp.a.disability_degree": 80}, "900"),
        ({"tp.a.disability_degree": 100}, "900"),
        ({"tp.a.disability_degree": 70}, "0"),  # 70 needs the mark G
        ({"tp.a.disability_degree": 70, "tp.a.disability_mark_g": True}, "900"),
        ({"tp.a.disability_degree": 60, "tp.a.disability_mark_g": True}, "0"),  # below 70 never
        ({"tp.a.disability_degree": 50, "tp.a.disability_mark_ag": True}, "4500"),  # aG at any degree
        ({"tp.a.disability_degree": 100, "tp.a.disability_mark_ag": True}, "4500"),  # not combined with 900
        ({"tp.a.disability_degree": 50, "tp.a.disability_helpless_or_blind": True}, "4500"),  # H, Bl, TBl
    ],
)
def test_disability_travel_lump_sum(facts: dict, expected: str) -> None:
    assert euro(salaried(50000, facts=facts), "disability_travel_lump_sum", "a") == D(expected)


def test_disability_travel_lump_sum_of_child_follows_the_transfer() -> None:
    assert euro(_child_disability(False, disability_degree=80), "disability_travel_lump_sum", "a") == D(
        450
    )  # 900 / 2
    assert euro(_child_disability(True, disability_degree=80), "disability_travel_lump_sum", "a") == D(900)
    assert euro(_child_disability(False, disability_mark_ag=True), "disability_travel_lump_sum", "a") == D(
        2250
    )  # 4500 / 2


def _student(
    away: int,
    *,
    share_full: bool = False,
    joint: bool = False,
    birth: str = "2005-03-01",
    in_training: bool = True,
):
    facts = {
        **child_facts("k1", birth, training_all_year=in_training, education_away_months=away),
        **link_fact("k1", "a", other_parent_full_share=share_full),
    }
    if joint:
        return build(
            filing="joint", taxpayers=("a", "b"), children=("k1",), links=(("k1", "a", "own"),), facts=facts
        )
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_student(12), "600"),  # half share: 1200 * 12 / 12 / 2
        (_student(12, share_full=True), "1200"),  # other parent without claim
        (_student(12, joint=True), "1200"),  # joint filing: whole amount
        (_student(6, joint=True), "600"),  # 6 months: 1200 * 6 / 12
        (_student(0, joint=True), "0"),
        (
            _student(12, birth="2010-01-01", in_training=False, joint=True),
            "0",
        ),  # minor child: not an adult in education
        (_student(12, birth="2008-06-15", joint=True), "600"),  # adult from June: 6 of 12 months
    ],
)
def test_education_allowance(assessment, expected: str) -> None:
    assert euro(assessment, "education_allowance") == D(expected)


def test_extraordinary_burdens_sum() -> None:
    facts = {"hh.illness_costs": "5000", "tp.a.disability_degree": 50, "tp.a.care_grade": 3}
    # illness 5000 - 2246.60 = 2753.40; + lump sum 1140 + care 1100 (no travel lump sum at GdB 50)
    assert euro(_income("40000", facts=facts), "extraordinary_burdens") == D("4993.40")


def test_extraordinary_burdens_count_travel_lump_sum_once() -> None:
    facts = {"hh.illness_costs": "3000", "tp.a.disability_degree": 80}
    # (3000 + 900 - 2246.60) = 1653.40 + lump sum 2120; the 900 is not added again
    assert euro(_income("40000", facts=facts), "extraordinary_burdens") == D("3773.40")


def test_child_disability_transfer_without_claim_fact_is_incomplete() -> None:
    facts = {
        **child_facts("k1", "2015-01-01", disability_degree=50),
        "link.k1.a.other_parent_full_share": False,
    }
    result = value(
        build(children=("k1",), links=(("k1", "a", "own"),), facts=facts), "child_disability_transfer", "a"
    )
    assert result.status.label == "incomplete"
    assert result.missing == ("link.k1.a.disability_allowance_transfer",)  # the claim is unknown


def test_child_disability_transfer_not_claimed_is_zero() -> None:
    facts = {
        **child_facts("k1", "2015-01-01", disability_degree=50),
        **link_fact("k1", "a", disability_allowance_transfer=False),
    }
    assessment = build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)
    assert euro(assessment, "child_disability_transfer", "a") == D(0)  # no transfer claimed: no lump sum


def test_child_without_disability_needs_no_claim_fact() -> None:
    facts = {**child_facts("k1", "2015-01-01"), "link.k1.a.other_parent_full_share": False}
    assessment = build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)
    assert euro(assessment, "child_disability_transfer", "a") == D(0)  # lump sum 0: nothing to transfer


def test_travel_lump_sum_threshold_comes_from_parameters() -> None:
    assert euro(
        salaried(50000, facts={"tp.a.disability_degree": 80}), "disability_travel_lump_sum", "a"
    ) == D(900)
    assert euro(
        salaried(50000, facts={"tp.a.disability_degree": 70}), "disability_travel_lump_sum", "a"
    ) == D(0)
    facts = {"tp.a.disability_degree": 70, "tp.a.disability_mark_g": True}
    assert euro(salaried(50000, facts=facts), "disability_travel_lump_sum", "a") == D(900)  # GdB 70 with G
