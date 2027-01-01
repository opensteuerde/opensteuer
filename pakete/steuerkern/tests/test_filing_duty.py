"""Duty to file: § 25 Abs. 3 EStG, § 56 EStDV, § 46 Abs. 2 EStG."""

from __future__ import annotations

from typing import Any

import pytest
from builders import build, couple, single, value, with_carryforwards
from steuerkern.engine import Status
from steuerkern.model import Assessment
from steuerkern.nodes.filing_duty import FilingDuty
from steuerkern.regeln import lade_regeljahr

ALONE = ("§ 56 Satz 1 Nr. 2 Buchst. a EStDV",)
TOGETHER = ("§ 56 Satz 1 Nr. 1 Buchst. a EStDV",)
VOLUNTARY = FilingDuty("voluntary")


def duty(case: Assessment) -> FilingDuty:
    result = value(case, "filing_duty")
    assert result.status == Status.COMPLETE, (result.missing, result.reason)
    found: FilingDuty = result.value
    return found


def free(year: int) -> int:
    bound = lade_regeljahr(year).einkommensteuer.zonen[0].bis
    assert bound is not None
    return int(bound)


def profits(*amounts: int, year: int = 2026, filing: str = "single", **facts: Any) -> Assessment:
    """One self-employed person for each amount."""
    people = ("a", "b")[: len(amounts)]
    given = {f"tp.{person}.birth_date": "1985-01-01" for person in people}
    given |= {f"src.{person}1.profit": str(amount) for person, amount in zip(people, amounts, strict=True)}
    return build(
        year=year,
        filing=filing,
        taxpayers=people,
        other_sources=tuple((f"{person}1", person, "self_employed") for person in people),
        facts=given | facts,
    )


def pensioner(annual: int, *, year: int = 2026) -> Assessment:
    """Pension since 2015: 70 % are taxed in the first full year, the rest is a fixed exempt amount."""
    facts = {
        "tp.a.birth_date": "1950-05-20",
        "src.r1.pension_kind": "statutory",
        "src.r1.pension_annual": str(annual),
        "src.r1.pension_start_year": 2015,
        "src.r1.pension_exempt_amount": "4000",
    }
    return build(year=year, other_sources=(("r1", "a", "pension"),), facts=facts)


@pytest.mark.parametrize("year", [2023, 2024, 2025, 2026])
def test_self_employed_at_and_above_the_basic_allowance(year: int) -> None:
    assert duty(profits(free(year), year=year)) == VOLUNTARY
    assert duty(profits(free(year) + 1, year=year)) == FilingDuty("must", ALONE)
    assert duty(profits(-3000, year=year)) == VOLUNTARY


@pytest.mark.parametrize("year", [2023, 2024, 2025, 2026])
def test_pensioner_just_below_and_just_above(year: int) -> None:
    # 4,000 EUR are exempt and 102 EUR the lump sum of § 9a Satz 1 Nr. 3 EStG.
    edge = free(year) + 4000 + 102
    assert duty(pensioner(edge, year=year)) == VOLUNTARY
    assert duty(pensioner(edge + 1, year=year)) == FilingDuty("must", ALONE)


@pytest.mark.parametrize("year", [2023, 2026])
def test_couples_have_twice_the_allowance(year: int) -> None:
    twice = 2 * free(year)
    assert duty(profits(twice, 0, year=year, filing="joint")) == VOLUNTARY
    assert duty(profits(twice - 500, 501, year=year, filing="joint")) == FilingDuty("must", TOGETHER)


def test_a_loss_carried_forward_obliges_everybody() -> None:
    must = FilingDuty("must", ("§ 56 Satz 2 EStDV",))
    assert duty(with_carryforwards(profits(100), ("a", "loss_10d", 1))) == must
    assert duty(with_carryforwards(single(30000, wage_tax="5000"), ("a", "loss_10d", 800))) == must
    # Losses from shares and large donations are no loss under § 10d.
    assert duty(with_carryforwards(profits(100), ("a", "capital_loss_shares", 900))) == VOLUNTARY
    assert duty(with_carryforwards(profits(100), ("a", "large_donation", 900))) == VOLUNTARY
    assert duty(with_carryforwards(profits(100), ("a", "loss_10d", 0))) == VOLUNTARY


