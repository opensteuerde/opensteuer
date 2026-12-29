"""Child months, allowance share, allowances and child benefit credit."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build, child_facts, euro, link_fact, status, value

D = Decimal


def _single(birth: str, **extra: object):
    facts = {**child_facts("k1", birth, **extra), **link_fact("k1", "a")}
    return build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)


def _joint(birth: str, **extra: object):
    facts = child_facts("k1", birth, **extra)
    return build(
        filing="joint", taxpayers=("a", "b"), children=("k1",), links=(("k1", "a", "own"),), facts=facts
    )


def _months(assessment, child: str = "k1") -> int:
    result = value(assessment, "child_months", child)
    assert result.status == 0, result.reason
    return result.value


@pytest.mark.parametrize(
    ("birth", "extra", "expected"),
    [
        ("2020-05-10", {}, 12),  # minor all year
        ("2026-03-20", {}, 10),  # born in March: months 3..12 = 10
        ("2026-01-01", {}, 12),  # born on 1 January: all 12 months
        ("2026-12-31", {}, 1),  # born on 31 December: December only
        ("2027-01-05", {}, 0),  # born after the year
        ("2008-06-15", {}, 6),  # turns 18 on 15 June: months 1..6 start before the birthday
        ("2008-06-01", {}, 5),  # turns 18 on 1 June: the month of June no longer starts under 18
        (
            "2008-06-15",
            {"training_from": "2026-07-01", "training_to": "2026-12-31"},
            12,
        ),  # 6 minor months + July to December
        ("2008-06-15", {"training_all_year": True}, 12),  # 6 minor months and 6 of age 18 to 24
        ("2005-03-01", {"training_all_year": True}, 12),  # 21 years old, in education all year
        ("2005-03-01", {}, 0),  # 21 years old, no education claimed
        ("2001-03-10", {"training_all_year": True}, 3),  # turns 25 on 10 March: months 1..3 start under 25
        ("1990-01-01", {"training_all_year": True}, 0),  # long past 25
        ("2008-02-29", {}, 2),  # 18th birthday on 29 Feb 2026 does not exist: 1 March; Jan and Feb are minor
    ],
)
def test_child_months(birth: str, extra: dict, expected: int) -> None:
    assert _months(_single(birth, **extra)) == expected


def test_child_months_with_a_reversed_period_are_unsupported() -> None:
    period = {"training_from": "2026-05-01", "training_to": "2026-04-01"}
    assert status(_single("2005-03-01", **period), "child_months", "k1") == "unsupported"


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_joint("2020-05-10"), 2),  # joint filing: both parents, full share
        (_single("2020-05-10"), 1),  # other parent has a claim: half
        (
            build(
                children=("k1",),
                links=(("k1", "a", "own"),),
                facts={
                    **child_facts("k1", "2020-05-10"),
                    **link_fact("k1", "a", other_parent_full_share=True),
                },
            ),
            2,  # other parent died or is not liable: full share
        ),
        (build(children=("k1",), facts=child_facts("k1", "2020-05-10")), 0),  # not linked to a taxpayer
    ],
)
def test_child_allowance_share(assessment, expected: int) -> None:
    assert value(assessment, "child_allowance_share", "k1").value == D(expected)


def test_share_needs_the_other_parent_fact_for_single_filing() -> None:
    assessment = build(children=("k1",), links=(("k1", "a", "own"),), facts=child_facts("k1", "2020-05-10"))
    result = value(assessment, "child_allowance_share", "k1")
    assert result.status.label == "incomplete"
    assert result.missing == ("link.k1.a.other_parent_full_share",)


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_joint("2020-05-10"), "9756"),  # (3414 + 1464) * 2 parents = 9756
        (_single("2020-05-10"), "4878"),  # one parent: 3414 + 1464 = 4878
        (_single("2026-03-20"), "4065"),  # 10 months: 4878 * 10 / 12 = 4065
        (_joint("2026-03-20"), "8130"),  # 10 months, both parents: 9756 * 10 / 12 = 8130
        (_single("2008-06-15", training_all_year=True), "4878"),  # 6 minor + 6 education months = 12
        (_single("2008-06-15"), "2439"),  # 6 months: 4878 * 6 / 12
        (_single("2027-02-01"), "0"),  # born after the year
    ],
)
def test_child_allowances_full(assessment, expected: str) -> None:
    assert euro(assessment, "child_allowances_full", "k1") == D(expected)


@pytest.mark.parametrize(
    ("assessment", "expected"),
    [
        (_joint("2020-05-10"), "3108"),  # 12 months * 259 = 3108, joint filing counts the whole benefit
        (_single("2020-05-10"), "1554"),  # half share: 3108 / 2
        (_joint("2020-05-10", child_benefit_months=6), "1554"),  # 6 months * 259 = 1554
        (_joint("2026-03-20"), "2590"),  # claimed 12, status only 10 months: 10 * 259
        (_joint("2020-05-10", child_benefit_months=0), "0"),  # no benefit paid
    ],
)
def test_child_benefit_credit(assessment, expected: str) -> None:
    assert euro(assessment, "child_benefit_credit", "k1") == D(expected)


def test_child_benefit_months_are_required() -> None:
    assessment = build(
        children=("k1",),
        links=(("k1", "a", "own"),),
        facts={"child.k1.birth_date": "2020-05-10", **link_fact("k1", "a")},
    )
    result = value(assessment, "child_benefit_credit", "k1")
    assert result.status.label == "incomplete"
    assert result.missing == ("child.k1.child_benefit_months",)
