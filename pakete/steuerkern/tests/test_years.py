"""Several years: carry-forward roll, carryback into earlier years, separate findings.

SYNTHETIC TEST YEARS, NOT LAW. Only 2026 has full rules (year lock). These tests copy the 2026 rule files
into a temporary directory as the years 2027 to 2029 (year fields adjusted, all figures identical to
2026) so that chains of consecutive years can be computed. The figures of those years are invented and
must never be used for a real assessment.
"""

from __future__ import annotations

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from builders import build, employee_year, with_carryforwards
from steuerkern.engine import Status
from steuerkern.model import Claim, Fact, Holding
from steuerkern.regeln import RegelJahrFehlt, regelverzeichnis
from steuerkern.years import calculate_years

D = Decimal
SYNTHETIC_YEARS = (2027, 2028, 2029)


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    """Rule directory with the synthetic years 2027 to 2029, copied from 2026."""
    source = regelverzeichnis()
    shutil.copytree(source / "schema", tmp_path / "schema")
    for year in SYNTHETIC_YEARS:
        target = tmp_path / str(year)
        shutil.copytree(source / "2026", target)
        for file in target.glob("*.yaml"):
            text = file.read_text(encoding="utf-8")
            text = text.replace("year: 2026", f"year: {year}").replace("jahr: 2026", f"jahr: {year}")
            file.write_text(text, encoding="utf-8")
    return tmp_path


def test_real_rule_directory_has_no_synthetic_year() -> None:
    with pytest.raises(RegelJahrFehlt):
        calculate_years([employee_year(2027, 40000)])


def test_loss_rolls_into_the_next_year(rules: Path) -> None:
    # 2027: wages 2,000 and expenses 12,000 give a loss of 10,000; 2028: total income 40,000
    loss_year = employee_year(2027, 2000, expenses=12000)
    job_year = employee_year(2028, 41230)
    result = calculate_years([loss_year, job_year], rules_directory=rules)
    first, second = result.results
    assert first.carryforwards[0].amount == D(10000)  # type: ignore[index]  # nothing carried back
    assert second.values["loss_deduction"].betrag == D(10000)
    plain = calculate_years([employee_year(2028, 41230)], rules_directory=rules).results[0]
    assert second.values["taxable_income"].betrag == plain.values["taxable_income"].betrag - D(
        10000
    )  # deducted before special expenses
    assert second.carryforwards == ()
    assert result.differences == ()


def test_loss_into_years_outside_the_chain_is_reported_not_dropped(rules: Path) -> None:
    result = calculate_years([employee_year(2027, 2000, expenses=12000)], rules_directory=rules)
    assert result.carrybacks == ()
    assert [(h.target_year, h.amount.betrag) for h in result.hints] == [(2026, D(10000)), (2025, D(10000))]
    assert result.results[0].carryforwards[0].amount == D(10000)  # type: ignore[index]


def test_carryback_into_the_previous_year(rules: Path) -> None:
    # 2028 total income 20,000; 2029 loss 10,000 is carried back completely into 2028
    years = [employee_year(2028, 21230), employee_year(2029, 2000, expenses=12000)]
    result = calculate_years(years, rules_directory=rules)
    assert [(c.loss_year, c.target_year, c.amount.betrag) for c in result.carrybacks] == [
        (2029, 2028, D(10000))
    ]
    receiving, losing = result.results
    assert receiving.values["loss_deduction"].betrag == D(10000)
    assert losing.carryforwards == ()  # 10,000 - 10,000 carried back
    assert losing.values["assessed_income_tax"].betrag == D(0)
    # the 2028 hint for 2027 (outside the chain) does not exist: the loss is used up
    assert result.hints == ()


def test_carryback_priority_over_carryforward_and_recompute(rules: Path) -> None:
    # 2027 total income 30,000 with an old carry-forward of 5,000; 2028 total income 20,000;
    # 2029 loss 40,000. Nearest year first: 20,000 into 2028 (its whole total income), 20,000 into 2027.
    # In 2027 the carryback (20,000) comes first, then the old 5,000 from the remaining 10,000.
    years = [
        with_carryforwards(employee_year(2027, 31230), ("a", "loss_10d", 5000)),
        employee_year(2028, 21230),
        employee_year(2029, 2000, expenses=42000),
    ]
    result = calculate_years(years, rules_directory=rules)
    y27, y28, y29 = result.results
    assert [(c.target_year, c.amount.betrag) for c in result.carrybacks] == [
        (2028, D(20000)),
        (2027, D(20000)),
    ]
    assert y28.values["loss_deduction"].betrag == D(20000)
    assert y27.values["loss_deduction"].betrag == D(25000)  # 20,000 carryback + 5,000 carry-forward
    assert y27.carryforwards == ()
    assert y29.carryforwards == ()  # 40,000 loss - 40,000 carried back
    assert result.hints == ()


