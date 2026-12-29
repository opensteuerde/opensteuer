"""Several assessment years in a row: carry-forwards roll forward, carrybacks go into earlier years.

`calculate_years` computes consecutive years of the same taxpayers. Loss amounts and the total income of
a year do not depend on carry-forwards or carrybacks, so one pass in front is enough: it fixes how much of
each loss is carried back (nearest year first, one cap for both years, older loss years first, § 10d
Abs. 1 EStG) and then each year is computed in ascending order with its opening balances.
See docs/engine/e1c-carryforwards.md.
"""

from __future__ import annotations

import dataclasses
import itertools
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from steuerkern.calculation import TaxResult, calculate
from steuerkern.engine import Engine, NotSupported, Refusal, Status
from steuerkern.geld import Euro
from steuerkern.losses import split_pro_rata
from steuerkern.model import Assessment, Carryforward, Fact, ResolvedFact, resolve_facts
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr

__all__ = ["Carryback", "CarrybackHint", "CarryforwardDifference", "YearsResult", "calculate_years"]

ZERO = Euro(0)


@dataclass(frozen=True, slots=True)
class Carryback:
    """A loss amount carried back from `loss_year` into `target_year` (a year of the calculation)."""

    loss_year: int
    target_year: int
    amount: Euro


@dataclass(frozen=True, slots=True)
class CarrybackHint:
    """A loss that may be carried back into a year that is not part of the calculation.

    `amount` is the part of the loss that could go there; it is not deducted anywhere. The user can apply
    for an amendment of the notice of `target_year` (§ 10d Abs. 1 Satz 4 EStG) or waive the carryback.
    """

    loss_year: int
    target_year: int
    amount: Euro
    reason: str


@dataclass(frozen=True, slots=True)
class CarryforwardDifference:
    """The opening balance of the input differs from the one computed from the previous year."""

    year: int
    taxpayer_id: str
    pot: str
    computed: Euro
    given: Euro
    given_origin: str


@dataclass(frozen=True, slots=True)
class YearsResult:
    results: tuple[TaxResult, ...]
    carrybacks: tuple[Carryback, ...]
    hints: tuple[CarrybackHint, ...]
    differences: tuple[CarryforwardDifference, ...]
    warnings: tuple[str, ...]


def _engine(assessment: Assessment, rules_directory: Path | None) -> Engine:
    if rules_directory is None:
        return Engine(assessment, trace=False)
    return Engine(
        assessment,
        parameters=load_parameters(assessment.year, rules_directory),
        tariff=lade_regeljahr(assessment.year, rules_directory),
        trace=False,
    )


def _cap(engine: Engine, joint: bool) -> Euro:
    parameter = engine.parameters.get("loss.carryback_cap_joint" if joint else "loss.carryback_cap")
    return Euro(parameter.value)  # type: ignore[arg-type]


def _check_chain(assessments: list[Assessment]) -> None:
    if not assessments:
        raise ValueError("At least one assessment is needed")
    for before, after in itertools.pairwise(assessments):
        if after.year != before.year + 1:
            raise ValueError("Assessments must be consecutive years in ascending order")
    ids = set(assessments[0].taxpayer_ids())
    if any(set(a.taxpayer_ids()) != ids for a in assessments):
        raise ValueError("All years must have the same taxpayer ids")


@dataclass(slots=True)
class _Plan:
    received: dict[int, Euro]
    carried: dict[tuple[int, str], Euro]
    carrybacks: list[Carryback]
    hints: list[CarrybackHint]
    differences: list[CarryforwardDifference]
    incomplete: dict[int, set[str]]
    dropped_facts: dict[int, set[str]]
    refusals: dict[int, Refusal]


def _stated_facts(a: Assessment) -> dict[str, ResolvedFact]:
    """Stated carried back amounts per key, resolved by origin priority (a conflict is kept as such)."""
    facts = tuple(f for f in a.facts if f.key.endswith(".loss_carried_back"))
    return resolve_facts(facts)


