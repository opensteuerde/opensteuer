"""Recurring payments received (Anlage SO, lines 4 to 13) and the costs of all income of § 22 Nr. 1, 1a, 5.

Facts per taxpayer, the first group (down to its costs) only read if `maintenance_receives` is true, the
second only if `recurring_receives` is true:
  maintenance_received                 maintenance from the former or separated spouse, as far as agreed to
  maintenance_received_insurance       part of it for basic health and care insurance
  maintenance_received_insurance_sick_pay  part of these contributions with a claim to sick pay
  maintenance_received_two_payers      it comes from two former spouses
  equalisation_avoidance_received      payments to avoid a pension equalisation (§ 10 Abs. 1a Nr. 3)
  equalisation_received                compensation payments of a pension equalisation (Nr. 4)
  maintenance_received_costs           costs of these payments
  recurring_income                     other recurring payments (§ 22 Nr. 1 Satz 1)
  transfer_support_received            Versorgungsleistungen after a transfer of assets (§ 10 Abs. 1a Nr. 2)
  recurring_costs                      costs of these payments
  recurring_from_corporations          payments of corporations or foundations (§ 22 Nr. 1 Satz 2, refused)
  parliament_member                    benefits of members of parliament (§ 22 Nr. 4, refused)
Per pension source, only asked for 2023:
  pension_energy_payment               lump sum for energy prices (§ 22 Nr. 1 Satz 3 Buchst. c), taxed in full
See docs/engine/e3p-pensions-other.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, total
from steuerkern.nodes.assets import money
from steuerkern.nodes.foreign_pensions import pension_costs, treaty_method
from steuerkern.nodes.insurance import part_of, sick_pay_share


def _maintenance(c: Calc, prefix: str) -> Euro:
    """Maintenance received, taxable as far as the payer can deduct it (mirror of `maintenance_deduction`)."""
    key = f"{prefix}maintenance_received"
    amount = money(c, key)
    if amount == ZERO:
        return ZERO
    insurance = part_of(c, f"{key}_insurance", amount)
    with_sick_pay = part_of(c, f"{key}_insurance_sick_pay", insurance)
    cap = c.param_amount("special-expenses.maintenance_payments_cap") + insurance
    cap = cap - sick_pay_share(c, with_sick_pay)
    if amount > cap and c.flag(f"{key}_two_payers", False):
        raise c.unsupported(
            "maintenance_received_two_payers",
            f"{key}: the limit holds for every payer, two payers above it are not supported",
            f"{key}_two_payers",
        )
    return min(amount, cap)


@node("recurring_receipts", entity="taxpayer", citation="§ 22 Nr. 1 Satz 1, Satz 3 Buchst. c, Nr. 1a EStG")
def recurring_receipts(c: Calc) -> Euro:
    """Taxable recurring payments received, before costs: maintenance, equalisation payments, the
    energy lump sum of a pensioner and others."""
    prefix = f"tp.{c.entity_id}."
    pensions = c.assessment.sources_of(c.entity_id, "pension")
    result = total(money(c, f"src.{sid}.pension_energy_payment") for sid in pensions)
    if c.flag(f"{prefix}maintenance_receives", False):
        result = result + _maintenance(c, prefix)
        result = result + money(c, f"{prefix}equalisation_avoidance_received")
        result = result + money(c, f"{prefix}equalisation_received")
    if not c.flag(f"{prefix}recurring_receives", False):
        return result
    if c.flag(f"{prefix}recurring_from_corporations", False):
        raise c.unsupported(
            "recurring_from_corporations",
            "Payments of corporations or foundations (§ 22 Nr. 1 Satz 2 EStG) are not supported",
            f"{prefix}recurring_from_corporations",
        )
    if c.flag(f"{prefix}parliament_member", False):
        raise c.unsupported(
            "parliament_member",
            "Benefits of members of parliament (§ 22 Nr. 4 EStG) are not supported",
            f"{prefix}parliament_member",
        )
    result = result + money(c, f"{prefix}recurring_income")
    return result + money(c, f"{prefix}transfer_support_received")


def recurring_costs(c: Calc, tid: str) -> Euro:
    """Costs of the recurring payments received (Anlage SO, line 11)."""
    result = ZERO
    if c.flag(f"tp.{tid}.recurring_receives", False):
        result = money(c, f"tp.{tid}.recurring_costs")
    if c.flag(f"tp.{tid}.maintenance_receives", False):
        result = result + money(c, f"tp.{tid}.maintenance_received_costs")
    return result


@dataclass(frozen=True, slots=True)
class PensionExpenses:
    """Costs or lump sum of § 9a Satz 1 Nr. 3, split between the kinds of income they reduce."""

    lump_sum: bool  # the lump sum was deducted, not the costs
    pensions: Euro  # with the union fees
    recurring: Euro
    exempt: Euro  # from pensions a treaty exempts (progression clause)
    pension_parts: Euro  # taxable parts of the pensions Germany taxes, without a pension fund
    union_fees: Euro  # the part of `pensions` deducted beside the lump sum


@node("pension_expenses", entity="taxpayer", citation="§ 9a Satz 1 Nr. 3, Satz 3, § 32b Abs. 2 EStG")
def pension_expenses(c: Calc) -> PensionExpenses:
    """Costs of all income of § 22 Nr. 1, 1a and 5 of a person, or the lump sum of 102 EUR if that is higher.

    The lump sum exists once for all this income and is at most the income (§ 9a Satz 1 Nr. 3, Satz 2); it
    reduces the pensions first (as R 24a Abs. 1 Satz 3 EStR does), then the recurring payments. Pensions
    exempt under a treaty get what the costs rise by if they are added (the rule § 32b Abs. 2 Satz 2
    Nr. 1 gives for wages). A pension fund (Nr. 2 of the notice) has its own lump sum and is left out.
    Union fees for the pensions are deducted beside the lump sum from 2026 (§ 9a Satz 3).
    """
    parts = costs = unions = exempt_parts = exempt_costs = exempt_unions = ZERO
    for sid in c.assessment.sources_of(c.entity_id, "pension"):
        if c.text(f"src.{sid}.pension_kind") == "payout_fund":
            continue
        part, (own, fees) = c.get("pension_taxable_part", sid), pension_costs(c, sid)
        if treaty_method(c, sid) == "exempt":
            exempt_parts, exempt_costs = exempt_parts + part, exempt_costs + own
            exempt_unions = exempt_unions + fees
        else:
            parts, costs, unions = parts + part, costs + own, unions + fees
    received, received_costs = c.get("recurring_receipts"), recurring_costs(c, c.entity_id)
    limit = c.param_amount("pensions.pension_lump_sum")
    actual = costs + received_costs
    lump_sum = min(limit, parts + received)
    used = max(actual, lump_sum)
    combined = max(actual + exempt_costs, min(limit, parts + received + exempt_parts))
    if actual < lump_sum:
        costs = min(lump_sum, parts)
        received_costs = lump_sum - costs
    exempt = combined - used + exempt_unions
    return PensionExpenses(actual < lump_sum, costs + unions, received_costs, exempt, parts, unions)


@node("recurring_income", entity="taxpayer", citation="§ 22 Nr. 1 Satz 1, Nr. 1a, § 9a Satz 1 Nr. 3 EStG")
def recurring_income(c: Calc) -> Euro:
    """Income from recurring payments received, after costs or what is left of the lump sum."""
    return c.get("recurring_receipts") - c.get("pension_expenses").recurring


@node("age_relief_pension_income", entity="taxpayer", citation="§ 24a Satz 1, 2 EStG")
def age_relief_pension_income(c: Calc) -> Euro:
    """Income of § 22 Nr. 1, 1a and 5 that counts for the age relief.

    § 24a Satz 2 takes out Leibrenten (Nr. 2), pension funds with their own relief (Nr. 4) and pensions of
    § 22 Nr. 5 Satz 2 Buchst. a (Nr. 5). Payments received and what a payout notice taxes in full (Satz 1) or
    as a difference (Satz 2 Buchst. b, c) count, also from abroad, but not if a treaty exempts them. The lump
    sum reduces the pensions left out first (R 24a Abs. 1 Satz 3 EStR). Proven costs stay with their own
    income; those of a payout notice reduce the part that counts first (an assumption).
    """
    expenses = c.get("pension_expenses")
    counted = costs = unions = ZERO
    for sid in c.assessment.sources_of(c.entity_id, "pension"):
        if c.text(f"src.{sid}.pension_kind") != "payout" or treaty_method(c, sid) == "exempt":
            continue
        full = money(c, f"src.{sid}.pension_payout_full")
        payout = full + money(c, f"src.{sid}.pension_payout_difference")
        counted = counted + payout
        own, fees = pension_costs(c, sid)
        costs, unions = costs + min(payout, own + fees), unions + fees
    if expenses.lump_sum:
        lump_sum = expenses.pensions - expenses.union_fees
        costs = min(counted, max(ZERO, lump_sum - (expenses.pension_parts - counted)) + unions)
    return c.get("recurring_income") + counted - costs