def test_carryback_without_the_old_carryforward_leaves_it_for_the_next_year(rules: Path) -> None:
    # 2027: total income 30,000 minus carryback 20,000 leaves 10,000; an old carry-forward of 15,000 uses
    # only 10,000 there and 5,000 remain for 2028 (the carryback has priority over the carry-forward).
    years = [
        with_carryforwards(employee_year(2027, 31230), ("a", "loss_10d", 15000)),
        employee_year(2028, 21230),
        employee_year(2029, 2000, expenses=42000),
    ]
    result = calculate_years(years, rules_directory=rules)
    y27, y28, _ = result.results
    assert y27.values["loss_deduction"].betrag == D(30000)  # 20,000 + 10,000
    assert y27.carryforwards[0].amount == D(5000)  # type: ignore[index]  # 15,000 - 10,000
    # 2028: the loss of 2029 took the whole total income (20,000); the 5,000 cannot be used there
    assert y28.values["loss_deduction"].betrag == D(20000)
    assert y28.carryforwards[0].amount == D(5000)  # type: ignore[index]


def test_carryback_cap_and_rest_stay_as_carryforward(rules: Path) -> None:
    # 2028 total income 3,000,000; 2029 loss 1,500,000: cap 1,000,000 is carried back, 500,000 remain
    years = [employee_year(2028, 3_001_230), employee_year(2029, 2000, expenses=1_502_000)]
    result = calculate_years(years, rules_directory=rules)
    assert [c.amount.betrag for c in result.carrybacks] == [D(1_000_000)]
    assert result.results[0].values["loss_deduction"].betrag == D(1_000_000)
    assert result.results[1].carryforwards[0].amount == D(500_000)  # type: ignore[index]


def test_waiver_keeps_the_whole_loss(rules: Path) -> None:
    waived = employee_year(2029, 2000, expenses=12000).model_copy(
        update={"claims": (Claim(kind="waive_loss_carryback"),)}
    )
    result = calculate_years([employee_year(2028, 21230), waived], rules_directory=rules)
    assert result.carrybacks == ()
    assert result.results[0].values["loss_deduction"].betrag == D(0)
    assert result.results[1].carryforwards[0].amount == D(10000)  # type: ignore[index]


def test_separate_finding_wins_and_the_difference_is_reported(rules: Path) -> None:
    years = [
        employee_year(2027, 2000, expenses=12000, carried_back=0),
        with_carryforwards(employee_year(2028, 41230), ("a", "loss_10d", 9000), origin="separate_finding"),
    ]
    result = calculate_years(years, rules_directory=rules)
    assert result.results[1].values["loss_deduction"].betrag == D(9000)  # the finding wins
    (difference,) = result.differences
    assert (difference.year, difference.pot, difference.given_origin) == (
        2028,
        "loss_10d",
        "separate_finding",
    )
    assert (difference.computed.betrag, difference.given.betrag) == (D(10000), D(9000))


def test_equal_separate_finding_is_no_difference(rules: Path) -> None:
    years = [
        employee_year(2027, 2000, expenses=12000, carried_back=0),
        with_carryforwards(employee_year(2028, 41230), ("a", "loss_10d", 10000), origin="separate_finding"),
    ]
    assert calculate_years(years, rules_directory=rules).differences == ()


def test_stated_zero_without_waiver_is_replaced_and_reported(rules: Path) -> None:
    # a partial or zero carryback is legally impossible (Satz 6 allows only the waiver as a whole)
    years = [employee_year(2028, 21230), employee_year(2029, 2000, expenses=12000, carried_back=0)]
    result = calculate_years(years, rules_directory=rules)
    assert [c.amount.betrag for c in result.carrybacks] == [D(10000)]
    assert result.results[1].carryforwards == ()
    assert [(d.pot, d.given.betrag, d.computed.betrag) for d in result.differences] == [
        ("loss_carried_back", D(0), D(10000))
    ]


def test_incomplete_year_stops_the_roll_with_a_warning(rules: Path) -> None:
    incomplete = build(year=2027)  # no facts at all
    result = calculate_years([incomplete, employee_year(2028, 41230)], rules_directory=rules)
    assert result.results[0].status == Status.INCOMPLETE
    assert result.warnings and "2027" in result.warnings[0]


def test_different_filing_status_marks_only_the_loss_year_unsupported(rules: Path) -> None:
    other = build(year=2028, filing="separate")
    result = calculate_years([other, employee_year(2029, 2000, expenses=12000)], rules_directory=rules)
    assert result.results[1].status == Status.UNSUPPORTED
    assert "filing status" in result.results[1].unsupported[-1]
    assert result.results[1].carryforwards is None
    assert result.results[0].status != Status.UNSUPPORTED  # other years still have results
    assert result.carrybacks == ()


def test_incomplete_previous_year_makes_the_loss_year_incomplete(rules: Path) -> None:
    # 2028 lacks facts: it cannot prove that the loss does not fit there, so no push into 2027
    incomplete = build(year=2028)
    result = calculate_years(
        [employee_year(2027, 41230), incomplete, employee_year(2029, 2000, expenses=12000)],
        rules_directory=rules,
    )
    loss_year = result.results[2]
    assert loss_year.status == Status.INCOMPLETE
    assert "tp.a.birth_date" in loss_year.missing or loss_year.missing
    assert result.carrybacks == ()
    assert result.results[0].values["loss_deduction"].betrag == D(0)