def _plan_carrybacks(assessments: list[Assessment], rules_directory: Path | None) -> _Plan:
    """Plans the carryback of every loss year (ascending): nearest year first, one cap for both years.

    A preceding year inside the chain that cannot be computed is no proof that the loss does not fit
    there (§ 10d Abs. 1 Satz 2), so the loss year becomes incomplete (target incomplete) or the case is
    not supported (other filing status, unsupported target). Targets outside the chain become hints.
    """
    engines = [_engine(a, rules_directory) for a in assessments]
    by_year = {a.year: i for i, a in enumerate(assessments)}
    gde = {a.year: e.value("total_income") for a, e in zip(assessments, engines, strict=True)}
    losses: dict[int, dict[str, Euro]] = {}
    for a, engine in zip(assessments, engines, strict=True):
        year_losses = {tid: engine.value("loss_arising", tid) for tid in a.taxpayer_ids()}
        if all(r.status <= Status.PLACEHOLDER for r in year_losses.values()):
            losses[a.year] = {tid: r.value for tid, r in year_losses.items()}
    remaining = {y: max(ZERO, r.value) for y, r in gde.items() if r.status <= Status.PLACEHOLDER}
    plan = _Plan({}, {}, [], [], [], {}, {}, {})
    for a, engine in zip(assessments, engines, strict=True):
        year_losses = losses.get(a.year)
        if year_losses is None:
            continue
        loss = ZERO
        for amount in year_losses.values():
            loss = loss + amount
        if loss == ZERO or a.claim("waive_loss_carryback") is not None:
            continue
        snapshot = (dict(plan.received), dict(remaining), len(plan.carrybacks), len(plan.hints))
        try:
            joint = a.filing == "joint"
            cap = _cap(engine, joint)
            stated = _stated_facts(a)
            if any(r.conflict for r in stated.values()):
                raise NotSupported(
                    "loss_carried_back_invalid",
                    f"Loss {a.year}: conflicting statements of the carried back amount",
                    next(key for key, r in stated.items() if r.conflict),
                )
            notice = any(r.origin == "assessment_notice" for r in stated.values())
            stated_total = ZERO
            for r in stated.values():
                stated_total = stated_total + Euro(str(r.value))
            booking = stated_total if notice else min(loss, cap)
            left, cap_left = booking, cap
            booked = ZERO
            for target in (a.year - 1, a.year - 2):
                if left <= ZERO or cap_left <= ZERO:
                    break
                index = by_year.get(target)
                if index is None:
                    plan.hints.append(
                        CarrybackHint(
                            a.year,
                            target,
                            min(left, cap_left),
                            "the year is not part of the calculation; apply for an amendment of its notice",
                        )
                    )
                    continue
                target_result = gde[target]
                if assessments[index].filing != a.filing:
                    raise NotSupported(
                        "loss_carryback_other_filing",
                        f"Loss {a.year}: year {target} has another filing status, carryback not supported",
                    )
                if target_result.status == Status.INCOMPLETE:
                    plan.incomplete.setdefault(a.year, set()).update(target_result.missing)
                    break
                if target_result.status != Status.COMPLETE and target_result.status != Status.PLACEHOLDER:
                    raise NotSupported(
                        "loss_carryback_year_refused",
                        f"Loss {a.year}: total income of year {target} is not supported",
                    )
                amount = min(left, cap_left, remaining[target])
                if amount > ZERO:
                    plan.received[target] = plan.received.get(target, ZERO) + amount
                    remaining[target] = remaining[target] - amount
                    plan.carrybacks.append(Carryback(a.year, target, amount))
                    left = left - amount
                    cap_left = cap_left - amount
                    booked = booked + amount
            if plan.incomplete.get(a.year):
                continue
            if notice:
                if booked < stated_total:
                    raise NotSupported(
                        "loss_carried_back_invalid",
                        f"Loss {a.year}: the carryback from the notice cannot be booked completely",
                        next(iter(stated)),
                    )
                continue
            shares = split_pro_rata(booked, [year_losses[tid] for tid in a.taxpayer_ids()])
            for tid, share in zip(a.taxpayer_ids(), shares, strict=True):
                plan.carried[(a.year, tid)] = share
                key = f"tp.{tid}.loss_carried_back"
                if key in stated:
                    given = Euro(str(stated[key].value))
                    plan.dropped_facts.setdefault(a.year, set()).add(key)
                    if given != share:
                        plan.differences.append(
                            CarryforwardDifference(
                                a.year, tid, "loss_carried_back", share, given, str(stated[key].origin)
                            )
                        )
        except NotSupported as error:
            plan.received, remaining = snapshot[0], snapshot[1]
            del plan.carrybacks[snapshot[2] :]
            del plan.hints[snapshot[3] :]
            plan.refusals[a.year] = error.refusal
    return plan


