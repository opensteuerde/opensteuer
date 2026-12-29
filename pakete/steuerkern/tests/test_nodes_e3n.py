"""E3n: other burdens (§ 33), adult children (§ 32 Abs. 4), agreed splits, donations abroad, § 35a and § 35c.

Expected values are computed by hand in the comments.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, child_facts, couple, euro, link_fact, salaried, single, status, value
from steuerkern.form_lines import form_engine

D = Decimal


def _burdens(year: int = 2026, **facts: Any) -> Any:
    """Total income 50,000 = 51,230 - 1,230. Reasonable burden without children, basic tariff:
    5 % x 15,340 + 6 % x 34,660 = 767 + 2,079.60 = 2,846.60."""
    keys = {(f"tp.a.{k[2:]}" if k.startswith("a_") else f"hh.{k}"): v for k, v in facts.items()}
    return salaried(51230, facts=keys, year=year)


_HOME = {
    "a_care_own_costs": "36000",
    "a_care_own_refunds": "6000",
    "a_care_own_household_given_up": True,
    "a_care_own_home_months": 10,
    "a_care_own_home_days": 10,
}


# -- care home (§ 33, § 35a) ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "saving", "care", "burden"),
    [
        # 12,348 x 10/12 + 12,348 x 10/360 = 10,290 + 343; 36,000 - 6,000 - 10,633 = 19,367; - 2,846.60
        (2026, "10633", "19367", "16520.40"),
        # 12,096 x 10/12 + 12,096 x 10/360 = 10,080 + 336; 36,000 - 6,000 - 10,416 = 19,584; - 2,846.60
        (2025, "10416", "19584", "16737.40"),
    ],
)
def test_care_home_with_household_saving(year: int, saving: str, care: str, burden: str) -> None:
    case = _burdens(year, **_HOME)
    assert euro(case, "household_saving", "a") == D(saving)
    assert euro(case, "own_care_costs", "a") == D(care)
    assert euro(case, "reasonable_burden") == D("2846.60")
    assert euro(case, "illness_burden") == D(burden)


def test_care_home_services_swallowed_by_the_reasonable_burden_go_to_35a() -> None:
    # Services like a household help 8,000. The reasonable burden of 2,846.60 falls on them first:
    # 20 % x 2,846.60 = 569.32. Taxable income 50,000 - 36 - 16,520.40 = 33,443.60 -> 33,443.
    # z = 1.5644: (173.10 z + 2,397) z + 1,034.87 = 5,208.37 -> 5,208; 5,208 - 569.32 = 4,638.68.
    case = _burdens(**_HOME, burden_services=True, burden_services_costs="8000")
    assert euro(case, "burden_services_share") == D("2846.60")
    assert euro(case, "taxable_income") == D(33443)
    assert euro(case, "tariff_tax") == D(5208)
    assert euro(case, "household_reduction") == D("569.32")
    assert euro(case, "assessed_income_tax") == D("4638.68")


def test_services_in_the_burdens_use_the_room_below_each_cap() -> None:
    # Care costs 20,000, of them minijob 2,000 and services 500; share min(2,500; 2,846.60) = 2,500.
    # Beside them minijob costs of 2,000 (400). 400 + 20 % x 2,500 = 900, but at most
    # min(800; 510) + 100 = 610.
    case = _burdens(
        care_others_costs="20000",
        burden_services=True,
        burden_minijob_costs="2000",
        burden_services_costs="500",
        household_minijob="2000",
        shared_household=False,
    )
    assert euro(case, "burden_services_share") == D(2500)
    assert euro(case, "household_reduction") == D(610)


def test_services_above_the_costs_that_contain_them_are_refused() -> None:
    case = _burdens(care_others_costs="1000", burden_services=True, burden_services_costs="1001")
    assert status(case, "burden_services_share") == "unsupported"


def test_no_household_saving_while_the_own_household_exists() -> None:
    case = _burdens(a_care_own_costs="5000", a_care_own_household_given_up=False)
    assert euro(case, "own_care_costs", "a") == D(5000)
    assert value(_burdens(a_care_own_costs="5000"), "own_care_costs", "a").missing == (
        "tp.a.care_own_household_given_up",
    )


def test_twelve_months_leave_no_days() -> None:
    case = _burdens(**{**_HOME, "a_care_own_home_months": 12})
    assert status(case, "household_saving", "a") == "unsupported"


def test_disability_lump_sum_or_single_costs() -> None:
    # Degree 50: lump sum 1,140, which covers the care costs (R 33.3 Abs. 4 EStR), or the costs of 10,000.
    facts = {"a_disability_degree": 50, "a_care_own_costs": "10000", "a_care_own_household_given_up": False}
    assert value(_burdens(**facts), "disability_lump_sum", "a").missing == ("tp.a.disability_single_costs",)
    lump_sum = _burdens(**facts, a_disability_single_costs=False)
    assert euro(lump_sum, "disability_lump_sum", "a") == D(1140)
    assert euro(lump_sum, "own_care_costs", "a") == D(0)
    costs = _burdens(**facts, a_disability_single_costs=True)
    assert euro(costs, "disability_lump_sum", "a") == D(0)
    # 10,000 - 2,846.60
    assert euro(costs, "extraordinary_burdens") == D("7153.40")


def test_own_care_costs_with_the_half_each_application_are_refused() -> None:
    facts = {
        "tp.a.care_own_costs": "1000",
        "tp.a.care_own_household_given_up": False,
        "hh.separate_expenses_halved": True,
    }
    assert status(single(50000, facts=facts, filing="separate"), "own_care_costs", "a") == "unsupported"


# -- funeral, disability, other costs ------------------------------------------------------------------------


def test_funeral_costs_above_the_estate() -> None:
    # 9,000 - 1,500 insurance - 3,000 estate = 4,500; 4,500 - 2,846.60 = 1,653.40
    case = _burdens(funeral_costs="9000", funeral_refunds="1500", funeral_estate="3000")
    assert euro(case, "funeral_costs") == D(4500)
    assert euro(case, "illness_burden") == D("1653.40")
    assert euro(_burdens(funeral_costs="9000", funeral_estate="9500"), "funeral_costs") == D(0)
    assert value(_burdens(funeral_costs="9000"), "funeral_costs").missing == ("hh.funeral_estate",)


def test_all_kinds_of_burdens_share_one_reasonable_burden() -> None:
    # illness 1,000 + care 1,500 (2,000 - 500) + rebuilding 3,000 (4,000 - 1,000) + flood 700 (900 - 200)
    # = 6,200; 6,200 - 2,846.60 = 3,353.40
    case = _burdens(
        illness_costs="1000",
        care_others_costs="2000",
        care_others_refunds="500",
        disability_costs="4000",
        disability_refunds="1000",
        other_burden_costs="900",
        other_burden_refunds="200",
    )
    assert euro(case, "burden_costs") == D(6200)
    assert euro(case, "illness_burden") == D("3353.40")


def test_negative_burdens_are_refused() -> None:
    assert status(_burdens(other_burden_costs="-1"), "other_burden_costs") == "unsupported"


# -- care lump sum (§ 33b Abs. 6) ----------------------------------------------------------------------------


@pytest.mark.parametrize("year", [2025, 2026])
def test_mark_h_gives_the_highest_care_lump_sum(year: int) -> None:
    assert euro(_burdens(year, a_care_mark_h=True), "care_lump_sum", "a") == D(1800)
    # Not in addition to the 600 of grade 2; two carers: 1,800 / 2
    shared = _burdens(year, a_care_mark_h=True, a_care_grade=2, a_care_persons_sharing=2)
    assert euro(shared, "care_lump_sum", "a") == D(900)


@pytest.mark.parametrize(
    ("choice", "lump_sum", "costs"),
    [("other_person", 1100, 5000), ("costs", 0, 5000), ("lump_sum", 1100, 0)],
)
def test_care_lump_sum_or_costs_of_the_same_person(choice: str, lump_sum: int, costs: int) -> None:
    facts = {"a_care_grade": 3, "care_others_costs": "5000"}
    assert status(_burdens(**facts), "care_costs_for_others") == "incomplete"
    case = _burdens(**facts, care_others_choice=choice)
    assert euro(case, "care_lump_sum", "a") == D(lump_sum)
    assert euro(case, "care_costs_for_others") == D(costs)


# -- adult children (§ 32 Abs. 4) ----------------------------------------------------------------------------


def _child(
    birth: str = "2004-05-10", year: int = 2026, link: dict[str, Any] | None = None, **extra: Any
) -> Any:
    return salaried(
        51230,
        year=year,
        children=("k1",),
        links=(("k1", "a", "own"),),
        facts={**child_facts("k1", birth, **extra), **link_fact("k1", "a", **(link or {}))},
    )


_FINISHED = {
    "training_from": "2023-09-01",
    "training_to": "2026-07-15",
    "first_training_done": True,
    "first_training_date": "2026-07-15",
    "work_over_20": True,
    "work_from": "2026-07-20",
    "work_to": "2026-12-31",
}


def test_child_who_finishes_a_first_training_and_works() -> None:
    # Training until 15 July: January to July, 7 months. 4,878 x 7 / 12 = 2,845.50 for one parent.
    case = _child(**_FINISHED)
    assert value(case, "child_months", "k1").value == 7
    assert euro(case, "child_allowances_full", "k1") == D("2845.50")


@pytest.mark.parametrize(
    ("extra", "months"),
    [
        # Studies from October beside more than 20 hours: July counts until the 19th, then no day is left.
        ({}, 7),
        # The work ends on 15 October: October (from the 16th), November and December count again.
        ({"work_to": "2026-10-15"}, 10),
        # At most 20 hours or a minijob: August and September are the break between two sections.
        ({"work_over_20": False}, 12),
        # Work before the first training was finished does no harm.
        ({"first_training_done": False}, 12),
        # A second time of work: October (until the 9th) counts, and so do November and December.
        (
            {"work_to": "2026-09-30", "work_2_from": "2026-10-10", "work_2_to": "2026-10-31"},
            10,
        ),
    ],
)
def test_work_beside_a_second_training(extra: dict[str, Any], months: int) -> None:
    studies = {"training_2_from": "2026-10-01", "training_2_to": "2028-09-30"}
    case = _child(**{**_FINISHED, **studies, **extra})
    assert value(case, "child_months", "k1").value == months


@pytest.mark.parametrize(("start", "months"), [("2026-12-01", 12), ("2027-01-01", 7)])
def test_break_of_four_full_months(start: str, months: int) -> None:
    # Ends in July: the next section has to start in December. With five months between, no month counts.
    case = _child(
        training_from="2023-09-01",
        training_to="2026-07-31",
        training_2_from=start,
        training_2_to="2029-01-31",
    )
    assert value(case, "child_months", "k1").value == months


def test_break_from_the_year_before() -> None:
    # Section until 15 November 2025, the next from 1 February 2026: December and January are the break.
    case = _child(
        training_from="2023-09-01",
        training_to="2025-11-15",
        training_2_from="2026-02-01",
        training_2_to="2026-06-30",
    )
    assert value(case, "child_months", "k1").value == 6


def test_child_seeking_work_counts_until_21() -> None:
    period = {"job_seeking_from": "2026-02-10", "job_seeking_to": "2026-05-03"}
    # February to May; the first training does not matter for Nr. 1.
    young = _child("2006-03-01", **period, first_training_done=True, first_training_date="2025-07-01")
    assert value(young, "child_months", "k1").value == 4
    assert value(young, "child_education_months", "k1").value == 0
    assert value(_child("2004-03-01", **period), "child_months", "k1").value == 0
    # 21 on 10 April: March and April start before the birthday.
    assert value(_child("2005-04-10", **period), "child_months", "k1").value == 3


def test_adult_child_needs_the_answers() -> None:
    facts = {**child_facts("k1", "2004-05-10"), **link_fact("k1", "a")}
    del facts["child.k1.training_all_year"]
    case = build(children=("k1",), links=(("k1", "a", "own"),), facts=facts)
    assert value(case, "child_months", "k1").missing == ("child.k1.training_all_year",)


# -- agreed splits between the parents -----------------------------------------------------------------------


def test_parents_with_an_agreed_unequal_split() -> None:
    # Lump sum for degree 80: 2,120 x 30 % = 636; survivors 370 x 30 % = 111; travel 900 x 100 % = 900.
    # Childcare 5,000 x 80 % = 4,000, cap 4,800 x 75 % = 3,600. School 12,000 x 30 % = 3,600, cap
    # 5,000 x 40 % = 2,000.
    case = _child(
        "2016-01-01",
        disability_degree=80,
        childcare_costs="5000",
        school_fees="12000",
        link={
            "survivors_allowance_transfer": True,
            "disability_share_percent": 30,
            "travel_share_percent": 100,
            "costs_borne_by_both": True,
            "childcare_share_percent": 75,
            "school_share_percent": 40,
        },
    )
    assert euro(case, "child_disability_transfer", "a") == D(636)
    assert euro(case, "child_survivors_transfer", "a") == D(111)
    assert euro(case, "disability_travel_lump_sum", "a") == D(900)
    assert euro(case, "childcare_expenses") == D(3600)
    assert euro(case, "school_fees") == D(2000)


def test_agreed_split_of_the_training_allowance() -> None:
    # 1,200 x 9 / 12 x 25 % = 225; without an agreement 450
    student = {"training_all_year": True, "education_away_months": 9}
    assert euro(_child(**student, link={"education_share_percent": 25}), "education_allowance") == D(225)
    assert euro(_child(**student), "education_allowance") == D(450)


def test_transferred_child_allowance_takes_the_whole_lump_sum() -> None:
    # § 33b Abs. 5 Satz 2: no half for the parent who gave the child allowance away; degree 50: 1,140
    transfer = {
        "allowance_transfer": "received_maintenance",
        "maintenance_fulfilled_by_me": True,
        "other_parent_maintenance_not_met": True,
    }
    assert euro(
        _child("2016-01-01", disability_degree=50, link=transfer), "child_disability_transfer", "a"
    ) == D(1140)


def test_joint_couple_gets_the_survivors_lump_sum_of_the_child_once() -> None:
    facts = {
        **child_facts("k1", "2016-01-01"),
        "link.k1.a.survivors_allowance_transfer": True,
        "link.k1.b.survivors_allowance_transfer": False,
    }
    case = couple(30000, 30000, facts=facts, children=("k1",), links=(("k1", "a", "own"), ("k1", "b", "own")))
    assert euro(case, "child_survivors_transfer", "a") + euro(case, "child_survivors_transfer", "b") == D(370)


def test_childcare_refund() -> None:
    # (3,000 - 500) x 80 % = 2,000
    case = _child("2020-01-01", childcare_costs="3000", childcare_refund="500")
    assert euro(case, "childcare_expenses") == D(2000)
    too_high = _child("2020-01-01", childcare_costs="300", childcare_refund="500")
    assert status(too_high, "childcare_expenses") == "unsupported"


# -- donations (§ 10b, § 34g) --------------------------------------------------------------------------------


@pytest.mark.parametrize(("met", "expected"), [(True, 800), (False, 500)])
def test_donations_to_the_eu(met: bool, expected: int) -> None:
    facts = {"hh.donations": "500", "hh.donations_eu": "300"}
    assert status(single(50000, facts=facts), "donations_deduction") == "incomplete"
    case = single(50000, facts={**facts, "hh.donations_eu_conditions_met": met})
    assert euro(case, "donations_deduction") == D(expected)


@pytest.mark.parametrize(("met", "status_label"), [(True, "ok"), (False, "unsupported")])
def test_donations_to_a_foundation_in_the_eu(met: bool, status_label: str) -> None:
    facts = {
        "hh.foundation_donations_eu": "2000",
        "hh.foundation_eu_conditions_met": met,
        "hh.foundation_donations": "100",
        "hh.foundation_deduct": "1500",
    }
    result = value(single(50000, facts=facts), "foundation_donations_deduction")
    assert (result.status.label == "unsupported") == (status_label == "unsupported")
    if met:
        assert result.value.betrag == D(1500)


@pytest.mark.parametrize(
    ("year", "voters", "party", "expected"),
    [
        (2026, "1000", "0", 500),
        (2026, "5000", "0", 1650),  # 50 % = 2,500, cap 1,650
        (2025, "5000", "0", 825),  # cap of 2025
        (2026, "5000", "1000", 2150),  # each kind has its own cap: 1,650 + 500
    ],
)
def test_voter_groups_have_their_own_cap(year: int, voters: str, party: str, expected: int) -> None:
    facts = {"hh.voter_group_donations": voters, "hh.party_donations": party}
    case = single(50000, facts=facts, year=year)
    assert euro(case, "party_donation_reduction") == D(expected)
    assert euro(case, "donations_deduction") == D(0)  # § 10b Abs. 2 names parties only


def test_voter_group_reduction_ends_at_the_tax() -> None:
    # Tax of 14,000 taxable = 256 (BMF-calculated tariff); 50 % x 1,000 = 500
    assert euro(single(14000, facts={"hh.voter_group_donations": "1000"}), "party_donation_reduction") == D(
        256
    )
    both = {"hh.voter_group_donations": "500", "hh.party_donations": "100"}
    assert status(single(14000, facts=both), "party_donation_reduction") == "unsupported"


# -- energy (§ 35c) ------------------------------------------------------------------------------------------


def _energy(**facts: Any) -> Any:
    base = {
        "objects": 1,
        "1_completion_year": 2026,
        "1_costs": "43000",
        "1_audit_costs": "2500",
        "1_certificate": True,
        "1_conditions_met": True,
        **facts,
    }
    return single(80000, facts={f"hh.energy_{key}": val for key, val in base.items()})


def test_energy_costs_by_the_own_area() -> None:
    # BMF 21.08.2025, example 9: 80 of 165 m². 43,000 x 80/165 = 20,848.48, 7 % = 1,459.39;
    # 2,500 x 80/165 = 1,212.12, 50 % = 606.06; together 2,065.45
    assert euro(_energy(**{"1_total_area": 165, "1_own_area": 80}), "energy_reduction") == D("2065.45")


def test_energy_with_other_support_or_wrong_areas() -> None:
    assert euro(_energy(**{"1_other_support": True}), "energy_reduction") == D(0)
    assert status(_energy(**{"1_total_area": 80, "1_own_area": 165}), "energy_reduction") == "unsupported"
    owners = {"1_total_area": 165, "1_own_area": 80, "1_co_owned": True, "1_share_own": 1, "1_share_whole": 2}
    assert status(_energy(**owners), "energy_reduction") == "unsupported"


# -- shared household (§ 35a Abs. 5 Satz 4) ------------------------------------------------------------------


def _craftsmen(costs: str = "8000", filing: str = "single", **facts: Any) -> Any:
    keys = {(f"tp.a.{k[2:]}" if k.startswith("a_") else f"hh.{k}"): v for k, v in facts.items()}
    return single(60000, facts={"hh.craftsmen_labour": costs, **keys}, filing=filing)


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        # BMF 09.11.2016, example 11: 20 % x 8,000 = 1,600.
        ({"household_others": 1, "household_split_agreed": False}, 600),  # half of 1,200
        ({"household_split_agreed": True, "household_split_craftsmen": 80}, 960),  # 80 % of 1,200
        ({"household_split_agreed": True, "household_split_craftsmen": 100}, 1200),
    ],
)
@pytest.mark.parametrize("filing", ["single", "separate"])
def test_caps_in_a_shared_household(facts: dict[str, Any], expected: int, filing: str) -> None:
    case = _craftsmen(shared_household=True, a_own_household_part_year=False, filing=filing, **facts)
    assert euro(case, "household_reduction") == D(expected)


def test_own_household_for_a_part_of_the_year_has_the_full_caps() -> None:
    case = _craftsmen(shared_household=True, a_own_household_part_year=True)
    assert euro(case, "household_reduction") == D(1200)


def test_small_agreed_part_limits_small_costs() -> None:
    # 20 % x 2,000 = 400, agreed 20 % of 1,200 = 240
    case = _craftsmen(
        "2000",
        shared_household=True,
        a_own_household_part_year=False,
        household_split_agreed=True,
        household_split_craftsmen=20,
    )
    assert euro(case, "household_reduction") == D(240)


def test_shared_household_is_only_asked_above_half_a_cap() -> None:
    assert euro(_craftsmen("3000"), "household_reduction") == D(600)
    assert value(_craftsmen("3001"), "household_reduction").missing == ("hh.shared_household",)
    several = {"shared_household": True, "a_own_household_part_year": False, "household_split_agreed": False}
    assert status(_craftsmen(**several, household_others=2), "household_reduction") == "unsupported"


def _moved_together(**facts: Any) -> Any:
    base = {
        "hh.craftsmen_labour": "8100",
        "hh.household_services": "800",
        "tp.a.own_household_part_year": True,
        "tp.b.own_household_part_year": True,
        "tp.a.own_household_craftsmen": "6000",
        "tp.b.own_household_craftsmen": "1000",
        **facts,
    }
    return couple(50000, 40000, facts=base)


def test_couple_from_two_households() -> None:
    # BMF 09.11.2016, example 12: services 160; craftsmen 1,200 (6,000) + 200 (1,000) + 220 (common 1,100)
    assert euro(_moved_together(), "household_reduction") == D(1780)
    alone = _moved_together(**{"tp.a.own_household_part_year": False, "tp.b.own_household_part_year": False})
    assert euro(alone, "household_reduction") == D(1360)  # one cap of 1,200 + 160
    one = _moved_together(**{"tp.b.own_household_part_year": False})
    assert status(one, "household_reduction") == "unsupported"
    too_much = _moved_together(**{"tp.a.own_household_craftsmen": "7200"})
    assert status(too_much, "household_reduction") == "unsupported"


# -- lines of the forms --------------------------------------------------------------------------------------


def test_form_lines() -> None:
    lines = form_engine(_burdens(2025, **_HOME, care_others_costs="1000")).value("form_burdens").value
    # Line 27: 36,000 + 1,000; line 28: 6,000 + saving 10,416
    assert lines["care"].betrag == D(37000)
    assert lines["care_less"].betrag == D(16416)
    child = _child(
        **{**_FINISHED, "training_2_from": "2026-10-01", "training_2_to": "2028-09-30"},
        job_seeking_from="2026-08-01",
        job_seeking_to="2026-08-31",
    )
    periods = form_engine(child).value("form_adult_child", "k1").value
    assert periods["training"] == "01.09.2023 bis 30.09.2028"
    assert periods["training_2"] == ""
    assert periods["work"] == "20.07.2026 bis 31.12.2026"
    assert periods["seeking"] == "01.08.2026 bis 31.08.2026"
    grown_up = form_engine(_child("2008-06-15", training_all_year=True)).value("form_adult_child", "k1").value
    assert grown_up["training"] == "15.06.2026 bis 31.12.2026"
