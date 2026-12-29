"""Church tax of a year: one or two members, cap, special church fee, change of state or membership (E3j).

The rules differ by state and denomination and come from `regeln/<year>/church-tax.yaml` (`rules_<state>`);
a state or denomination that is not listed there is refused, but only where the special rule matters. See
docs/engine/e3j-small-gaps.md.
"""

from __future__ import annotations

from typing import Any

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    church_members,
    church_rate_of_state,
    fraction_of,
    months_fact,
    surcharge_context,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._residence import residence_period
from steuerkern.nodes._wage_certificate import withheld
from steuerkern.nodes.capital import capital_shares, flat_tax_by_spouse
from steuerkern.nodes.tax import partial_income_church_addition
from steuerkern.parameters import ParameterMissing
from steuerkern.tarif import einkommensteuer_tarif

_SPLIT_NOT_STATED = 1  # church-tax.move_abroad_rule, 2: both sentences
_ALWAYS_SPLIT = 3
CENT = ab_cent("Church tax laws (cents kept)")


def _rules(c: Calc, tid: str, state: str) -> dict[str, Any] | None:
    """Rules of the state for the denomination of the taxpayer, None if no source is on file."""
    denomination = c.text(f"tp.{tid}.church_denomination")
    try:
        value = c.param(f"church-tax.rules_{state.lower()}")
    except ParameterMissing:
        return None
    rules = value.get(denomination) if isinstance(value, dict) else None
    return rules if isinstance(rules, dict) else None


def _segments(c: Calc, members: list[str]) -> list[tuple[tuple[str, ...], int]]:
    """(state of each member, months) of the liability: the current state and, after a move, the one before.

    The liability runs in full months and one twelfth of the yearly tax falls on each (for example § 2 Abs. 3
    ThürKiStG, § 5 Abs. 2 KiStG NRW). Two members need the same months.
    """
    own = []
    for tid in members:
        if c.flag(f"tp.{tid}.church_area_special", False):
            raise c.unsupported(
                "church_area_special",
                "Parishes whose church tax differs from the rest of the state",
                f"tp.{tid}.church_area_special",
            )
        current = whole_number(c, f"tp.{tid}.church_months", MONTHS_PER_YEAR, default=MONTHS_PER_YEAR)
        before = months_fact(c, f"tp.{tid}.church_months_previous_state")
        if current + before > MONTHS_PER_YEAR:
            raise c.unsupported(
                "church_months_too_many",
                f"tp.{tid}: more than 12 months of church tax liability",
                f"tp.{tid}.church_months",
            )
        state = c.text(f"tp.{tid}.state")
        previous = c.text(f"tp.{tid}.church_previous_state") if before else state
        own.append(((state, current), (previous, before)))
    if len({tuple(months for _, months in parts) for parts in own}) > 1:
        raise c.unsupported(
            "church_months_differ",
            "Church tax for spouses whose liability lasts a different number of months",
            f"tp.{members[0]}.church_months",
        )
    return [(tuple(parts[i][0] for parts in own), own[0][i][1]) for i in (0, 1) if own[0][i][1] > 0]


def _refuse_move(c: Calc, key: str) -> Exception:
    return c.unsupported(
        "church_tax_while_abroad",
        "Church tax in a year with a move to or from abroad: no rule of this state on file for this case",
        key,
    )


def _move_months(c: Calc, tid: str) -> int:
    """Months of church tax for a member who moved to or from abroad; 12 means the full yearly amount.

    The tax is not split by months if both liabilities begin or end together (the yearly tax then belongs to
    that time only), but it is split if German income of the time abroad is part of the assessment (§ 2 Abs. 7
    Satz 3 EStG; for example § 5 Abs. 2 KiStG NRW). `church-tax.move_abroad_rule`: 1 only the first sentence
    is in the law, 2 both, 3 always split. A split needs the months of the liability: they are counted only
    for the states in `church-tax.move_abroad_months`.
    """
    for key in (f"tp.{tid}.church_months", f"tp.{tid}.church_months_previous_state"):
        if c.has_fact(key):
            raise _refuse_move(c, key)
    state = f"tp.{tid}.state"
    rule = table(c, "church-tax.move_abroad_rule").get(c.text(state))
    if rule is None:
        raise _refuse_move(c, state)
    included = f"tp.{tid}.income_here_while_abroad"
    if rule != _ALWAYS_SPLIT and not c.flag(included):
        return MONTHS_PER_YEAR
    if rule == _SPLIT_NOT_STATED:
        raise _refuse_move(c, included)
    if c.text(state) not in table(c, "church-tax.move_abroad_months"):
        raise _refuse_move(c, state)
    first, last = residence_period(c, tid)
    # The liability begins with the month after the move here and ends with the month of the move away.
    begin = first.month if (first.month, first.day) == (1, 1) else first.month + 1
    return max(0, last.month + 1 - begin)