def _with_openings(
    assessment: Assessment, previous: TaxResult | None, differences: list[CarryforwardDifference]
) -> tuple[Assessment, str | None]:
    own: dict[tuple[str, str], list[Carryforward]] = {}
    for entry in assessment.carryforwards:
        own.setdefault((entry.taxpayer_id, entry.pot), []).append(entry)
    if previous is None:
        return assessment, None
    if previous.carryforwards is None:
        return assessment, f"year {assessment.year - 1}: carry-forwards could not be determined, not rolled"
    computed = {(e.taxpayer_id, e.pot): e for e in previous.carryforwards}
    entries: list[Carryforward] = []
    for key in sorted(set(own) | set(computed)):
        given = own.get(key)
        calc = computed.get(key)
        if given:
            entries.extend(given)
            given_sum = sum((Decimal(e.amount) for e in given), Decimal(0))
            calc_amount = Decimal(calc.amount) if calc else Decimal(0)
            if given_sum != calc_amount:
                differences.append(
                    CarryforwardDifference(
                        assessment.year, key[0], key[1], Euro(calc_amount), Euro(given_sum), given[0].origin
                    )
                )
        elif calc:
            entries.append(calc)
    return assessment.model_copy(update={"carryforwards": tuple(entries)}), None


def calculate_years(
    assessments: list[Assessment], *, trace: bool = True, rules_directory: Path | None = None
) -> YearsResult:
    """Computes consecutive years, rolling carry-forwards forward and carrying losses back.

    Opening balances of the input always win over the computed ones; a different computed value is listed
    in `differences` (for example a separate finding of the tax office). Losses that may go to years
    outside the list are reported in `hints` and not deducted anywhere.
    """
    ordered = list(assessments)
    _check_chain(ordered)
    plan = _plan_carrybacks(ordered, rules_directory)
    received, carried = plan.received, plan.carried
    differences = plan.differences
    warnings: list[str] = []
    results: list[TaxResult] = []
    previous: TaxResult | None = None
    for assessment in ordered:
        extra: list[Fact] = []
        if assessment.year in received:
            extra.append(
                Fact(
                    key="hh.loss_carryback_received",
                    value=str(received[assessment.year].betrag),
                    origin="previous_year",
                )
            )
        for tid in assessment.taxpayer_ids():
            if (assessment.year, tid) in carried:
                extra.append(
                    Fact(
                        key=f"tp.{tid}.loss_carried_back",
                        value=str(carried[(assessment.year, tid)].betrag),
                        origin="previous_year",
                    )
                )
        dropped = plan.dropped_facts.get(assessment.year, set())
        kept = tuple(f for f in assessment.facts if f.key not in dropped)
        prepared = assessment.model_copy(update={"facts": kept + tuple(extra)})
        prepared, warning = _with_openings(prepared, previous, differences)
        if warning:
            warnings.append(warning)
        previous = calculate(prepared, trace=trace, rules_directory=rules_directory)
        if assessment.year in plan.refusals:
            previous = dataclasses.replace(
                previous,
                status=Status.UNSUPPORTED,
                refusals=(*previous.refusals, plan.refusals[assessment.year]),
                carryforwards=None,
            )
        elif assessment.year in plan.incomplete:
            previous = dataclasses.replace(
                previous,
                status=max(previous.status, Status.INCOMPLETE),
                missing=tuple(sorted(set(previous.missing) | plan.incomplete[assessment.year])),
                carryforwards=None,
            )
        results.append(previous)
    return YearsResult(
        results=tuple(results),
        carrybacks=tuple(plan.carrybacks),
        hints=tuple(plan.hints),
        differences=tuple(differences),
        warnings=tuple(warnings),
    )
