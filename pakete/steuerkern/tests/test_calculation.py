"""The public entry point `calculate`: result structure, status, gaps and trace."""

from __future__ import annotations

from builders import couple, single
from steuerkern import TaxResult, calculate
from steuerkern.calculation import RESULT_NODES
from steuerkern.engine import Status
from steuerkern.geld import Euro


def test_complete_result_has_every_node() -> None:
    result = calculate(single(50000, wage_tax="10000"))
    assert isinstance(result, TaxResult)
    assert result.status == Status.COMPLETE
    assert set(result.values) == set(RESULT_NODES)
    assert result.missing == ()
    assert result.unsupported == ()
    assert result.values["assessed_income_tax"] == Euro("10548")  # BMF 2026, taxable 50,000
    assert result.values["balance"].income_tax == Euro("548")  # 10,548 - 10,000 withheld


def test_incomplete_result_lists_all_missing_keys_and_keeps_computable_nodes() -> None:
    from builders import salaried

    result = calculate(salaried(51266, facts={"src.s1.tax_class": "1"}))
    assert result.status == Status.INCOMPLETE
    assert result.missing == ("src.s1.wage_tax", "tp.a.church_member")  # sorted
    assert result.values["taxable_income"] == Euro("50000")  # does not depend on the missing facts
    assert "balance" not in result.values
    assert "church_tax" not in result.values


def test_unsupported_result_gives_reasons() -> None:
    result = calculate(single(50000, facts={"hh.foreign_tax_paid": "100"}))
    assert result.status == Status.UNSUPPORTED
    assert any("foreign tax" in reason for reason in result.unsupported)
    assert len(set(result.unsupported)) == len(result.unsupported)  # each reason once


def test_placeholder_result_is_not_incomplete() -> None:
    result = calculate(single(50000, origins={"src.s1.gross_wage": "estimate"}))
    assert result.status == Status.PLACEHOLDER
    assert result.values["assessed_income_tax"] == Euro("10548")
    assert result.missing == ()


def test_worst_status_wins() -> None:
    # Missing wage tax (incomplete) and foreign tax (unsupported): unsupported is the worst.
    from builders import salaried

    result = calculate(salaried(51266, facts={"hh.foreign_tax_paid": "100"}))
    assert result.status == Status.UNSUPPORTED


def test_unchecked_parameters_are_listed_with_and_without_trace() -> None:
    assessment = single(50000, church=(True, "NW"))
    traced = calculate(assessment)
    quiet = calculate(assessment, trace=False)
    # checked: false in the rule files (pension cap rate not read, church rates without official source)
    assert traced.parameters_unchecked == (
        "church-tax.church_tax_rates",
        "provisions.health_sick_pay_reduction_rounding",
        "provisions.pension_contributions_max",
    )
    assert quiet.parameters_unchecked == traced.parameters_unchecked
    assert quiet.steps == ()
    assert quiet.values == traced.values
    assert len(traced.steps) > len(RESULT_NODES)


def test_only_pension_cap_and_rounding_are_unchecked_without_church_tax() -> None:
    assert calculate(single(50000)).parameters_unchecked == (
        "provisions.health_sick_pay_reduction_rounding",
        "provisions.pension_contributions_max",
    )


def test_joint_result() -> None:
    result = calculate(couple(72532, 30000, classes=("3", "5")))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("100000")
    assert result.values["tariff_tax"] == Euro("21096")  # BMF 2026 splitting, 100,000
    assert result.values["assessment_reason"].numbers == ("3a",)


def test_steps_carry_citations() -> None:
    result = calculate(single(50000))
    assert all(step.citation for step in result.steps)
