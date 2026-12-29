"""Sum of income, relief amounts and total income (Gesamtbetrag der Einkünfte)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, auf_euro, prozent
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, fraction_of, is_joint, months_fact, table, total


@node("sum_of_income", citation="§ 2 Abs. 3 EStG")
def sum_of_income(c: Calc) -> Euro:
    """Sum of the income of all taxpayers.

    Employment income, business and self-employed profit, agriculture and forestry, rental income and other
    income (pensions, § 22 Nr. 3, § 23); capital income taxed at the tariff by law or by option
    (`capital_tariff_income`, § 32d Abs. 2), and the other capital income only in the tariff variant of the
    Günstigerprüfung (`capital_income_in_sum`).
    Holdings (single assets) are not supported: capital and private sales are entered as aggregates.
    Carry-forwards are handled in `losses`.
    """
    if c.assessment.holdings:
        raise c.unsupported(
            "holdings", "Holdings are not supported: enter capital income and private sales as aggregates"
        )
    return total(
        c.get("employment_income", tid)
        + c.get("business_profit", tid)
        + c.get("agriculture_income", tid)
        + c.get("other_income", tid)
        + c.get("rental_income", tid)
        + c.get("capital_tariff_income", tid)
        - c.get("foreign_tax_deduction", tid)
        for tid in c.assessment.taxpayer_ids()
    ) + c.get("capital_income_in_sum")


def _age_relief_row(c: Calc, tid: str) -> dict[str, Any] | None:
    """Row (percent, max) of § 24a Satz 5 for the taxpayer, None below the age limit."""
    birth = c.day(f"tp.{tid}.birth_date")
    age = int(c.param_number("income.old_age_relief_age"))
    if birth > date(c.year - age, 1, 1):
        return None
    first_year = birth.year + age + (0 if birth == date(birth.year, 1, 1) else 1)
    row: dict[str, Any] = table(c, "income.old_age_relief_table")[str(max(2005, first_year))]
    return row


def age_relief_on_side_income(c: Calc, tid: str) -> Euro:
    """Part of the age relief that falls on income without wage tax: what exceeds the percentage of the
    wages without Versorgungsbezuege (§ 46 Abs. 3 Satz 2 EStG). The relief is rounded up, the share is not."""
    row = _age_relief_row(c, tid)
    if row is None:
        return ZERO
    on_wages = c.get("wages", tid).mal(
        prozent(Decimal(row["percent"])), ab_cent("§ 46 Abs. 3 Satz 2 EStG (no rounding stated, cents kept)")
    )
    return max(ZERO, c.get("old_age_relief", tid) - on_wages)


@node("old_age_relief", entity="taxpayer", citation="§ 24a EStG")
def old_age_relief(c: Calc) -> Euro:
    """Altersentlastungsbetrag: percent of wages plus the positive sum of other income, capped.

    Granted if the 64th year was completed before the start of the year; that is the end of the day before
    the 64th birthday (§ 187 Abs. 2 Satz 2, § 188 Abs. 2 BGB), so someone born on 1 January of (year - 64)
    is covered. Percent and maximum follow the year after the 64th year (`income.old_age_relief_table`),
    for each spouse on their own (Satz 4). Base: gross wages (without Versorgungsbezuege, Satz 2 Nr. 1) plus
    the positive sum of the other income of the taxpayer; of the pensions only what Satz 2 does not take out
    (`age_relief_pension_income`). Capital income in the tariff variant is NotSupported here (it cannot be
    assigned to a spouse). The relief is rounded up to the full euro (R 24a Abs. 1 Satz 4 EStR, read
    22.12.2026 in the EStH 2025).
    """
    row = _age_relief_row(c, c.entity_id)
    if row is None:
        return ZERO
    if c.get("capital_income_in_sum") != ZERO:
        raise c.unsupported(
            "age_relief_capital", "Old age relief together with capital income at the tariff (§ 32d Abs. 6)"
        )
    other = max(
        ZERO,
        c.get("business_profit")
        + c.get("agriculture_income")  # before the allowance of § 13 Abs. 3 (R 24a Abs. 1 EStR)
        + c.get("rental_income")
        + c.get("services_income")
        + c.get("private_sales_income")
        + c.get("age_relief_pension_income")
        + c.get("capital_tariff_income")
        - c.get("foreign_tax_deduction"),
    )
    base = c.get("wages") + other
    amount = base.mal(prozent(Decimal(row["percent"])), auf_euro("R 24a Abs. 1 Satz 4 EStR"))
    return min(amount, Euro(Decimal(row["max"])))


@node("single_parent_relief", entity="taxpayer", citation="§ 24b EStG")
def single_parent_relief(c: Calc) -> Euro:
    """Entlastungsbetrag fuer Alleinerziehende, 1/12 less for each month without the requirements.

    A child counts when it has months of § 32 Abs. 3/4 status (child_months > 0) and is linked to the
    taxpayer; this stands for "allowance or child benefit" in § 24b Abs. 1. The extra amount per further
    child is not reduced by the months of that child: § 24b Abs. 4 reduces by months in which Abs. 1 is
    not met at all. The months are the claimed months, at most the longest child status of any child.
    Joint filing: always 0 (spouses are eligible for splitting, § 24b Abs. 3 Satz 1), whatever the facts.
    If a linked child has child status in the year, `tp.<id>.single_parent_months` is required (without
    it the node is incomplete); a taxpayer without such a child needs no fact. Separate filing (§ 26a):
    always 0, because spouses meet the conditions of § 26 Abs. 1 and are therefore not "allein stehend"
    (§ 24b Abs. 3 Satz 1); in the year the spouse died the widowed taxpayer may qualify for the months
    after the death, which is not modelled (NotSupported if a child counts).
    """
    tid = c.entity_id
    if is_joint(c):
        return ZERO  # no relief for spouses assessed jointly (§ 24b Abs. 3 Satz 1 EStG)
    months = [c.get("child_months", cid) for cid in _own_children(c, tid)]
    months = [m for m in months if m > 0]
    if not months:
        return ZERO  # without a child with allowance or benefit there is no claim
    if c.assessment.filing == "separate":
        if c.has_fact(f"tp.{tid}.spouse_death_date") and c.day(f"tp.{tid}.spouse_death_date").year == c.year:
            raise c.unsupported(
                "single_parent_after_death",
                "Single parent relief for the months after the spouse's death with separate assessment "
                "(§ 24b Abs. 3 Satz 1, Abs. 4 EStG)",
                f"tp.{tid}.spouse_death_date",
            )
        return ZERO  # spouses meet § 26 Abs. 1 EStG: not "allein stehend" (§ 24b Abs. 3 Satz 1)
    claimed = months_fact(c, f"tp.{tid}.single_parent_months", required=True)
    if claimed == 0:
        return ZERO
    if c.flag("hh.shared_household", False):
        raise c.unsupported(
            "single_parent_shared_household",
            "Single parent relief with another adult in the household (§ 24b Abs. 3)",
            "hh.shared_household",
        )
    base = c.param_amount("children.single_parent_relief")
    extra = c.param_amount("children.single_parent_relief_per_additional_child")
    full = total([base] + [extra] * (len(months) - 1))
    return fraction_of(
        full,
        min(claimed, max(months)),
        MONTHS_PER_YEAR,
        ab_cent("§ 24b Abs. 4 EStG (exact for whole months)"),
    )


def _own_children(c: Calc, taxpayer_id: str) -> list[str]:
    return [link.child_id for link in c.assessment.child_links if link.taxpayer_id == taxpayer_id]


@node("total_income", citation="§ 2 Abs. 3 EStG")
def total_income(c: Calc) -> Euro:
    """Gesamtbetrag der Einkuenfte: sum of income minus old-age relief, single parent relief and the farm
    allowance (§ 13 Abs. 3)."""
    reliefs = total(
        c.get("old_age_relief", tid) + c.get("single_parent_relief", tid)
        for tid in c.assessment.taxpayer_ids()
    )
    return c.get("sum_of_income") - reliefs - c.get("farm_allowance")
