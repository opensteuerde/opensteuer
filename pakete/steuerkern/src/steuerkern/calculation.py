"""Public entry point: one call computes the E1a result of an assessment."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import steuerkern.nodes  # noqa: F401  (registers the nodes)
from steuerkern.engine import Engine, Refusal, Status, Step
from steuerkern.geld import Euro
from steuerkern.model import Assessment, Carryforward
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr

__all__ = ["RESULT_NODES", "TaxResult", "calculate"]

# Every one of these is evaluated, even when another fails, so that the result lists all gaps at once.
RESULT_NODES = (
    "sum_of_income",
    "total_income",
    "loss_deduction",
    "special_expenses",
    "extraordinary_burdens",
    "capital_taxable",
    "capital_flat_tax",
    "capital_tax_option",
    "progression_amount",
    "income",
    "child_allowances",
    "taxable_income",
    "tariff_tax",
    "trade_tax_reduction",
    "party_donation_reduction",
    "household_reduction",
    "energy_reduction",
    "inheritance_tax_relief",
    "child_benefit_addition",
    "assessed_income_tax",
    "solidarity_surcharge",
    "church_tax",
    "withheld_income_tax",
    "withheld_solidarity",
    "withheld_church_tax",
    "prepaid_income_tax",
    "prepaid_solidarity",
    "prepaid_church_tax",
    "mobility_premium",
    "balance",
    "employee_savings_bonus",
    "assessment_reason",
)


@dataclass(frozen=True, slots=True)
class TaxResult:
    """Result of `calculate`.

    `status` is the worst status of all result nodes. `values` holds the nodes that could be computed
    (complete or placeholder). `missing` lists fact keys that are needed and absent, `refusals` the
    reasons of nodes that raised NotSupported (`unsupported`: only their English
    details). `steps` is the derivation (empty if trace is off).
    `parameters_unchecked` lists the parameters used that are not yet checked against the source.

    Loss outputs (§ 10d): `loss_arising` is the loss of the year per taxpayer id and
    `loss_available_for_carryback` the part that can be carried back (capped). `carryforwards` holds the
    balances at the end of the year (origin previous_result, amounts above 0 only) for the next year; it is
    None when a closing balance could not be determined (see `missing` and `refusals`).
    """

    status: Status
    values: dict[str, Any]
    missing: tuple[str, ...]
    refusals: tuple[Refusal, ...]
    steps: tuple[Step, ...] = field(default_factory=tuple)
    parameters_unchecked: tuple[str, ...] = ()
    loss_arising: dict[str, Euro] = field(default_factory=dict)
    loss_available_for_carryback: Euro | None = None
    carryforwards: tuple[Carryforward, ...] | None = None

    @property
    def unsupported(self) -> tuple[str, ...]:
        return tuple(refusal.detail for refusal in self.refusals)


_CLOSING_NODES = {
    "loss_10d": "loss_carryforward_closing",
    "large_donation": "donation_carryforward_closing",
    "capital_loss_shares": "capital_loss_shares_closing",
    "capital_loss_other": "capital_loss_other_closing",
    "other_services_22_3": "services_closing",
    "private_sales_23": "private_sales_closing",
}


def calculate(
    assessment: Assessment, *, trace: bool = True, rules_directory: Path | None = None
) -> TaxResult:
    """Computes all result nodes of the assessment.

    `rules_directory` replaces the rule directory (`regeln/`); it is meant for tests with synthetic years.
    """
    if rules_directory is None:
        engine = Engine(assessment, trace=trace)
    else:
        engine = Engine(
            assessment,
            parameters=load_parameters(assessment.year, rules_directory),
            tariff=lade_regeljahr(assessment.year, rules_directory),
            trace=trace,
        )
    values: dict[str, Any] = {}
    missing: set[str] = set()
    refusals: list[Refusal] = []
    status = Status.COMPLETE
    steps: dict[Any, Step] = {}
    for name in RESULT_NODES:
        result = engine.value(name)
        status = max(status, result.status)
        if result.status <= Status.PLACEHOLDER:
            values[name] = result.value
        missing.update(result.missing)
        if result.refusal and result.refusal not in refusals:
            refusals.append(result.refusal)
        if trace:
            for step in engine.derivation(name):
                steps.setdefault(step.ref, step)
    ids = assessment.taxpayer_ids()
    per_taxpayer: dict[str, dict[str, Euro]] = {"loss_arising": {}}
    closing: dict[tuple[str, str], Euro] = {}
    closing_ok = True
    wanted = [("loss_arising", None)] + [(node_name, pot) for pot, node_name in _CLOSING_NODES.items()]
    for node_name, pot in wanted:
        for tid in ids:
            result = engine.value(node_name, tid)
            status = max(status, result.status)
            missing.update(result.missing)
            if result.refusal and result.refusal not in refusals:
                refusals.append(result.refusal)
            if trace:
                for step in engine.derivation(node_name, tid):
                    steps.setdefault(step.ref, step)
            if result.status > Status.PLACEHOLDER:
                if pot is not None:
                    closing_ok = False
                continue
            if pot is None:
                per_taxpayer["loss_arising"][tid] = result.value
            else:
                closing[(tid, pot)] = result.value
    available = engine.value("loss_available_for_carryback")
    status = max(status, available.status)
    missing.update(available.missing)
    carryforwards: tuple[Carryforward, ...] | None = None
    if closing_ok:
        entries = {key: value.betrag for key, value in closing.items()}
        for entry in assessment.carryforwards:
            if entry.pot not in _CLOSING_NODES:
                key = (entry.taxpayer_id, entry.pot)
                entries[key] = entries.get(key, 0) + entry.amount
        carryforwards = tuple(
            Carryforward(taxpayer_id=tid, pot=pot, amount=amount, origin="previous_result")  # type: ignore[arg-type]
            for (tid, pot), amount in sorted(entries.items())
            if amount > 0
        )
    return TaxResult(
        status=status,
        values=values,
        missing=tuple(sorted(missing)),
        refusals=tuple(refusals),
        steps=tuple(steps.values()),
        parameters_unchecked=tuple(
            sorted(key for key, checked in engine.parameters_used.items() if not checked)
        ),
        loss_arising=per_taxpayer["loss_arising"],
        loss_available_for_carryback=available.value if available.status <= Status.PLACEHOLDER else None,
        carryforwards=carryforwards,
    )
