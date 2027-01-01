"""Pensions from abroad (Anlage R-AUS): how the tax treaty assigns them.

Spec: docs/engine/e3p-pensions-other.md.

A foreign pension is a normal pension source with the additional facts
  src.<id>.pension_abroad                true: paid from another state
  src.<id>.pension_abroad_state          the state that pays it
  src.<id>.pension_abroad_method         what the treaty says, stated by the person: "only_germany", "exempt"
                                         (only the other state taxes, progression clause), "credit" (both may
                                         tax; also without a treaty) or "unknown" (refused)
  src.<id>.pension_abroad_tax_paid       tax of the other state that can be credited (credit)
  src.<id>.pension_abroad_insurance      insurance contributions on an exempt pension were entered (refused)
  src.<id>.pension_abroad_lump_sum       a one-off payment or arrears for earlier years are in it (refused)
  src.<id>.pension_foreign_currency      paid in another currency
  src.<id>.pension_adjustment            regular increases since the tax-free part was fixed, in euro
The taxable part follows the German rules for every kind (BMF 19.08.2013, Rz. 190: foreign institutions too).
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import ZERO, fraction_of, total
from steuerkern.nodes._country import listed_state
from steuerkern.nodes.assets import costs_and_union_fees, money

METHODS = ("only_germany", "exempt", "credit")
KINDS = ("statutory", "annuity", "temporary", "payout")


@dataclass(frozen=True, slots=True)
class CreditedPension:
    """A pension that the other state taxed and Germany taxes too, with its income by German rules."""

    state: str
    tax_paid: Euro
    income: Euro


def treaty_method(c: Calc, sid: str) -> str:
    """`domestic` or the method the person stated for a foreign pension; refuses what is not settled."""
    if not c.flag(f"src.{sid}.pension_abroad", False):
        return "domestic"
    if c.text(f"src.{sid}.pension_kind") not in KINDS:
        raise c.unsupported(
            "foreign_pension_kind",
            f"Source {sid}: the lines Nr. 2 and Nr. 4 of a German payout notice do not exist for a pension "
            "from abroad",
            f"src.{sid}.pension_kind",
        )
    key = f"src.{sid}.pension_abroad_method"
    method = c.text(key)
    if method == "unknown":
        raise c.unsupported(
            "foreign_pension_treaty_unknown",
            f"{key}: which state may tax the pension follows from the tax treaty and is not decided here",
            key,
        )
    if method not in METHODS:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    if c.flag(f"tp.{owner}.lives_abroad", False) or c.flag(f"tp.{owner}.part_year_residence", False):
        raise c.unsupported(
            "foreign_pension_residence",
            "A foreign pension in a year with a residence abroad: enter it as foreign income (outside)",
            f"src.{sid}.pension_abroad",
        )
    if c.flag(f"src.{sid}.pension_abroad_lump_sum"):
        raise c.unsupported(
            "foreign_pension_lump_sum",
            "One-off payments and arrears for several years from abroad may be extraordinary income (§ 34 "
            "EStG) and are not supported",
            f"src.{sid}.pension_abroad_lump_sum",
        )
    if method == "exempt" and c.flag(f"src.{sid}.pension_abroad_insurance"):
        raise c.unsupported(
            "foreign_pension_insurance",
            "Insurance contributions related to tax-exempt income are not deductible (§ 10 Abs. 2 Satz 1 "
            "Nr. 1 EStG): leave them out of the contributions",
            f"src.{sid}.pension_abroad_insurance",
        )
    return method


def foreign_currency_adjustment(c: Calc, sid: str) -> Euro | None:
    """Regular increases in the annual amount of a pension in another currency, None for euro."""
    if not c.flag(f"src.{sid}.pension_abroad", False):
        return None
    if not c.flag(f"src.{sid}.pension_foreign_currency"):
        return None
    return money(c, f"src.{sid}.pension_adjustment", None)


@node("exempt_pension_income", entity="taxpayer", citation="§ 32b Abs. 1 Satz 1 Nr. 3 EStG")
def exempt_pension_income(c: Calc) -> Euro:
    """Foreign pensions that a treaty exempts, by German rules after costs: they only raise the tax rate."""
    exempt = [s for s in _sources(c, c.entity_id) if treaty_method(c, s) == "exempt"]
    if not exempt:
        return ZERO
    return total(c.get("pension_taxable_part", s) for s in exempt) - c.get("pension_expenses").exempt


def _sources(c: Calc, tid: str) -> tuple[str, ...]:
    return c.assessment.sources_of(tid, "pension")


def treaty_states(c: Calc, tid: str) -> set[str]:
    """States of the foreign pensions with a treaty method that also exists for foreign income items."""
    return {_state(c, sid) for sid in _sources(c, tid) if treaty_method(c, sid) in ("exempt", "credit")}


def _state(c: Calc, sid: str) -> str:
    key = f"src.{sid}.pension_abroad_state"
    return listed_state(c, c.text(key), key)


def pension_costs(c: Calc, sid: str) -> tuple[Euro, Euro]:
    """Costs of one pension that compete with the lump sum, and its union fees beside it (§ 9a Satz 3)."""
    return costs_and_union_fees(c, f"src.{sid}.pension_costs", f"src.{sid}.pension_union_fees")


def credited_pensions(c: Calc, tid: str) -> dict[str, CreditedPension]:
    """Pensions with a foreign tax to credit (§ 34c Abs. 1), by source.

    Their income is the taxable part minus their own costs; where the lump sum is deducted, its part in
    proportion of the taxable parts counts instead (as R 34c Abs. 3 Satz 4 EStR does for wages).
    """
    credited = [s for s in _sources(c, tid) if treaty_method(c, s) == "credit"]
    if not credited:
        return {}
    expenses = c.get("pension_expenses", tid)
    result = {}
    for sid in credited:
        part = c.get("pension_taxable_part", sid)
        costs, unions = pension_costs(c, sid)
        if expenses.lump_sum and part > ZERO:
            costs = fraction_of(
                expenses.pensions - expenses.union_fees,
                part.betrag,
                expenses.pension_parts.betrag,
                ab_cent("§ 9a Satz 1 Nr. 3 EStG (shared in proportion of the taxable parts)"),
            )
        result[sid] = CreditedPension(
            _state(c, sid),
            money(c, f"src.{sid}.pension_abroad_tax_paid", None),
            max(ZERO, part - costs - unions),
        )
    return result