def _segments_with_move(c: Calc, members: list[str]) -> list[tuple[tuple[str, ...], int]]:
    """As `_segments`, for a year in which a member moved to or from abroad."""
    moved = [t for t in members if c.flag(f"tp.{t}.part_year_residence", False)]
    for tid in c.assessment.taxpayer_ids():
        if tid not in members and c.flag(f"tp.{tid}.church_member"):
            # Whether such a couple counts as one of two members or as a mixed one is not settled either.
            raise _refuse_move(c, f"tp.{tid}.church_member")
    if not moved:
        return _segments(c, members)
    if len(c.assessment.taxpayer_ids()) > 1:
        # Which part of the joint tax belongs to the months of one spouse is not settled by the acts read.
        raise _refuse_move(c, f"tp.{moved[0]}.part_year_residence")
    months = _move_months(c, moved[0])
    return [((c.text(f"tp.{moved[0]}.state"),), months)] if months else []


def _income_of(c: Calc, tid: str) -> Euro:
    """Sum of income of one spouse (§ 2 Abs. 3), with the capital income only where the tariff applies."""
    return (
        c.get("employment_income", tid)
        + c.get("business_profit", tid)
        + c.get("agriculture_income", tid)
        + c.get("other_income", tid)
        + c.get("rental_income", tid)
        + c.get("capital_tariff_income", tid)
        + (capital_shares(c)[tid] if c.get("capital_income_in_sum") != ZERO else ZERO)
    )


def _share(c: Calc, amount: Euro, part: Euro, whole: Euro) -> Euro:
    if whole == ZERO:
        if amount == ZERO:
            return ZERO
        raise c.unsupported(
            "church_split_without_income", "Church tax of one spouse where neither spouse has positive income"
        )
    return fraction_of(amount, part.betrag, whole.betrag, CENT)


def _fee(c: Calc, taxable: Euro) -> Euro:
    """Special church fee (besonderes Kirchgeld) of a full year for the joint taxable income."""
    result = ZERO
    for start, amount in table(c, "church-tax.special_fee_table").items():  # ascending
        if taxable >= Euro(start):
            result = Euro(amount)
    return result


def _one_member_year(c: Calc, tid: str, state: str, tariff_tax: Euro, taxable: Euro) -> Euro:
    """Yearly church tax on the tariff part when only one of two spouses is a member.

    The joint tax is split by the tax of the basic tariff on the sum of income of each spouse (Bavaria: by
    the sums of income); the cap uses the share of the joint taxable income by the sums of income. Where the
    church levies the special fee, the higher of both amounts is due.
    """
    rules = _rules(c, tid, state)
    if rules is None or "split" not in rules:
        raise c.unsupported(
            "church_rule_missing",
            "Church tax for a couple with one church member: no checked rule for this state and this church",
            f"tp.{tid}.church_denomination",
        )
    incomes = {t: max(ZERO, _income_of(c, t)) for t in c.assessment.taxpayer_ids()}
    weights = incomes
    if rules["split"] == 1:  # 1: by the tax of the basic tariff, 2: by the sums of income
        weights = {t: einkommensteuer_tarif(amount, c.tariff) for t, amount in incomes.items()}
    member_tax = _share(c, tariff_tax, weights[tid], total(weights.values()))
    result = member_tax.mal(church_rate_of_state(c, state), CENT)
    if rules["cap"] > 0:
        member_income = _share(c, taxable, incomes[tid], total(incomes.values()))
        result = min(result, member_income.mal(prozent(rules["cap"]), CENT))
    fee = _fee(c, taxable) if rules["fee"] == 1 else ZERO
    if fee <= result:
        return result
    if c.flag("hh.church_fee_special_case"):
        raise c.unsupported(
            "church_fee_special",
            "Special church fee where the marriage did not last the whole year or the spouse pays dues to "
            "another religious body under public law",
            "hh.church_fee_special_case",
        )
    return fee


