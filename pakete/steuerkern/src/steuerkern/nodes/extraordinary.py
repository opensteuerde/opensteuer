"""Extraordinary income of § 34 Abs. 2 EStG (the tariff itself is `tax.five_year_tax`).

The payments need Zusammenballung (the whole amount in one year, raising the income of that year), answered
in `src.<id>.extraordinary_concentrated` (`profit_extraordinary_concentrated` for business sources).
Supported: compensation (§ 24 Nr. 1, Abs. 2 Nr. 2) and pay for several years (Nr. 4) from employment
(`src.<id>.severance`, `multi_year_wage`, both contained in the gross wage) and from business or
self-employed profit or a farm (`src.<id>.profit_extraordinary`, contained in the profit). Disposal gains
(Nr. 1, Abs. 3) come from `nodes/disposal.py`, benefits for several years (§ 19 Abs. 2) from
`nodes/service_pensions.py`. Usage fees and interest (Nr. 3) and back payments of statutory pensions have no
input; the start check refuses them. See docs/engine/e3e-extraordinary-and-capital.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, total
from steuerkern.nodes._home_office import KINDS
from steuerkern.nodes._wage_certificate import gross_wage, reduced_wages
from steuerkern.nodes.participations import participations_of


def _employment(c: Calc, tid: str) -> Euro:
    gross = ZERO
    direct = ZERO
    for sid in c.assessment.sources_of(tid, "employment"):
        severance = c.amount(f"src.{sid}.severance", ZERO)
        several_years = c.amount(f"src.{sid}.multi_year_wage", ZERO)
        costs = c.amount(f"src.{sid}.extraordinary_costs", ZERO)
        amount = severance + several_years
        if severance < ZERO or several_years < ZERO or costs < ZERO or costs > amount:
            raise c.unsupported(
                "severance_amounts_contradict",
                f"Source {sid}: severance, pay for several years and their costs must not be negative, "
                "and the costs not higher than the payments",
                f"src.{sid}.severance",
            )
        if reduced_wages(c, sid) > amount:
            raise c.unsupported(
                "reduced_wages_unexplained",
                f"Source {sid}: the certificate shows more pay taxed at the reduced rate than severance and "
                "pay for several years were entered",
                f"src.{sid}.severance",
            )
        if amount == ZERO:
            continue
        wage = gross_wage(c, sid) - c.amount(f"src.{sid}.service_pension_gross", ZERO)
        if c.flag(f"src.{sid}.service_pension_one_off", False):
            wage = wage - c.amount(f"src.{sid}.service_pension_multi_year", ZERO)
        if amount > wage:
            raise c.unsupported(
                "severance_amounts_contradict",
                f"Source {sid}: severance and pay for several years must be contained in the gross wage",
                f"src.{sid}.severance",
            )
        if c.flag(f"src.{sid}.extraordinary_concentrated"):
            gross = gross + amount
            direct = direct + costs
    if gross == ZERO:
        return ZERO
    ordinary = c.get("wages", tid) - gross
    other_expenses = c.get("work_expenses", tid) - direct
    return max(ZERO, gross - direct - max(ZERO, other_expenses - ordinary))


def _business(c: Calc, tid: str) -> Euro:
    result = ZERO
    for kind in KINDS:
        for sid in c.assessment.sources_of(tid, kind):
            amount = c.amount(f"src.{sid}.profit_extraordinary", ZERO)
            if amount < ZERO:
                raise c.unsupported(
                    "negative_amount",
                    f"src.{sid}.profit_extraordinary must not be negative",
                    f"src.{sid}.profit_extraordinary",
                )
            if amount != ZERO and c.flag(f"src.{sid}.profit_extraordinary_concentrated"):
                result = result + amount
    return result + total(entry.extraordinary for entry in participations_of(c, tid, *KINDS))


@node("extraordinary_income_own", entity="taxpayer", citation="§ 34 Abs. 2 Nr. 1, 2 und 4 EStG")
def extraordinary_income_own(c: Calc) -> Euro:
    """Extraordinary income of the taxpayer that gets the five-year rule.

    Employment: the payments minus their direct costs; other work expenses (or the lump sum) that the
    ordinary wages do not cover also reduce them. Payments without concentration in one year are taxed
    normally. Business: the stated part of the profit and disposal gains without the reduced rate.
    """
    disposals = c.get("disposal_five_year_income")
    pensions = c.get("service_pension_extraordinary")
    return _employment(c, c.entity_id) + pensions + _business(c, c.entity_id) + disposals


@node("extraordinary_income", citation="§ 34 Abs. 1 Satz 1 EStG")
def extraordinary_income(c: Calc) -> Euro:
    """All extraordinary income of the assessment; spouses assessed jointly are taken together."""
    return total(c.get("extraordinary_income_own", tid) for tid in c.assessment.taxpayer_ids())
