"""Employment income, relief amounts and total income."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from builders import build, child_facts, euro, link_fact, salaried, status, value
from steuerkern.model import Holding

D = Decimal


def _commute(km: object, days: object, **extra: object):
    return salaried(50000, facts={"src.s1.commuting_km": km, "src.s1.commuting_days": days, **extra})


@pytest.mark.parametrize(
    ("km", "days", "extra", "expected"),
    [
        (20, 200, {}, "1520"),  # 20 km * 200 days = 4000 km * 0.38 = 1520
        (0, 200, {}, "0"),  # no distance, no allowance
        (60, 220, {}, "4500"),  # 13200 km * 0.38 = 5016, capped at 4500
        (60, 220, {"src.s1.commuting_own_car": True}, "5016"),  # own car: no cap, 13200 * 0.38
        (20, 200, {"src.s1.commuting_tax_free_reimbursement": "1000"}, "520"),  # 1520 - 1000
        (20, 200, {"src.s1.commuting_tax_free_reimbursement": "2000"}, "0"),  # reimbursement above: floor 0
        (30, 150, {}, "1710"),  # 4500 km * 0.38 = 1710, the cap 4500 is not reached
    ],
)
def test_commuting_allowance(km: int, days: int, extra: dict, expected: str) -> None:
    assert euro(_commute(km, days, **extra), "commuting_allowance", "a") == D(expected)


def test_commuting_allowance_requires_whole_km() -> None:
    assert status(_commute("12.5", 200), "commuting_allowance", "a") == "unsupported"  # only full km count


def test_commuting_allowance_without_facts_is_zero() -> None:
    assert euro(salaried(50000), "commuting_allowance", "a") == D(0)  # optional facts default to 0


def _two_employers(**facts: object):
    return build(
        taxpayers=("a",),
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "src.s1.gross_wage": "30000",
            "src.s2.gross_wage": "30000",
            **facts,
        },
    )


def test_commuting_cap_applies_per_taxpayer_not_per_source() -> None:
    assessment = _two_employers(
        **{
            "src.s1.commuting_km": 60,
            "src.s1.commuting_days": 150,  # 9000 km * 0.38 = 3420
            "src.s2.commuting_km": 60,
            "src.s2.commuting_days": 150,  # 3420; sum 6840 > cap 4500
        }
    )
    assert euro(assessment, "commuting_allowance", "a") == D(4500)  # min(3420 + 3420, 4500), not 6840


def test_commuting_cap_does_not_limit_own_car_source() -> None:
    assessment = _two_employers(
        **{
            "src.s1.commuting_km": 60,
            "src.s1.commuting_days": 150,  # 3420 under the cap
            "src.s2.commuting_km": 60,
            "src.s2.commuting_days": 150,
            "src.s2.commuting_own_car": True,  # 3420 without cap
        }
    )
    assert euro(assessment, "commuting_allowance", "a") == D(
        6840
    )  # 3420 (limited source, under the cap) + 3420 (own car, unlimited)


def test_home_office_cap_applies_per_taxpayer_not_per_source() -> None:
    assessment = _two_employers(**{"src.s1.home_office_days": 150, "src.s2.home_office_days": 150})
    assert euro(assessment, "home_office_allowance", "a") == D(1260)  # 300 days, capped at 210 * 6


def test_commuting_days_bound_is_calendar_days() -> None:
    assert status(_commute(10, 366), "commuting_allowance", "a") == "unsupported"  # 2026 has 365 days


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (100, "600"),  # 100 days * 6
        (210, "1260"),  # maximum days 210 * 6 = 1260
        (250, "1260"),  # capped at 210 days
        (0, "0"),  # nothing claimed
    ],
)
def test_home_office_allowance(days: int, expected: str) -> None:
    assessment = salaried(50000, facts={"src.s1.home_office_days": days})
    assert euro(assessment, "home_office_allowance", "a") == D(expected)


@pytest.mark.parametrize(
    ("wages", "facts", "expected"),
    [
        (50000, {}, "1230"),  # no actual costs: lump sum 1230
        (50000, {"src.s1.other_work_expenses": "1000"}, "1230"),  # actual 1000 < lump sum 1230
        (50000, {"src.s1.other_work_expenses": "1230"}, "1230"),  # equal
        (50000, {"src.s1.other_work_expenses": "1230.01"}, "1230.01"),  # actual one cent above
        (50000, {"src.s1.commuting_km": 20, "src.s1.commuting_days": 200}, "1520"),  # 1520 commuting > 1230
        (
            50000,
            {
                "src.s1.commuting_km": 20,
                "src.s1.commuting_days": 200,
                "src.s1.home_office_days": 100,
                "src.s1.other_work_expenses": "100",
            },
            "2220",  # 1520 + 600 + 100 summed
        ),
        (800, {}, "800"),  # lump sum is at most the wages
        (0, {}, "0"),  # no wages: no lump sum
    ],
)
def test_work_expenses(wages: int, facts: dict, expected: str) -> None:
    assert euro(salaried(wages, facts=facts), "work_expenses", "a") == D(expected)


def test_work_expenses_two_sources_add_actual_costs() -> None:
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={
            "src.s1.gross_wage": "30000",
            "src.s2.gross_wage": "20000",
            "src.s1.other_work_expenses": "700",
            "src.s2.other_work_expenses": "700",
        },
    )
    assert euro(assessment, "wages", "a") == D(50000)  # 30000 + 20000
    assert euro(assessment, "work_expenses", "a") == D(1400)  # 700 + 700 > 1230


def test_actual_costs_of_one_source_do_not_get_the_lump_sum_twice() -> None:
    assessment = build(
        sources=(("s1", "a"), ("s2", "a")),
        facts={"src.s1.gross_wage": "30000", "src.s2.gross_wage": "20000"},
    )
    assert euro(assessment, "work_expenses", "a") == D(1230)  # one lump sum for both sources


@pytest.mark.parametrize(
    ("wages", "other", "expected"),
    [
        (50000, "0", "48770"),  # 50000 - 1230
        (500, "1000", "-500"),  # costs above wages give a loss: 500 - 1000
    ],
)
def test_employment_income(wages: int, other: str, expected: str) -> None:
    assessment = salaried(wages, facts={"src.s1.other_work_expenses": other})
    assert euro(assessment, "employment_income", "a") == D(expected)


def test_missing_wage_is_incomplete() -> None:
    result = value(build(sources=(("s1", "a"),)), "employment_income", "a")
    assert result.status.label == "incomplete"
    assert "src.s1.gross_wage" in result.missing


def test_estimated_wage_gives_placeholder() -> None:
    assessment = salaried(50000)
    assessment = assessment.model_copy(
        update={"facts": tuple(f.model_copy(update={"origin": "estimate"}) for f in assessment.facts)}
    )
    assert status(assessment, "employment_income", "a") == "placeholder"


def test_sum_of_income_joint() -> None:
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        sources=(("s1", "a"), ("s2", "b")),
        facts={"src.s1.gross_wage": "40000", "src.s2.gross_wage": "20000"},
    )
    assert euro(assessment, "sum_of_income") == D(57540)  # (40000 - 1230) + (20000 - 1230)


def test_holdings_are_not_supported() -> None:
    assessment = salaried(40000).model_copy(
        update={
            "holdings": (
                Holding(id="h1", taxpayer_id="a", kind="fund_units", acquired=date(2020, 1, 1), cost=D(100)),
            )
        }
    )
    assert status(assessment, "total_income") == "unsupported"


def test_old_age_relief_age_comes_from_the_rule_file() -> None:
    from steuerkern.engine import Engine

    engine = Engine(salaried(40000))
    engine.value("old_age_relief", "a")
    step = engine.steps[next(ref for ref in engine.steps if ref.name == "old_age_relief")]
    assert ("income.old_age_relief_age", "64", True) in step.parameters


def _parent(child_births: dict[str, str], months: int | None = 12, **kwargs: object):
    facts: dict = {"hh.donations": "0"}
    links = []
    for cid, birth in child_births.items():
        facts.update(child_facts(cid, birth))
        facts.update(link_fact(cid, "a"))
        links.append((cid, "a", "own"))
    if months is not None:
        facts["tp.a.single_parent_months"] = months
    return salaried(
        40000,
        facts=facts,
        children=tuple(child_births),
        links=tuple(links),
        single_parent=months is None,  # leave the fact out only when testing the missing fact
        **kwargs,
    )


@pytest.mark.parametrize(
    ("births", "months", "expected"),
    [
        ({"k1": "2020-05-10"}, 12, "4260"),  # one child, full year: 4260
        ({"k1": "2020-05-10", "k2": "2022-01-01"}, 12, "4500"),  # 4260 + 240 for the second child
        ({"k1": "2020-05-10"}, 6, "2130"),  # 6 months: 4260 * 6 / 12
        ({"k1": "2026-07-15"}, 12, "2130"),  # born July 2026: child months 6 limit the 12 claimed
        ({"k1": "2020-05-10"}, 0, "0"),  # no months claimed
        ({}, 12, "0"),  # no child with allowance: no relief
        ({"k1": "2004-01-01"}, 12, "0"),  # adult child without education: child_months 0
    ],
)
def test_single_parent_relief(births: dict, months: int, expected: str) -> None:
    assert euro(_parent(births, months), "single_parent_relief", "a") == D(expected)


def test_single_parent_relief_without_fact_is_incomplete() -> None:
    result = value(_parent({"k1": "2020-05-10"}, None), "single_parent_relief", "a")
    assert result.status.label == "incomplete"
    assert result.missing == ("tp.a.single_parent_months",)  # a child exists: the claim must be stated


def test_single_parent_relief_without_child_needs_no_fact() -> None:
    assert euro(_parent({}, None), "single_parent_relief", "a") == D(0)  # no child, no fact required


def test_single_parent_relief_joint_is_zero() -> None:
    facts = {
        "tp.a.single_parent_months": 12,
        "src.s1.gross_wage": "40000",
        **child_facts("k1", "2020-05-10"),
    }
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        children=("k1",),
        links=(("k1", "a", "own"),),
        sources=(("s1", "a"),),
        facts=facts,
    )
    assert euro(assessment, "single_parent_relief", "a") == D(0)  # joint filing has no relief


def test_single_parent_relief_shared_household_is_unsupported() -> None:
    shared = _parent({"k1": "2020-05-10"})
    shared = shared.model_copy(
        update={"facts": (*shared.facts, *build(facts={"hh.shared_household": True}).facts)}
    )
    assert status(shared, "single_parent_relief", "a") == "unsupported"


def test_total_income_subtracts_single_parent_relief() -> None:
    assert euro(_parent({"k1": "2020-05-10"}), "total_income") == D(34510)  # 40000 - 1230 - 4260


def _routes(**facts: object):  # type: ignore[no-untyped-def]
    return salaried(50000, facts={"src.s1.commuting_routes": 2, **facts})


def test_more_than_twenty_routes_are_not_supported() -> None:
    a = salaried(50000, facts={"src.s1.commuting_routes": 21})  # sanity limit of 20 exceeded
    assert status(a, "commuting_allowance", "a") == "unsupported"


def test_two_routes_add_up_with_one_cap() -> None:
    # route 1: 60 km x 150 d x 0.38 = 3,420; route 2: 40 km x 100 d x 0.38 = 1,520; 4,940 -> cap 4,500
    a = _routes(
        **{
            "src.s1.route_1_km": 60,
            "src.s1.route_1_days": 150,
            "src.s1.route_2_km": 40,
            "src.s1.route_2_days": 100,
        }
    )
    assert euro(a, "commuting_allowance", "a") == D(4500)


def test_route_with_own_car_is_outside_the_cap() -> None:
    # route 1 (public) 60 x 150 x 0.38 = 3,420 (cap 4,500 not reached); route 2 (car) 60 x 150 = 3,420
    a = _routes(
        **{
            "src.s1.route_1_km": 60,
            "src.s1.route_1_days": 150,
            "src.s1.route_2_km": 60,
            "src.s1.route_2_days": 150,
            "src.s1.route_2_own_car": True,
        }
    )
    assert euro(a, "commuting_allowance", "a") == D(6840)


def test_cap_applies_to_non_car_routes_only() -> None:
    # public routes 60 x 200 x 0.38 = 4,560 -> cap 4,500; car route 10 x 100 x 0.38 = 380
    a = _routes(
        **{
            "src.s1.route_1_km": 60,
            "src.s1.route_1_days": 200,
            "src.s1.route_2_km": 10,
            "src.s1.route_2_days": 100,
            "src.s1.route_2_own_car": True,
        }
    )
    assert euro(a, "commuting_allowance", "a") == D(4880)  # 4,500 + 380


def test_actual_public_transport_costs_replace_a_smaller_allowance() -> None:
    # allowance 20 x 200 x 0.38 = 1,520; actual public transport costs 1,800 exceed it
    a = _routes(
        **{
            "src.s1.route_1_km": 20,
            "src.s1.route_1_days": 200,
            "src.s1.route_2_km": 0,
            "src.s1.route_2_days": 0,
            "src.s1.public_transport_costs": 1800,
        }
    )
    assert euro(a, "commuting_allowance", "a") == D(1800)


def test_actual_public_transport_costs_below_the_allowance_do_not_count() -> None:
    # allowance 1,520 > actual costs 1,000
    a = _routes(
        **{
            "src.s1.route_1_km": 20,
            "src.s1.route_1_days": 200,
            "src.s1.route_2_km": 0,
            "src.s1.route_2_days": 0,
            "src.s1.public_transport_costs": 1000,
        }
    )
    assert euro(a, "commuting_allowance", "a") == D(1520)


def test_actual_public_transport_costs_are_not_capped_at_4500() -> None:
    # allowance capped at 4,500 (60 km x 200 d); actual costs 5,200 > 4,500 are allowed in full
    a = salaried(
        50000,
        facts={
            "src.s1.commuting_km": 60,
            "src.s1.commuting_days": 200,
            "src.s1.public_transport_costs": 5200,
        },
    )
    assert euro(a, "commuting_allowance", "a") == D(5200)


def test_mixing_route_keys_with_single_route_keys_is_not_supported() -> None:
    a = _routes(
        **{
            "src.s1.route_1_km": 20,
            "src.s1.route_1_days": 200,
            "src.s1.route_2_km": 0,
            "src.s1.route_2_days": 0,
            "src.s1.commuting_km": 10,
        }
    )
    assert status(a, "commuting_allowance", "a") == "unsupported"


def test_route_facts_are_required_for_each_route() -> None:
    assert status(_routes(**{"src.s1.route_1_km": 20}), "commuting_allowance", "a") == "incomplete"