def _full_year(c: Calc, members: list[str], states: tuple[str, ...], tariff_tax: Euro, taxable: Euro) -> Euro:
    """Yearly church tax on the tariff part when every taxpayer is a member.

    Spouses of different churches each owe the rate on half of the joint tax (Bavaria: on their share), which
    adds up to the rate on the whole tax. The automatic cap matters only for high incomes.
    """
    rates = {church_rate_of_state(c, state) for state in states}
    if len(rates) > 1:
        raise c.unsupported(
            "church_states_differ",
            "Church tax for spouses in states with different church tax rates",
            f"tp.{members[0]}.state",
        )
    result = tariff_tax.mal(rates.pop(), CENT)
    lowest = prozent(c.param_number("church-tax.lowest_automatic_cap"))
    if result <= taxable.mal(lowest, CENT):
        return result
    rules = [_rules(c, tid, state) for tid, state in zip(members, states, strict=True)]
    caps = {entry["cap"] for entry in rules if entry is not None}
    if None in rules or len(caps) > 1:
        raise c.unsupported(
            "church_rule_missing",
            "Church tax above the lowest cap: no checked cap for this state and church",
            f"tp.{members[0]}.church_denomination",
        )
    cap = caps.pop()
    return min(result, taxable.mal(prozent(cap), CENT)) if cap > 0 else result


def church_tax_amount(c: Calc, base: Euro, flat: Euro, taxable: Euro) -> Euro:
    """Church tax on `base` (income tax of § 51a Abs. 2 EStG, `flat` of it at the special rate of § 32d)."""
    members = church_members(c)
    if not members:
        return ZERO
    single_member = len(members) < len(c.assessment.taxpayer_ids())
    segments = _segments_with_move(c, members)
    if flat != ZERO and (len(segments) != 1 or segments[0][1] != MONTHS_PER_YEAR):
        raise c.unsupported(
            "church_part_year_capital",
            "Church tax liability for a part of the year together with capital income at the flat rate",
            f"tp.{members[0]}.church_months",
        )
    result = ZERO
    for states, months in segments:
        if single_member:
            year = _one_member_year(c, members[0], states[0], base - flat, taxable)
        else:
            year = _full_year(c, members, states, base - flat, taxable)
        result = result + fraction_of(year, months, MONTHS_PER_YEAR, CENT)
    if flat == ZERO:
        return result
    own_flat = flat_tax_by_spouse(c)[members[0]] if single_member else flat
    return result + own_flat.mal(church_rate_of_state(c, segments[0][0][0]), CENT)


@node("church_tax", citation="§ 51a EStG, church tax laws of the states")
def church_tax(c: Calc) -> Euro:
    """Church tax: the state's rate on the income tax of context `surcharge` (child allowances deducted).

    One member among two spouses, the automatic cap, the special church fee and a liability for a part of
    the year follow the rules of the state (`church_tax_amount`). A cap that needs an application to the
    church is not part of the assessment and not applied.
    A positive `church_tax_withheld` of a taxpayer who is no member contradicts the facts (NotSupported).
    """
    ids = c.assessment.taxpayer_ids()
    for source in c.assessment.sources:
        if source.kind != "employment":
            continue
        if (
            not c.flag(f"tp.{source.taxpayer_id}.church_member")
            and withheld(c, source.id, "church_tax_withheld") > ZERO
        ):
            raise c.unsupported(
                "church_tax_without_membership",
                f"src.{source.id}.church_tax_withheld is positive but tp.{source.taxpayer_id}.church_member "
                "is false (contradicting facts)",
                f"tp.{source.taxpayer_id}.church_member",
            )
    for tid in ids:
        if (
            not c.flag(f"tp.{tid}.church_member")
            and c.amount(f"tp.{tid}.capital_church_tax_withheld", ZERO) > ZERO
        ):
            raise c.unsupported(
                "church_tax_without_membership",
                f"tp.{tid}.capital_church_tax_withheld is positive but tp.{tid}.church_member is false "
                "(contradicting facts)",
                f"tp.{tid}.church_member",
            )
    if not church_members(c):
        return ZERO
    context = surcharge_context(c)
    base = c.get("church_tax_base", context=context) + partial_income_church_addition(c, context)
    taxable = max(ZERO, c.get("taxable_income", context=context) + c.get("partial_income_adjustment"))
    return church_tax_amount(c, base, c.get("capital_flat_tax", context=context), taxable)
