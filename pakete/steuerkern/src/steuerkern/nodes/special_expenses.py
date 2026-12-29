"""Special expenses other than provisions: § 10 Abs. 1 Nr. 4, 5, 7, 9, Abs. 1a, § 10b, § 10c EStG."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import (
    JOINT_FACTOR,
    MONTHS_PER_YEAR,
    ZERO,
    expenses_halved,
    fraction_of,
    is_joint,
    joint_scaled,
    party_reduction_basis,
    shared_amount,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._country import child_amount_share
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes._wage_certificate import withheld as withheld_by_employer
from steuerkern.nodes.children import birthday, months_below_age
from steuerkern.nodes.insurance import part_of, sick_pay_share
from steuerkern.nodes.limited_liability import employee_expenses, limited_special_expenses_total

_HALF = 2
_PERCENT = 100


def _cap_for(c: Calc, child_id: str, cap: Euro, split: str) -> Euro:
    """Cap per child for the payer(s) of the costs.

    Joint filing: the full cap, whoever paid. Otherwise the parent who bore the costs deducts them up to
    the full cap; when both parents bore costs and the child lives with each in a household, each gets
    half the cap (BMF 14.03.2012, Rz. 25 to 29; § 10 Abs. 1 Nr. 5 and Nr. 9 EStG). Which case applies is
    given by `link.<child>.<taxpayer>.costs_borne_by_both` (optional, default false). The parents may agree on
    another split of the cap (`split`, percent; BMF 14.03.2012, Rz. 28).
    """
    if is_joint(c):
        return cap
    prefix = f"link.{child_id}.{c.assessment.links_of_child(child_id)[0].taxpayer_id}."
    if c.flag(prefix + "costs_borne_by_both", False):
        if c.has_fact(prefix + split):
            percent = whole_number(c, prefix + split, _PERCENT, required=True)
            return fraction_of(cap, percent, _PERCENT, ab_cent("BMF 14.03.2012 Rz. 28 (agreed split)"))
        return fraction_of(cap, 1, _HALF, ab_cent("BMF 14.03.2012 Rz. 25 ff. (half cap)"))
    return cap


@node("childcare_expenses", citation="§ 10 Abs. 1 Nr. 5 EStG")
def childcare_expenses(c: Calc) -> Euro:
    """Childcare costs: 80 % of the costs per linked child under 14, at most 4,800 EUR per child (until 2024
    two thirds, at most 4,000 EUR).

    A child that turns 14 during the year gets the costs of the months at whose start it is still under 14
    (costs x months / 12, the same month rule as § 32 Abs. 3); the cap is not prorated. A child that is 14
    or older all year gets nothing, unless it cannot support itself because of a disability that arose
    before age 25 (`disabled_over_25` and `disability_before_25`, the Nr. 5 wording): then no age limit.
    Tax-free payments of the employer and refunds reduce the costs; a refund above the costs of the year
    changes an earlier year and is not supported.
    """
    share = table(c, "special-expenses.childcare_share")
    cap = c.param_amount("special-expenses.childcare_cap_per_child")
    age = int(c.param_number("special-expenses.childcare_age_limit"))
    result = ZERO
    for cid in c.assessment.child_ids():
        refund = _paid(c, f"child.{cid}.childcare_refund")
        costs = c.amount(f"child.{cid}.childcare_costs", ZERO) - refund
        if costs < ZERO and refund > ZERO:
            raise c.unsupported(
                "childcare_refund_too_high",
                f"child.{cid}.childcare_refund exceeds the costs of the year",
                f"child.{cid}.childcare_refund",
            )
        if costs == ZERO or not c.assessment.links_of_child(cid):
            continue
        birth = c.day(f"child.{cid}.birth_date")
        cap_of_child = cap.mal(
            child_amount_share(c, cid, eu_full=False),
            ab_cent("§ 10 Abs. 1 Nr. 5 Satz 3 EStG (country group, cut to the cent)"),
        )
        turns = birthday(birth, age)
        disabled = c.flag(f"child.{cid}.disabled_over_25", False) and c.flag(
            f"child.{cid}.disability_before_25"
        )
        if disabled or turns > date(c.year, 12, 31):
            eligible = costs
        elif turns <= date(c.year, 1, 1):
            continue
        else:
            months = len(months_below_age(birth, c.year, age))
            eligible = fraction_of(
                costs, months, MONTHS_PER_YEAR, ab_cent("§ 10 Abs. 1 Nr. 5 EStG (monthly split, cents kept)")
            )
        result = result + min(
            fraction_of(
                eligible,
                share["numerator"],
                share["denominator"],
                ab_cent("§ 10 Abs. 1 Nr. 5 EStG (share of the costs)"),
            ),
            _cap_for(c, cid, cap_of_child, "childcare_share_percent"),
        )
    return result


@node("school_fees", citation="§ 10 Abs. 1 Nr. 9 EStG")
def school_fees(c: Calc) -> Euro:
    """School fees: 30 % per child with allowance or child benefit (child_months > 0), at most 5,000 EUR."""
    rate = prozent(c.param_number("special-expenses.school_fee_rate"))
    cap = c.param_amount("special-expenses.school_fee_cap_per_child")
    result = ZERO
    for cid in c.assessment.child_ids():
        fees = c.amount(f"child.{cid}.school_fees", ZERO)
        if fees == ZERO or not c.assessment.links_of_child(cid) or c.get("child_months", cid) == 0:
            continue
        result = result + min(
            fees.mal(rate, ab_cent("§ 10 Abs. 1 Nr. 9 EStG (30 %)")),
            _cap_for(c, cid, cap, "school_share_percent"),
        )
    return result


@node("church_tax_special_expense", citation="§ 10 Abs. 1 Nr. 4 EStG")
def church_tax_special_expense(c: Calc) -> Euro:
    """Church tax withheld plus other church tax paid in the year, minus refunds.

    A refund larger than the payments is not supported (the excess is added to the income, § 10 Abs. 4b).
    """
    withheld = total(
        withheld_by_employer(c, s, "church_tax_withheld")
        for tid in c.assessment.taxpayer_ids()
        for s in c.assessment.sources_of(tid, "employment")
    )
    result = (
        withheld + shared_amount(c, "hh.church_tax_paid_other") - shared_amount(c, "hh.church_tax_refunded")
    )
    if result < ZERO:
        raise c.unsupported(
            "church_tax_refund_too_high",
            "Church tax refunds exceed payments (§ 10 Abs. 4b EStG)",
            "hh.church_tax_refunded",
        )
    return result


def donations_of_year(c: Calc) -> Euro:
    """Donations of the year to bodies in Germany and, where the conditions hold, in the EU or EEA.

    A foreign body counts if it would be tax-exempt here, its state gives administrative help and the
    donation serves people living in Germany or its reputation (§ 10b Abs. 1 Satz 2 to 6).
    """
    abroad = _paid(c, "hh.donations_eu")
    counted = abroad > ZERO and c.flag("hh.donations_eu_conditions_met")
    return shared_amount(c, "hh.donations") + (shared_amount(c, "hh.donations_eu") if counted else ZERO)


def donation_state(c: Calc) -> tuple[Euro, Euro]:
    """Donations available this year (carry-forward plus current) and the part deducted under § 10b Abs. 1.

    The cap is 20 % of the total income before the loss deduction (Satz 1). Satz 9 gives a second cap, the
    total income reduced by § 10 Abs. 3 and 4, § 10c and § 10d. Only that part is deductible, the rest
    (also all of it in a loss year) is carried forward. The order of carry-forward and current donations
    does not change the sums.
    """
    pool = donations_of_year(c) + total(c.get("donation_opening", tid) for tid in c.assessment.taxpayer_ids())
    if pool == ZERO:
        return ZERO, ZERO
    limit = max(ZERO, c.get("total_income")).mal(
        prozent(c.param_number("special-expenses.donations_cap_rate")),
        ab_cent("§ 10b Abs. 1 Satz 1 EStG (20 %)"),
    )
    if limited_liability(c):
        provisions, lump_sum = employee_expenses(c)
    else:
        provisions = c.get("pension_provisions") + c.get("other_provisions")
        lump_sum = joint_scaled(c, c.param_amount("special-expenses.special_expenses_lump_sum"))
    second_base = c.get("total_income") - c.get("loss_deduction") - provisions - lump_sum
    return pool, min(pool, limit, max(ZERO, second_base))


@node("foundation_donations_deduction", citation="§ 10b Abs. 1a EStG")
def foundation_donations_deduction(c: Calc) -> Euro:
    """Donations into the capital stock of a foundation: the part the taxpayer chooses for this year.

    In the year of the donation and the nine following years, in total at most 1 million EUR (joint 2) in
    ten years, on top of the caps of Abs. 1. The open rest of earlier donations and the amounts already
    deducted come from the notices (§ 10d Abs. 4); the engine keeps no pot.
    """
    abroad = _paid(c, "hh.foundation_donations_eu")
    if abroad > ZERO and not c.flag("hh.foundation_eu_conditions_met"):
        abroad = ZERO
    pool = _paid(c, "hh.foundation_donations") + abroad + _paid(c, "hh.foundation_carried")
    if pool == ZERO:
        return ZERO
    if expenses_halved(c):
        raise c.unsupported(
            "foundation_halved_between_spouses",
            "Donations into the capital stock of a foundation with the joint application of § 26a Abs. 2 "
            "Satz 2 EStG are not supported yet",
            "hh.separate_expenses_halved",
        )
    chosen = c.amount("hh.foundation_deduct")
    left = joint_scaled(c, c.param_amount("special-expenses.foundation_donations_max")) - _paid(
        c, "hh.foundation_used_nine_years"
    )
    if not ZERO <= chosen <= min(pool, max(ZERO, left)):
        raise c.unsupported(
            "foundation_deduct_too_high",
            "hh.foundation_deduct exceeds the open donations or what is left of the amount for ten years "
            "(§ 10b Abs. 1a Satz 1 and 3 EStG)",
            "hh.foundation_deduct",
        )
    return chosen


@node("donations_deduction", citation="§ 10b Abs. 1, 2 EStG")
def donations_deduction(c: Calc) -> Euro:
    """Donations (with the carry-forward) up to 20 % of the total income, plus party donations above § 34g.

    Amounts above the cap are carried forward (§ 10b Abs. 1 Satz 9, node `donation_carryforward_closing`).
    Party donations up to 3,300 EUR (6,600 joint) are reduced under § 34g (50 %, at most 1,650 EUR) and
    are no special expense (§ 10b Abs. 2 Satz 2). The part above that basis is deductible under § 10b
    Abs. 2 up to 3,300 EUR (6,600 joint). If the § 34g reduction exceeds the tax, the node
    `party_donation_reduction` raises NotSupported, because the part without reduction would change.
    """
    _, deducted = donation_state(c)
    party = shared_amount(c, "hh.party_donations")
    excess = max(ZERO, party - party_reduction_basis(c))
    party_cap = joint_scaled(c, c.param_amount("special-expenses.party_donations_cap"))
    return deducted + min(excess, party_cap)


@dataclass(frozen=True)
class MaintenancePayment:
    amount: Euro
    insurance: Euro
    with_sick_pay: Euro


def maintenance_payments(c: Calc) -> list[MaintenancePayment]:
    """One entry per payer and recipient: maintenance, the insurance in it and its part with sick pay."""
    payments = []
    for tid in c.assessment.taxpayer_ids():
        keys = [
            (
                f"tp.{tid}.maintenance_paid",
                f"tp.{tid}.maintenance_insurance",
                f"tp.{tid}.maintenance_insurance_sick_pay",
            )
        ]
        if c.flag(f"tp.{tid}.maintenance_second_recipient", False):
            keys.append(
                (
                    f"tp.{tid}.maintenance_second_paid",
                    f"tp.{tid}.maintenance_second_insurance",
                    f"tp.{tid}.maintenance_second_insurance_sick_pay",
                )
            )
        for amount_key, insurance_key, sick_pay_key in keys:
            amount = _paid(c, amount_key)
            insurance = _paid(c, insurance_key)
            if insurance > amount:
                raise c.unsupported(
                    "insurance_part_too_high", "Insurance exceeds the maintenance", insurance_key
                )
            payments.append(MaintenancePayment(amount, insurance, part_of(c, sick_pay_key, insurance)))
    return payments


@node("maintenance_deduction", citation="§ 10 Abs. 1a Nr. 1 EStG")
def maintenance_deduction(c: Calc) -> Euro:
    """Maintenance paid to divorced or permanently separated spouses, at most 13,805 EUR per recipient.

    The cap rises by the contributions to the basic health and care insurance of the recipient (Satz 2). They
    are part of the maintenance paid; health contributions with a claim to sick pay count with 96 %
    (Nr. 3 Buchst. a Satz 4). With several recipients each has a cap of its own (EStR R 10.2 Abs. 3).
    """
    cap = c.param_amount("special-expenses.maintenance_payments_cap")
    result = ZERO
    for payment in maintenance_payments(c):
        insurance = payment.insurance - sick_pay_share(c, payment.with_sick_pay)
        result = result + min(payment.amount, cap + insurance)
    return result


def _paid(c: Calc, key: str) -> Euro:
    amount = c.amount(key, ZERO)
    if amount < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return amount


@node("vocational_training_deduction", citation="§ 10 Abs. 1 Nr. 7 EStG")
def vocational_training_deduction(c: Calc) -> Euro:
    """Costs of the own first vocational training or first degree, at most 6,000 EUR per person.

    Each spouse has the cap on their own (Satz 2). Costs of a second training or degree after a completed
    first one are work expenses and belong to the employment costs, not here.
    """
    cap = c.param_amount("special-expenses.vocational_training_cap")
    return total(
        min(_paid(c, f"tp.{tid}.vocational_training_costs"), cap) for tid in c.assessment.taxpayer_ids()
    )


@node("transfer_support_deduction", citation="§ 10 Abs. 1a Nr. 2 EStG")
def transfer_support_deduction(c: Calc) -> Euro:
    """Lifetime recurring support payments (Versorgungsleistungen) on a transfer of a business, as paid.

    The law sets no cap. The conditions (kind of asset, recipient with unlimited tax liability) are part of
    the question; the recipient's tax number is a form field, not a calculation input.
    """
    return total(_paid(c, f"tp.{tid}.transfer_support_paid") for tid in c.assessment.taxpayer_ids())


@node("equalisation_deduction", citation="§ 10 Abs. 1a Nr. 3, 4 EStG")
def equalisation_deduction(c: Calc) -> Euro:
    """Payments to avoid a pension equalisation (Nr. 3) and equalisation payments (Nr. 4), as paid.

    The law sets no cap. For Nr. 4 the facts hold only the part whose underlying income the payer pays tax
    on; for Nr. 3 only amounts for which the recipient agreed.
    """
    return total(
        _paid(c, f"tp.{tid}.equalisation_avoidance_paid") + _paid(c, f"tp.{tid}.equalisation_paid_taxed")
        for tid in c.assessment.taxpayer_ids()
    )


def _lump_sum_expenses(c: Calc) -> Euro:
    """Expenses that the lump sum of § 10c replaces (§ 10 Abs. 1 Nr. 4, 5, 7, 9, Abs. 1a, § 10b)."""
    return (
        c.get("church_tax_special_expense")
        + c.get("childcare_expenses")
        + c.get("school_fees")
        + c.get("donations_deduction")
        + c.get("foundation_donations_deduction")
        + c.get("maintenance_deduction")
        + c.get("vocational_training_deduction")
        + c.get("transfer_support_deduction")
        + c.get("equalisation_deduction")
    )


@node("special_expenses_lump_sum", citation="§ 10c EStG")
def special_expenses_lump_sum(c: Calc) -> Euro:
    """Lump sum (36 EUR, 72 EUR joint) when the expenses of § 10c are lower; otherwise 0.

    The lump sum replaces those expenses (Nr. 4, 5, 7, 9, Abs. 1a and § 10b); provisions are not part of it.
    """
    lump_sum = c.param_amount("special-expenses.special_expenses_lump_sum")
    if is_joint(c):
        lump_sum = Euro.gerundet(
            lump_sum.betrag * JOINT_FACTOR, ab_cent("§ 10c Satz 2 EStG (doubling is exact)")
        )
    return lump_sum if _lump_sum_expenses(c) < lump_sum else ZERO


@node("special_expenses", citation="§ 10, § 10b, § 10c EStG")
def special_expenses(c: Calc) -> Euro:
    """Special expenses: provisions plus either the single expenses or the lump sum."""
    if limited_liability(c):
        return limited_special_expenses_total(c)
    lump_sum = c.get("special_expenses_lump_sum")
    others = lump_sum if lump_sum > ZERO else _lump_sum_expenses(c)
    return c.get("pension_provisions") + c.get("other_provisions") + others
