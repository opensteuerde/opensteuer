"""What the payer of maintenance (§ 33a Abs. 1 EStG) can afford: net income, sacrifice limit (Opfergrenze) and
the share per head in a community of need.

BMF letter of 15.10.2025 (IV C 3 - S 2285/00031/001/025, from VZ 2025 on), Rn. 16 to 28. The net income takes
the taxes withheld, paid and refunded in the year, never the tax that is being assessed, so nothing here
depends on the result. Spec: docs/engine/e3r-foreign-church.md, section 1.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    capital_mode,
    children_with_claim,
    fraction_of,
    is_joint,
    months_fact,
    table,
    total,
)
from steuerkern.nodes._home_office import KINDS as PROFIT_KINDS
from steuerkern.nodes.assets import money
from steuerkern.nodes.capital import _other_of, _shares_of
from steuerkern.nodes.children import birthday
from steuerkern.nodes.foreign import abroad_items
from steuerkern.nodes.foreign_pensions import treaty_method
from steuerkern.nodes.other_income import _sales_net, _services
from steuerkern.nodes.participations import participation_credits
from steuerkern.nodes.pensions import fund_relief

RELATIONS = ("spouse", "household", "other")
CHILD_RELATIONS = ("common", "own", "none")
_PROFIT_YEARS = 3  # BMF 15.10.2025, Rn. 21: average of three years
_PERCENT = 100
_CENT = ab_cent("BMF 15.10.2025, Rn. 23, 24 (no rounding stated, cents kept)")


def _pension_tax_free(c: Calc, sid: str) -> Euro:
    """Tax-free part of a pension (Rn. 17); all of it where a treaty exempts the pension."""
    annual = c.amount(f"src.{sid}.pension_annual")
    if treaty_method(c, sid) == "exempt":
        return annual
    if c.text(f"src.{sid}.pension_kind") == "payout_fund":
        return fund_relief(c, sid, annual)
    return annual - c.get("pension_taxable_part", sid)


@node(
    "support_person_net_income",
    entity="taxpayer",
    citation="§ 33a Abs. 1 EStG; BMF 15.10.2025, Rn. 17 bis 20",
)
def support_person_net_income(c: Calc) -> Euro:
    """Income of the year other than profits, plus the tax-free income the engine knows, minus the insurance
    contributions that cannot be avoided. Losses count in full (examples 1 and 2 of the letter), capital
    income at the flat rate without the saver allowance."""
    tid = c.entity_id
    capital = _shares_of(c, tid) + _other_of(c, tid) + c.get("capital_tariff_income")
    income = (
        c.get("employment_income")
        + c.get("pension_income")
        + c.get("recurring_income")
        + _services(c)
        + _sales_net(c)
        + c.get("rental_income")
        + capital
    )
    foreign = [item for item in abroad_items(c, tid) if item.method != "credit"]
    pensions = c.assessment.sources_of(tid, "pension")
    tax_free = (
        c.get("benefits_gross")
        + c.get("service_pension_relief")
        + c.get("active_pension_wages")
        + c.get("side_job_exempt")
        + total(_pension_tax_free(c, sid) for sid in pensions)
        + total(item.income - item.costs for item in foreign)
    )
    jobs = c.assessment.sources_of(tid, "employment")
    insurance = c.get("basic_health_provisions")
    if jobs or pensions:  # employees and pensioners: the statutory contributions in full, with sick pay
        insurance = insurance + c.get("sick_pay_contributions")
    for sid in jobs:
        for name in ("pension_employee", "unemployment_employee"):
            insurance = insurance + c.amount(f"src.{sid}.{name}", ZERO)
    return income + tax_free - insurance


def _average_profit(c: Calc) -> Euro:
    """Average profit of this and the two previous years (Rn. 21), without investment deductions (Rn. 18)."""
    profit = total(
        c.get("business_profit", tid) + c.get("agriculture_income", tid)
        for tid in c.assessment.taxpayer_ids()
    )
    sources = [source.id for source in c.assessment.sources if source.kind in PROFIT_KINDS]
    if profit == ZERO and not sources:
        return ZERO
    profit = profit + total(c.get("investment_deduction", sid) for sid in sources)
    previous = c.amount("hh.support_profit_previous_1") + c.amount("hh.support_profit_previous_2")
    return fraction_of(profit + previous, 1, _PROFIT_YEARS, _CENT)


def _taxes(c: Calc) -> Euro:
    """Taxes withheld and paid minus refunds of the year (Rn. 17, 19). A research allowance is no tax."""
    withheld = c.get("withheld_income_tax") + c.get("withheld_solidarity") + c.get("withheld_church_tax")
    research = participation_credits(c, "research_allowance") + total(
        money(c, f"src.{source.id}.profit_research_allowance")
        for source in c.assessment.sources
        if source.kind in PROFIT_KINDS
    )
    abroad = total(item.tax_paid for tid in c.assessment.taxpayer_ids() for item in abroad_items(c, tid))
    paid = money(c, "hh.support_tax_paid", None) - money(c, "hh.support_tax_refunds", None)
    return withheld - research + abroad + paid


@node("support_net_income", citation="§ 33a Abs. 1 EStG; BMF 15.10.2025, Rn. 16 bis 21")
def support_net_income(c: Calc) -> Euro:
    """Net income of the payer, for spouses assessed jointly of both, without child benefit.

    Child benefit is added where it is used: as received for the sacrifice limit, by halves in a community
    of need (Rn. 17, 25, 26).
    """
    ids = c.assessment.taxpayer_ids()
    income = total(c.get("support_person_net_income", tid) for tid in ids) + _average_profit(c)
    if capital_mode(c) == "tariff":
        income = income - c.get("saver_allowance_used")
    tax_free = total(
        money(c, key)
        for key in (
            "hh.support_own_training_aid",
            "hh.support_own_social_benefits",
            "hh.support_own_other_receipts",
            "hh.support_own_other_tax_free",
        )
    )
    return income + c.get("partial_income_adjustment") + tax_free - _taxes(c)


def _has_spouse_to_support(c: Calc, relations: set[str]) -> bool:
    if is_joint(c) or c.assessment.filing == "separate" or "spouse" in relations:
        return True
    return c.flag("hh.support_former_spouse")


def sacrifice_limit(c: Calc, relations: set[str]) -> Euro:
    """Rn. 23: 1 percent per full 500 EUR of net income, at most 50 percent, minus 5 points for the spouse
    and, by month, for each child with allowance or child benefit, together at most 25 points."""
    rules = table(c, "burdens.sacrifice_limit")
    children = children_with_claim(c)
    net = c.get("support_net_income")
    if children:
        net = net + money(c, "hh.support_child_benefit", None)
    if net <= ZERO:
        return ZERO
    step = Euro(rules["step"]).betrag
    percent = min(net.betrag // step, Decimal(rules["max_percent"]))
    months = sum(c.get("child_months", cid) for cid in children)
    if _has_spouse_to_support(c, relations):
        months = months + MONTHS_PER_YEAR
    # In twelfths of a percentage point, so that the months stay exact.
    reduction = min(
        Decimal(rules["family_percent"]) * months, Decimal(rules["family_max_percent"]) * MONTHS_PER_YEAR
    )
    share = max(Decimal(0), percent * MONTHS_PER_YEAR - reduction)
    return fraction_of(net, share, _PERCENT * MONTHS_PER_YEAR, _CENT)


def _minimum_maintenance(c: Calc, cid: str) -> Euro:
    """Minimum maintenance of the months with child status; a step starts with the month of the birthday."""
    steps = table(c, "burdens.minimum_child_maintenance")
    birth = c.day(f"child.{cid}.birth_date")
    months = c.get("child_months", cid)
    first = birth.month if birth.year == c.year else 1
    result = ZERO
    for month in range(first, min(MONTHS_PER_YEAR, first + months - 1) + 1):
        reached = [
            age
            for age in steps
            if (birthday(birth, int(age)).year, birthday(birth, int(age)).month)
            <= (c.year, date(c.year, month, 1).month)
        ]
        result = result + Euro(steps[max(reached, key=int)])
    return result


def _children_in_community(c: Calc) -> Euro:
    """Child benefit minus minimum maintenance of the children in the community of need (Rn. 25, 26): in full
    for children of both, by halves for children of the payer only (in full if both parents pay)."""
    result = ZERO
    for cid in children_with_claim(c):
        key = f"child.{cid}.support_household"
        relation = c.text(key)
        if relation not in CHILD_RELATIONS:
            raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
        if relation == "none":
            continue
        benefit = c.param_amount("children.child_benefit_per_month")
        both = benefit.mal(c.get("child_months", cid), _CENT) - _minimum_maintenance(c, cid)
        parents = len(c.assessment.links_of_child(cid))
        halves = 2 if relation == "common" or parents == 2 else 1
        result = result + fraction_of(both, halves, 2, _CENT)
    return result


def _community_share(c: Calc, numbers: list[int]) -> Euro:
    """Rn. 24: the net income of payer and supported persons, divided by heads."""
    own = total(money(c, f"hh.support_{n}_net_income", None) for n in numbers)
    whole = c.get("support_net_income") + own + _children_in_community(c)
    heads = len(c.assessment.taxpayer_ids()) + len(numbers)
    return fraction_of(max(ZERO, whole), 1, heads, _CENT)


def _relation(c: Calc, number: int) -> str:
    key = f"hh.support_{number}_relation"
    relation = c.text(key)
    if relation not in RELATIONS:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    return relation


def affordable_support(c: Calc, parts: dict[int, Euro]) -> Euro:
    """The deductible `parts` per supported person, cut to what the payer can afford.

    No limit for the spouse, also separated or divorced (Rn. 23); one limit for all other persons together
    (foreign letter of 15.10.2025, example 13); a share per head in a community of need (Rn. 24).
    """
    parts = {number: amount for number, amount in parts.items() if amount > ZERO}
    relations = {number: _relation(c, number) for number in parts}
    kinds = set(relations.values())
    if {"household", "other"} <= kinds:
        raise c.unsupported(
            "support_relations_mixed",
            "Support for a person in the own community of need and for others outside: how the share per "
            "head and the sacrifice limit work together is not stated",
            f"hh.support_{next(n for n, kind in relations.items() if kind == 'other')}_relation",
        )
    amounts = {kind: total(parts[n] for n in parts if relations[n] == kind) for kind in RELATIONS}
    result = amounts["spouse"]
    if amounts["other"] > ZERO:
        result = result + min(amounts["other"], sacrifice_limit(c, kinds))
    members = [n for n in parts if relations[n] == "household"]
    if not members:
        return result
    share = _community_share(c, members)
    for number in members:
        months = months_fact(c, f"hh.support_{number}_months", required=True)
        # The letter only shows full years. Below the share of the months the limit cannot matter.
        if months < MONTHS_PER_YEAR and parts[number] > fraction_of(share, months, MONTHS_PER_YEAR, _CENT):
            raise c.unsupported(
                "support_household_part_year",
                "Community of need for a part of the year: how the net income is divided is not stated",
                f"hh.support_{number}_months",
            )
        result = result + min(parts[number], share)
    return result