def test_employees_follow_section_46_whatever_they_earn() -> None:
    assert duty(single(90000, wage_tax="25000")) == VOLUNTARY
    beside: dict[str, Any] = {"other_sources": (("b1", "a", "self_employed"),), "wage_tax": "9000"}
    assert duty(single(40000, facts={"src.b1.profit": "410"}, **beside)) == VOLUNTARY
    must = FilingDuty("must", ("§ 46 Abs. 2 Nr. 1 EStG",))
    assert duty(single(40000, facts={"src.b1.profit": "411"}, **beside)) == must
    benefit = {"tp.a.benefit_parental": "411"}
    assert duty(single(40000, facts=benefit, wage_tax="9000")) == must


def test_couples_with_wages_and_class_five() -> None:
    taxed = {"src.s1.wage_tax": "4000", "src.s2.wage_tax": "3000"}
    assert duty(couple(40000, 20000, facts=taxed)) == FilingDuty("must", ("§ 46 Abs. 2 Nr. 3a EStG",))
    assert duty(couple(40000, 20000, classes=("4", "4"), facts=taxed)) == VOLUNTARY


def test_wages_without_wage_tax_above_the_allowance_are_open() -> None:
    assert duty(single(free(2026) - 2000)) == VOLUNTARY
    assert duty(single(free(2026) + 2000)) == FilingDuty("unknown", doubt="no_wage_tax")


def test_spouses_apart_are_open_without_wages_and_follow_section_46_with_them() -> None:
    assert duty(profits(50000, filing="separate")) == FilingDuty("unknown", doubt="separate")
    assert duty(profits(100, filing="separate")) == FilingDuty("unknown", doubt="separate")
    assert duty(single(40000, wage_tax="9000", filing="separate")) == VOLUNTARY


def test_spouses_apart_have_the_threshold_of_couples() -> None:
    # § 46 Abs. 2 Nr. 4: 25,998 EUR in 2026 for spouses who meet § 26 Abs. 1, 13,614 EUR for all others.
    card = {"src.s1.allowance_on_card": True}
    below = {"facts": card, "wage_tax": "1000"}
    assert duty(single(20000, filing="separate", **below)) == VOLUNTARY  # type: ignore[arg-type]
    assert duty(single(20000, **below)).state == "must"  # type: ignore[arg-type]
    assert duty(single(30000, filing="separate", **below)).state == "must"  # type: ignore[arg-type]


def test_nobody_without_a_home_here_is_told_that_it_is_voluntary() -> None:
    abroad = {"tp.a.lives_abroad": True, "tp.a.limited_liability": True}
    assert duty(profits(50000, **abroad)) == FilingDuty("unknown", doubt="abroad")


def test_capital_income_at_the_flat_rate_is_left_out_and_untaxed_interest_obliges() -> None:
    capital = {"tp.a.capital_income": "9000", "tp.a.capital_tax_withheld": "2000"}
    assert duty(profits(free(2026) - 100, **capital)) == VOLUNTARY
    untaxed = {**capital, "tp.a.cap_without_withholding": True}
    assert duty(profits(100, **untaxed)) == FilingDuty("must", ("§ 32d Abs. 3 EStG",))


def test_two_jobs_need_the_answer_about_the_letter_s() -> None:
    second = {"src.s2.gross_wage": "5000", "src.s2.tax_class": "1", "src.s2.wage_tax": "300"}
    jobs = {"tp.a.concurrent_employment": False, **second}
    two: dict[str, Any] = {"sources": (("s1", "a"), ("s2", "a")), "wage_tax": "4000"}
    open_question = value(single(30000, facts=jobs, **two), "filing_duty")
    assert (open_question.status, open_question.missing) == (
        Status.INCOMPLETE,
        ("tp.a.bonus_without_earlier_wages",),
    )
    answered = {**jobs, "tp.a.bonus_without_earlier_wages": False}
    assert duty(single(30000, facts=answered, **two)) == VOLUNTARY
    letter = {**jobs, "tp.a.bonus_without_earlier_wages": True}
    assert duty(single(30000, facts=letter, **two)) == FilingDuty("must", ("§ 46 Abs. 2 Nr. 5a EStG",))


def test_a_missing_answer_is_named() -> None:
    case = build(facts={"tp.a.birth_date": "1985-01-01"}, other_sources=(("b1", "a", "self_employed"),))
    result = value(case, "filing_duty")
    assert (result.status, result.missing) == (Status.INCOMPLETE, ("src.b1.profit",))