def test_unsupported_previous_year_marks_the_loss_year_unsupported(rules: Path) -> None:
    unsupported = employee_year(2028, 21230).model_copy(
        update={
            "holdings": (
                Holding(id="h", taxpayer_id="a", kind="fund_units", acquired=date(2020, 1, 1), cost=D(1)),
            )
        }
    )
    result = calculate_years([unsupported, employee_year(2029, 2000, expenses=12000)], rules_directory=rules)
    assert result.results[0].status == Status.UNSUPPORTED
    assert result.results[1].status == Status.UNSUPPORTED
    assert "not supported" in result.results[1].unsupported[-1]


def test_stated_carryback_of_the_user_is_replaced_and_the_difference_reported(rules: Path) -> None:
    # 2028 total income 20,000, loss 2029 40,000, user states 20,000: computed 20,000 + 20,000 into 2027
    years = [
        employee_year(2027, 31230),
        employee_year(2028, 21230),
        employee_year(2029, 2000, expenses=42000, carried_back=20000),
    ]
    result = calculate_years(years, rules_directory=rules)
    assert [(c.target_year, c.amount.betrag) for c in result.carrybacks] == [
        (2028, D(20000)),
        (2027, D(20000)),
    ]
    assert result.results[2].carryforwards == ()  # nothing vanishes
    (difference,) = result.differences
    assert (difference.year, difference.given.betrag, difference.computed.betrag) == (
        2029,
        D(20000),
        D(40000),
    )


def _as_notice(assessment):  # type: ignore[no-untyped-def]
    facts = tuple(
        f.model_copy(update={"origin": "assessment_notice"}) if f.key.endswith("loss_carried_back") else f
        for f in assessment.facts
    )
    return assessment.model_copy(update={"facts": facts})


def test_notice_carryback_is_booked_and_a_remainder_is_not_supported(rules: Path) -> None:
    notice = _as_notice(employee_year(2029, 2000, expenses=22000, carried_back=20000))
    result = calculate_years([employee_year(2028, 21230), notice], rules_directory=rules)
    assert [(c.target_year, c.amount.betrag) for c in result.carrybacks] == [(2028, D(20000))]
    assert result.results[0].values["loss_deduction"].betrag == D(20000)
    assert result.results[1].carryforwards == ()
    short = calculate_years([employee_year(2028, 11230), notice], rules_directory=rules)
    assert short.results[1].status == Status.UNSUPPORTED
    assert "cannot be booked" in short.results[1].unsupported[-1]
    assert short.carrybacks == ()  # rolled back, nothing is booked half


def test_target_without_income_gives_no_hint(rules: Path) -> None:
    # 2028 total income 0: nothing fits, and no hint for a year inside the chain
    result = calculate_years(
        [employee_year(2028, 1230), employee_year(2029, 2000, expenses=12000)], rules_directory=rules
    )
    assert all(h.target_year != 2028 for h in result.hints)


def test_chain_must_be_consecutive_and_same_taxpayers(rules: Path) -> None:
    with pytest.raises(ValueError, match="consecutive"):
        calculate_years([employee_year(2027, 1000), employee_year(2029, 1000)], rules_directory=rules)
    with pytest.raises(ValueError, match="taxpayer"):
        calculate_years(
            [employee_year(2027, 1000), build(year=2028, taxpayers=("z",))], rules_directory=rules
        )
    with pytest.raises(ValueError, match="At least one"):
        calculate_years([], rules_directory=rules)


@pytest.mark.parametrize("notice_first", [True, False])
def test_user_fact_beats_notice_in_either_order(rules: Path, notice_first: bool) -> None:
    # user 0 and notice 20,000 for the same key: the user value ranks higher, whatever the order
    base = employee_year(2029, 2000, expenses=22000)
    user = Fact(key="tp.a.loss_carried_back", value="0", origin="user")
    notice = Fact(key="tp.a.loss_carried_back", value="20000", origin="assessment_notice")
    facts = (notice, user) if notice_first else (user, notice)
    loss_year = base.model_copy(update={"facts": base.facts + facts})
    result = calculate_years([employee_year(2028, 21230), loss_year], rules_directory=rules)
    # not a notice: computed automatically (20,000), the differing user value 0 is reported
    assert [c.amount.betrag for c in result.carrybacks] == [D(20000)]
    assert [(d.given.betrag, d.given_origin) for d in result.differences] == [(D(0), "user")]


def test_conflicting_statements_are_not_supported(rules: Path) -> None:
    base = employee_year(2029, 2000, expenses=22000)
    facts = (
        Fact(key="tp.a.loss_carried_back", value="0", origin="user"),
        Fact(key="tp.a.loss_carried_back", value="5", origin="user"),
    )
    result = calculate_years(
        [employee_year(2028, 21230), base.model_copy(update={"facts": base.facts + facts})],
        rules_directory=rules,
    )
    assert result.results[1].status == Status.UNSUPPORTED
