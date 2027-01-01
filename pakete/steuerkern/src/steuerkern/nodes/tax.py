"""Income, tariff tax, reductions, assessed tax, surcharges, credits and balance (E1a)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, ab_euro, auf_euro, geteilt_durch, prozent
from steuerkern.nodes._common import (
    ZERO,
    capital_mode,
    is_joint,
    party_reduction_basis,
    shared_amount,
    surcharge_context,
    table,
    total,
    uses_splitting,
)
from steuerkern.nodes._home_office import KINDS
from steuerkern.nodes._reduced_rate import both_rates_tax, tax_at_reduced_rate
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes._wage_certificate import gross_wage, reduced_wages, withheld
from steuerkern.nodes.assets import money
from steuerkern.nodes.business import trade_tax_reduction_amount
from steuerkern.nodes.energy import energy_claim
from steuerkern.nodes.family import marriage_ended_in_year
from steuerkern.nodes.foreign import (
    border_tax,
    business_credited,
    check_special_cases,
    credit_amount,
    credit_items,
    foreign_income_total,
)
from steuerkern.nodes.forestry import tax_with_wood_income
from steuerkern.nodes.household_services import household_claim
from steuerkern.nodes.income import age_relief_on_side_income
from steuerkern.nodes.inheritance_relief import inheritance_relief_amount
from steuerkern.nodes.limited_liability import limited_special_rate
from steuerkern.nodes.participations import participation_credits
from steuerkern.nodes.progression import tax_at_special_rate
from steuerkern.tarif import einkommensteuer_splitting, einkommensteuer_tarif, solidaritaetszuschlag


def hardship_relief_amount(side_income: Euro, threshold: Euro, upper: Euro) -> Euro:
    """Relief for income without wage tax: all of it up to the threshold, then falling to 0.

    § 46 Abs. 3 EStG: income up to 410 EUR is not taxed. § 70 EStDV: between 410 and 820 EUR the
    income is reduced by (820 EUR minus the income).
    """
    if side_income <= threshold:
        return side_income
    if side_income < upper:
        return upper - side_income
    return ZERO


@node("income", citation="§ 2 Abs. 4 EStG")
def income(c: Calc) -> Euro:
    """Einkommen: total income minus loss deduction, special expenses, extraordinary burdens, the
    deduction for monuments (§§ 10f, 10g) and the Riester deduction (§ 10a, only where the comparison with the
    allowance favours it), plus refunds of health insurance above the contributions (§ 10 Abs. 4b Satz 3;
    EStR R 2 Abs. 1 adds them here, so a loss carried forward does not consume them, BFH 12.03.2019, IX R
    34/17).

    The loss deduction comes first (§ 10d: "vorrangig vor Sonderausgaben"); the order does not change the
    sum, but § 33 Abs. 3 and § 10b use the total income before it.
    """
    return (
        c.get("total_income")
        - c.get("loss_deduction")
        - c.get("special_expenses")
        - c.get("extraordinary_burdens")
        - c.get("monument_deduction")
        - c.get("riester_deduction")
        + c.get("excess_health_refund")
    )


def _net_side_income(c: Calc) -> Euro:
    """Income without wage tax minus the age relief on it (§ 46 Abs. 2 Nr. 1, Abs. 3 Satz 2 EStG).

    Spouses assessed jointly: one sum of the positive and negative income of both (EStH H 46.3;
    BFH 24.04.1961, VI 246/60 U).
    """
    ids = c.assessment.taxpayer_ids()
    side = total(c.get("side_income", tid) for tid in ids)
    if side <= ZERO:
        return side
    return max(ZERO, side - total(age_relief_on_side_income(c, tid) for tid in ids))


@node("hardship_relief", citation="§ 46 Abs. 3 EStG, § 70 EStDV")
def hardship_relief(c: Calc) -> Euro:
    """Relief on income that was not subject to wage tax, deducted from the income.

    The limits of 410 and 820 EUR apply once per assessment, also for spouses assessed jointly.
    """
    return hardship_relief_amount(
        max(ZERO, _net_side_income(c)),
        c.param_amount("employment.hardship_relief_threshold"),
        c.param_amount("employment.hardship_relief_upper_threshold"),
    )


def taxable_amount(c: Calc, child_allowances: Euro, income: Euro | None = None) -> Euro:
    """Zu versteuerndes Einkommen for a given amount of child allowances, never negative.

    `income` replaces the node `income` (used by the Riester comparison, which must not depend on it).
    """
    base = c.get("income") if income is None else income
    value = max(ZERO, base - c.get("hardship_relief") - child_allowances)
    return Euro.gerundet(value.betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))


def tariff_amount(c: Calc, taxable: Euro) -> Euro:
    """Tariff tax with the progression clause (§ 32b) applied; basic or splitting tariff."""

    addition = c.get("limited_basic_allowance") if limited_liability(c) else ZERO

    def plain(amount: Euro) -> Euro:
        if addition > ZERO:
            amount = Euro.gerundet((amount + addition).betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
        if uses_splitting(c):
            return einkommensteuer_splitting(amount, c.tariff)
        return einkommensteuer_tarif(amount, c.tariff)

    extraordinary = c.get("extraordinary_income")
    reduced = c.get("reduced_rate_income")
    within, above = c.get("wood_income_within_yield"), c.get("wood_income_above_yield")
    if addition > ZERO:
        progression = c.get("progression_amount")
        if reduced + within + above != ZERO or (extraordinary != ZERO and progression != ZERO):
            raise c.unsupported(
                "limited_special_rates",
                "Limited liability with the reduced rate of § 34 Abs. 3, with damaged wood or with the "
                "five-year rule beside the progression clause: how the added basic allowance (§ 50 Abs. 1 "
                "Satz 2 and 3 EStG) works there is not stated",
            )
        if progression != ZERO:
            return limited_special_rate(c, taxable, addition, progression, plain(taxable + progression))
    if taxable != ZERO and within + above != ZERO:
        if reduced != ZERO or extraordinary != ZERO:
            raise c.unsupported(
                "wood_rates_combined",
                "Damaged wood (§ 34b EStG) and extraordinary income (§ 34 EStG) in one year: EStR R "
                "34b.5 Abs. 2 only orders the deductions, no computation of the tax is published",
            )
        return tax_with_wood_income(c, taxable, within, above, plain)
    if taxable == ZERO or (reduced == ZERO and extraordinary == ZERO):
        return tax_at_special_rate(c, taxable, plain)
    if reduced == ZERO:
        return five_year_tax(c, taxable, extraordinary, plain)
    if extraordinary != ZERO:
        return both_rates_tax(c, taxable, extraordinary, reduced, plain)
    part = min(reduced, taxable)  # EStR R 34.1 Abs. 3: favoured up to the taxable income
    return tax_at_special_rate(c, taxable - part, plain) + reduced_rate_tax(c, taxable, part, plain)


def reduced_rate_tax(c: Calc, taxable: Euro, part: Euro, tariff: Callable[[Euro], Euro]) -> Euro:
    """§ 34 Abs. 3 Satz 2: 56 percent of the average rate of the tariff tax on the taxable income plus the
    progression income, at least 14 percent."""
    increased = max(ZERO, taxable + c.get("progression_amount"))  # foreign income can be negative
    base = Euro.gerundet(increased.betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    return tax_at_reduced_rate(c, part, tariff(base), base)


def five_year_tax(c: Calc, taxable: Euro, extraordinary: Euro, tariff: Callable[[Euro], Euro]) -> Euro:
    """Tax on `taxable` that contains `extraordinary` income (§ 34 Abs. 1 Satz 2 and 3 EStG).

    Satz 2: tax on the remaining income plus five times the difference that one fifth of the extraordinary
    income adds. Satz 3 (remaining income negative): five times the tax on one fifth of the taxable income.
    With the progression clause each tax is found at the special rate and cut to full euros, and a
    negative remaining income is first set off against the progression amount (EStH H 34.2, examples 3
    and 4; BFH 22.09.2009, IX R 93/07 and 11.12.2012, IX R 23/11).
    """
    years = c.param_number("extraordinary.spread_years")
    to_euro = ab_euro("§ 32a Abs. 1 Satz 1 und 6 EStG")

    def part(amount: Decimal, progression: Euro | None = None) -> Euro:
        base = Euro.gerundet(amount, to_euro)
        return tax_at_special_rate(c, base, tariff, progression)

    remaining = taxable - extraordinary
    if remaining < ZERO:
        if c.get("progression_amount") < ZERO:
            raise c.unsupported(
                "special_rates_with_loss",
                "Five-year rule with a negative remaining income and negative foreign income under the "
                "progression clause: the instructions of the tax administration give no computation",
            )
        progression = max(ZERO, c.get("progression_amount") + remaining)
        fifth = part(geteilt_durch(taxable.betrag, years), progression)
        return fifth.mal(years, to_euro)
    base = part(remaining.betrag)
    raised = part(remaining.betrag + geteilt_durch(extraordinary.betrag, years))
    return base + (raised - base).mal(years, to_euro)


def foreign_tax_credit(c: Calc, taxable: Euro) -> Euro:
    """§ 32d Abs. 6 Satz 2: in the tariff variant the creditable foreign tax on capital income is set off
    against the additional tariff tax that falls on that income; 0 in the flat variant (Abs. 1)."""
    foreign = c.get("capital_foreign_tax_creditable")
    if foreign == ZERO or capital_mode(c) != "tariff":
        return ZERO
    without = max(ZERO, taxable - c.get("capital_taxable"))
    without = Euro.gerundet(without.betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    return min(foreign, max(ZERO, tariff_amount(c, taxable) - tariff_amount(c, without)))


def abroad_tax_credit(c: Calc, taxable: Euro) -> Euro:
    """§ 34c Abs. 1: credit of foreign tax at the average rate of the tariff tax without capital income."""
    items = credit_items(c)
    if not items:
        return ZERO
    if business_credited(c) and trade_tax_reduction_amount(c, tariff_amount(c, taxable)) > ZERO:
        raise c.unsupported(
            "foreign_tax_and_trade_tax",
            "Foreign tax on commercial income together with the trade tax reduction: income of a permanent "
            "establishment abroad bears no trade tax and would have to be taken out of the maximum of § 35",
        )
    if capital_mode(c) == "tariff":
        without = max(ZERO, taxable - c.get("capital_taxable"))
        taxable = Euro.gerundet(without.betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    return credit_amount(c, items, tariff_amount(c, taxable), taxable)


def party_reduction_amount(c: Calc, tariff_tax: Euro) -> Euro:
    """§ 34g: 50 % of the donations to parties (Nr. 1) and to voter groups (Nr. 2), each with its own cap.

    § 10b Abs. 2 takes up only the part of party donations without reduction, so the rest of a donation to a
    voter group is lost and the tax simply limits its reduction.
    """
    rate = prozent(c.param_number("reductions.party_donation_reduction_rate"))
    party, voter_group = (
        min(shared_amount(c, key), party_reduction_basis(c)).mal(
            rate, ab_cent("§ 34g Satz 2 EStG (no rounding stated, cents kept)")
        )
        for key in ("hh.party_donations", "hh.voter_group_donations")
    )
    if party == ZERO:
        return min(voter_group, max(ZERO, tariff_tax))
    if party + voter_group > tariff_tax:
        raise c.unsupported(
            "party_donations_above_tax",
            "The § 34g reduction exceeds the tariff tax: the part of the party donations without "
            "reduction (§ 10b Abs. 2 Satz 2 EStG) is not determined yet",
            "hh.party_donations",
        )
    return party + voter_group


def household_reduction_amount(c: Calc, tax_after_party: Euro) -> Euro:
    """§ 35a: the claim within the caps of the household, at most the tax that is left after § 34g."""
    if limited_liability(c):
        return ZERO  # § 50 Abs. 1 Satz 4 EStG
    return min(household_claim(c), max(ZERO, tax_after_party))


def energy_reduction_amount(c: Calc, tax_after_household: Euro) -> Euro:
    """§ 35c: the claim of all objects, at most the tax that is left after § 35, § 34g and § 35a."""
    if limited_liability(c):
        return ZERO  # § 50 Abs. 1 Satz 4 EStG
    return min(energy_claim(c), max(ZERO, tax_after_household))


def tariff_after_credits(c: Calc) -> Euro:
    """Tariff tax minus the foreign tax credits, the amount that the reductions are taken from (§ 2 Abs. 6
    Satz 1). The Riester allowance is added only after the reductions (BFH 09.04.2025, X R 11/21)."""
    return c.get("tariff_tax") - c.get("capital_foreign_tax_credit") - c.get("income_tax_foreign_credit")


def tax_before_benefit(
    c: Calc, child_allowances: Euro, income: Euro | None = None, allowance_addition: Euro | None = None
) -> Euro:
    """Tax after the reductions § 34g, § 35a, § 35c and § 35b for a given amount of child allowances (no
    benefit added).

    The Riester allowance (§ 2 Abs. 6 Satz 2) is added after the reductions. `income` and
    `allowance_addition` replace the nodes `income` and `riester_allowance_addition` (Riester comparison).
    """
    if c.amount("hh.foreign_tax_paid", ZERO) > ZERO:
        raise c.unsupported(
            "foreign_tax_other",
            "Credit of foreign tax outside the foreign income items (§ 34c) is not supported",
            "hh.foreign_tax_paid",
        )
    if allowance_addition is None:
        allowance_addition = c.get("riester_allowance_addition")
    taxable = taxable_amount(c, child_allowances, income)
    tariff = tariff_amount(c, taxable)
    credit = foreign_tax_credit(c, taxable)
    c.get("residency_check")
    credit = credit + abroad_tax_credit(c, taxable)
    after_trade = tariff - credit - trade_tax_reduction_amount(c, tariff - credit)
    party = party_reduction_amount(c, after_trade)
    household = household_reduction_amount(c, after_trade - party)
    energy = energy_reduction_amount(c, after_trade - party - household)
    left = after_trade - party - household - energy
    return max(ZERO, left - inheritance_relief_amount(c, left)) + allowance_addition


@node("taxable_income", citation="§ 2 Abs. 5, § 32a Abs. 1 Satz 1 EStG")
def taxable_income(c: Calc) -> Euro:
    """Zu versteuerndes Einkommen: income minus hardship relief and child allowances, in full euros."""
    return taxable_amount(c, c.get("child_allowances"))


@node("tariff_tax", citation="§ 32a Abs. 1, 5 EStG")
def tariff_tax(c: Calc) -> Euro:
    """Tariff tax: basic tariff, or the splitting tariff for spouses assessed jointly."""
    return tariff_amount(c, c.get("taxable_income"))


@node("capital_foreign_tax_credit", citation="§ 32d Abs. 6 Satz 2 EStG")
def capital_foreign_tax_credit(c: Calc) -> Euro:
    """Foreign tax on capital income credited against the tariff tax if the tariff applies to the capital."""
    return foreign_tax_credit(c, c.get("taxable_income"))


@node("income_tax_foreign_credit", citation="§ 34c Abs. 1, 6 EStG")
def income_tax_foreign_credit(c: Calc) -> Euro:
    """Foreign tax credited against the German income tax, limited per state."""
    return abroad_tax_credit(c, c.get("taxable_income"))


@node("party_donation_reduction", citation="§ 34g EStG")
def party_donation_reduction(c: Calc) -> Euro:
    """Reduction of 50 % of donations to parties and voter groups; for parties above the tax: NotSupported."""
    return party_reduction_amount(c, tariff_after_credits(c) - c.get("trade_tax_reduction"))


@node("household_reduction", citation="§ 35a EStG")
def household_reduction(c: Calc) -> Euro:
    """20 % of minijob, service and craftsmen costs with the caps per household, at most the remaining tax.

    Costs inside the burdens count as far as the reasonable burden swallows them (`burden_services_share`).
    The conditions on the form of payment and on costs that are also special expenses (§ 35a Abs. 5) are the
    user's responsibility; the facts hold only the eligible amounts.
    """
    return household_reduction_amount(
        c, tariff_after_credits(c) - c.get("trade_tax_reduction") - c.get("party_donation_reduction")
    )


@node("energy_reduction", citation="§ 35c EStG")
def energy_reduction(c: Calc) -> Euro:
    """Reduction for energy efficiency measures: 7 % and 7 % (at most 14,000 EUR each), then 6 % (12,000).

    Taken last, from the tariff tax after the trade tax reduction (§ 35), § 34g and § 35a, and at most
    that remaining tax ("vermindert um die sonstigen Steuerermäßigungen"). The claim needs the
    certificate of the specialist company and the other conditions; without them an object gives 0.
    """
    return energy_reduction_amount(
        c,
        tariff_after_credits(c)
        - c.get("trade_tax_reduction")
        - c.get("party_donation_reduction")
        - c.get("household_reduction"),
    )


def _after_energy(c: Calc) -> Euro:
    return (
        tariff_after_credits(c)
        - c.get("trade_tax_reduction")
        - c.get("party_donation_reduction")
        - c.get("household_reduction")
        - c.get("energy_reduction")
    )


@node("inheritance_tax_relief", citation="§ 35b EStG")
def inheritance_tax_relief(c: Calc) -> Euro:
    """Reduction for income that also bore inheritance tax, from the tariff tax after all other reductions."""
    return inheritance_relief_amount(c, _after_energy(c))


def _reject_unmodelled_cases(c: Calc) -> None:
    """Cases the engine does not model must never produce a plausible number (NotSupported instead)."""
    c.get("residency_check")
    check_special_cases(c)
    c.get("tariff_smoothing")
    if c.flag("hh.eu_spouse_or_unlimited_by_application", False):
        raise c.unsupported(
            "eu_case_without_residence",
            "Spouse or application case outside what § 1 Abs. 3 and § 1a EStG cover here is not supported: "
            "state the residence of each person instead",
            "hh.eu_spouse_or_unlimited_by_application",
        )


@node("assessed_income_tax", citation="§ 2 Abs. 6 EStG, § 31 Satz 4 EStG")
def assessed_income_tax(c: Calc) -> Euro:
    """Assessed income tax: tariff tax after § 35, § 34g, § 35a, § 35c and § 35b (in this order), plus the
    Riester allowance if the special-expenses deduction of § 10a applies (§ 2 Abs. 6 Satz 2), child
    benefit and the flat tax on capital income (§ 32d Abs. 1; 0 if the tariff option applies).

    Foreign tax of the items abroad is credited (§ 34c Abs. 1, node `income_tax_foreign_credit`); other
    foreign tax (`hh.foreign_tax_paid`) raises NotSupported.
    """
    _reject_unmodelled_cases(c)
    if c.amount("hh.foreign_tax_paid", ZERO) > ZERO:
        raise c.unsupported(
            "foreign_tax_other",
            "Credit of foreign tax outside the foreign income items (§ 34c) is not supported",
            "hh.foreign_tax_paid",
        )
    reduced = max(ZERO, _after_energy(c) - c.get("inheritance_tax_relief"))
    allowance = c.get("riester_allowance_addition")
    return reduced + allowance + c.get("child_benefit_addition") + c.get("capital_flat_tax")


@node("church_tax_base", citation="§ 51a Abs. 2 Satz 1 bis 3 EStG")
def church_tax_base(c: Calc) -> Euro:
    """Income tax as the base of the church tax: like the assessed tax, but § 35 is not applied.

    § 51a Abs. 2 Satz 3 EStG excludes the trade tax reduction; the solidarity surcharge keeps it because
    § 3 Abs. 2 SolZG has no such exclusion. § 34g and § 35a stay as computed (their limit by the tax after
    § 35 is not recomputed, open point). Satz 2 (§ 3 Nr. 40, § 3c Abs. 2) is applied in `church_tax`.
    """
    return c.get("assessed_income_tax") + c.get("trade_tax_reduction")


@node("solidarity_surcharge", citation="§ 3 Abs. 3, § 4 SolZG 1995, § 51a Abs. 2 EStG")
def solidarity_surcharge(c: Calc) -> Euro:
    """Solidarity surcharge on the income tax with child allowances always deducted (context `surcharge`).

    The tariff part (assessed tax without the flat tax) follows the Freigrenze and the mitigation zone. The
    flat tax on capital income (§ 32d Abs. 3 and 4 EStG) is excluded from that base and always bears 5.5 %,
    cut to the cent (§ 3 Abs. 3 Satz 1 and 2, § 4 Satz 2 and 4 SolZG). In the tariff variant of § 32d Abs. 6
    the flat tax is 0 and the capital income is part of the tariff part.
    """
    base = c.get("assessed_income_tax", context=surcharge_context(c))
    flat = c.get("capital_flat_tax", context=surcharge_context(c))
    tariff_part = solidaritaetszuschlag(base - flat, c.tariff, splittingtarif=uses_splitting(c))
    flat_part = flat.mal(prozent(c.tariff.solidaritaetszuschlag.satz_prozent), ab_cent("§ 4 Satz 4 SolZG"))
    return tariff_part + flat_part


def partial_income_church_addition(c: Calc, context: str) -> Euro:
    """§ 51a Abs. 2 Satz 2 EStG: for the church tax the taxable income is raised by the amounts that are
    tax free under § 3 Nr. 40 and lowered by the expenses that § 3c Abs. 2 does not allow. Returns the
    difference in tariff tax; it is added to the base that was computed without the adjustment."""
    adjustment = c.get("partial_income_adjustment")
    if adjustment == ZERO:
        return ZERO
    taxable = c.get("taxable_income", context=context)
    raised = Euro.gerundet(max(ZERO, taxable + adjustment).betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    plain = tariff_amount(c, taxable)
    difference = tariff_amount(c, raised) - plain
    if (
        difference != ZERO
        and c.get("church_tax_base", context=context) == ZERO
        and (plain > ZERO or _reductions_claimed(c))
    ):
        raise c.unsupported(
            "church_partial_income",
            "Church tax with the partial income method where tax reductions use up the whole tax",
        )
    return difference


def _reductions_claimed(c: Calc) -> bool:
    keys = (
        "hh.household_minijob",
        "hh.household_services",
        "hh.craftsmen_labour",
        "hh.party_donations",
        "hh.voter_group_donations",
        "hh.burden_minijob_costs",
        "hh.burden_services_costs",
        "hh.burden_craftsmen_costs",
        "hh.energy_objects",
        "hh.inheritance_relief",
    )
    return any(c.has_fact(key) for key in keys)


def _sum_sources(c: Calc, field: str, *, required: bool) -> Euro:
    result = ZERO
    for source in c.assessment.sources:
        if source.kind != "employment":
            continue
        result = result + withheld(c, source.id, field, required=required)
    return result


def _business_credits(c: Calc) -> Euro:
    """Construction withholding tax left for the income tax (§ 48c Abs. 1 Nr. 3 EStG) and research allowance
    (§ 10 Abs. 1 FZulG; a surplus is paid out), of own businesses and from the notices of partnerships."""
    result = ZERO
    for source in c.assessment.sources:
        if source.kind in KINDS:
            result = result + money(c, f"src.{source.id}.profit_construction_tax")
            result = result + money(c, f"src.{source.id}.profit_research_allowance")
    return (
        result + participation_credits(c, "construction_tax") + participation_credits(c, "research_allowance")
    )


def _capital_withheld(c: Calc, *suffixes: str) -> Euro:
    """Tax withheld on capital income per the bank certificates, credited like wage tax. Tax on income taxed
    at the tariff (Anlage KAP, lines 43 to 45) stands in facts of its own."""
    ids = c.assessment.taxpayer_ids()
    return total(c.amount(f"tp.{tid}.{suffix}", ZERO) for tid in ids for suffix in suffixes)


@node("withheld_income_tax", citation="§ 36 Abs. 2 Nr. 2, Abs. 3 EStG")
def withheld_income_tax(c: Calc) -> Euro:
    """Wage tax withheld according to the wage tax certificates, plus capital gains tax withheld by banks, tax
    withheld under § 50a while living abroad, the Swiss tax of border commuters, construction withholding tax
    and research allowance.

    The sum of each kind of withheld tax is rounded up to full euros (§ 36 Abs. 3 EStG). The tax offices
    credit the solidarity surcharge and church tax to the cent, so those are not rounded."""
    withheld = (
        _sum_sources(c, "wage_tax", required=True),
        _capital_withheld(c, "capital_tax_withheld", "capital_tariff_tax_withheld"),
        _capital_withheld(c, "abroad_tax_withheld"),
        border_tax(c),
    )
    rounding = auf_euro("§ 36 Abs. 3 EStG")
    return total(Euro.gerundet(tax.betrag, rounding) for tax in withheld) + _business_credits(c)


@node("withheld_solidarity", citation="§ 51a EStG, § 1 SolZG 1995")
def withheld_solidarity(c: Calc) -> Euro:
    """Solidarity surcharge withheld."""
    return _sum_sources(c, "solidarity_withheld", required=False) + _capital_withheld(
        c, "capital_soli_withheld", "capital_tariff_soli_withheld", "abroad_solidarity_withheld"
    )


@node("withheld_church_tax", citation="§ 51a EStG")
def withheld_church_tax(c: Calc) -> Euro:
    """Church tax withheld."""
    return _sum_sources(c, "church_tax_withheld", required=False) + _capital_withheld(
        c, "capital_church_tax_withheld", "capital_tariff_church_withheld"
    )


@node("prepaid_income_tax", citation="§ 36 Abs. 2 Nr. 1 EStG, § 37 EStG")
def prepaid_income_tax(c: Calc) -> Euro:
    """Prepayments of income tax made for the year. With separate assessment the fact is the share credited
    to the taxpayer."""
    return money(c, "hh.prepaid_income_tax")


@node("prepaid_solidarity", citation="§ 36 Abs. 2 Nr. 1 EStG, § 51a Abs. 1 EStG, § 1 Abs. 2 SolZG 1995")
def prepaid_solidarity(c: Calc) -> Euro:
    """Prepayments of the solidarity surcharge made for the year."""
    return money(c, "hh.prepaid_solidarity")


@node("prepaid_church_tax", citation="§ 36 Abs. 2 Nr. 1 EStG, § 51a Abs. 1 EStG")
def prepaid_church_tax(c: Calc) -> Euro:
    """Prepayments of church tax made for the year. They are special expenses of the year they were paid in;
    that amount is asked for separately (`hh.church_tax_paid_other`)."""
    return money(c, "hh.prepaid_church_tax")


@dataclass(frozen=True, slots=True)
class Balance:
    """Result minus credits. Positive: additional payment; negative: refund."""

    income_tax: Euro
    solidarity: Euro
    church_tax: Euro

    @property
    def total(self) -> Euro:
        return self.income_tax + self.solidarity + self.church_tax


@node("balance", citation="§ 36 Abs. 2 und 4 EStG")
def balance(c: Calc) -> Balance:
    """Assessed tax and surcharges minus the withheld amounts, the prepayments and the mobility premium
    (§ 105 Abs. 1 Satz 3 EStG); positive means payment."""
    return Balance(
        income_tax=c.get("assessed_income_tax")
        - c.get("withheld_income_tax")
        - c.get("prepaid_income_tax")
        - c.get("mobility_premium"),
        solidarity=c.get("solidarity_surcharge") - c.get("withheld_solidarity") - c.get("prepaid_solidarity"),
        church_tax=c.get("church_tax") - c.get("withheld_church_tax") - c.get("prepaid_church_tax"),
    )


@dataclass(frozen=True, slots=True)
class AssessmentReason:
    """`kind` is "mandatory" (with the numbers of § 46 Abs. 2 EStG) or "application"."""

    kind: str
    numbers: tuple[str, ...] = ()


def _allowance_above_contributions(c: Calc, classes: dict[str, str]) -> bool:
    """§ 46 Abs. 2 Nr. 3 EStG until 2025: the wage tax counted at least a minimum for health contributions
    (percent of the wage with a maximum by tax class); more than the deductible contributions."""
    rule = table(c, "employment.minimum_health_allowance")
    if rule["percent"] == 0:
        return False
    counted = total(
        min(
            gross_wage(c, sid).mal(prozent(rule["percent"]), ab_cent("§ 39b Abs. 2 Satz 5 Nr. 3 EStG")),
            Euro(rule["class_3" if tax_class == "3" else "other_class"]),
        )
        for sid, tax_class in classes.items()
    )
    return counted > c.get("other_provisions")


def _disability_amount_split(c: Calc) -> bool:
    """Parents who divide the disability lump sum of a child other than in halves (§ 33b Abs. 5 Satz 3)."""
    half = Decimal(50)
    return any(
        c.number(f"link.{link.child_id}.{link.taxpayer_id}.disability_share_percent", half) != half
        for link in c.assessment.child_links
    )


@node("assessment_reason", citation="§ 46 Abs. 2 EStG, § 25 Abs. 1 EStG")
def assessment_reason(c: Calc) -> AssessmentReason:
    """Mandatory assessment under § 46 Abs. 2 Nr. 1 to 7 (of Nr. 5 only wage tax at the reduced rate),
    else an application assessment. Whether there is a duty to file says the node `filing_duty`.

    Nr. 1: income without wage tax above 410 EUR, or benefits (gross) and foreign income subject to the
    progression clause above 410 EUR together, each sum on its own, for taxpayers with wages.
    Nr. 2: a second employer at the same time (class VI or `tp.<id>.concurrent_employment`, required if
    there are several sources). Nr. 3: refund of basic health contributions above 410 EUR and wages above
    the threshold (until 2025 any refund, or a minimum allowance above the contributions). Nr. 3a: spouses
    with wages and class V, VI or IV with factor. Nr. 4: an allowance on the
    wage tax card and wages above the threshold (the fact `allowance_on_card` must be set only for
    allowances under § 39a Abs. 1 Satz 1 Nr. 1 to 3, 5 and 6). Nr. 4a: parents who are not spouses divide the
    disability lump sum of a child other than in halves. Nr. 5a: a bonus taxed without the wages of an earlier
    job (letter S of the certificate, `tp.<id>.bonus_without_earlier_wages`). Nr. 6: the marriage ended in the
    year by death or dissolution and the taxpayer or the former spouse married again in the year
    (`family.marriage_ended_in_year`). Nr. 7: a taxpayer with wages living abroad (§ 1 Abs. 3) or with a
    spouse abroad (§ 1a). Capital income that had no withholding tax (`tp.<id>.cap_without_withholding`)
    makes the assessment mandatory under § 32d Abs. 3 Satz 3, listed as "32d".
    """
    ids = c.assessment.taxpayer_ids()
    wages = total(c.get("wages", tid) for tid in ids)
    threshold = c.param_amount(
        "employment.mandatory_assessment_wage_threshold_joint"
        if c.assessment.filing != "single"  # spouses who meet § 26 Abs. 1 EStG, also assessed separately
        else "employment.mandatory_assessment_wage_threshold_single"
    )
    numbers: list[str] = []
    employed_any = any(c.assessment.sources_of(tid, "employment") for tid in ids)
    side = _net_side_income(c)
    benefits = total(
        c.get("benefits_gross", tid) for tid in ids if c.assessment.sources_of(tid, "employment")
    )
    limit = c.param_amount("employment.mandatory_assessment_side_income_threshold")
    foreign = foreign_income_total(c) if employed_any else ZERO
    if side > limit or benefits + foreign > limit:
        numbers.append("1")
    employed = [s for s in c.assessment.sources if s.kind == "employment"]
    classes = {s.id: c.text(f"src.{s.id}.tax_class") for s in employed}
    concurrent = False
    for tid in ids:
        own = c.assessment.sources_of(tid, "employment")
        if any(classes[sid] == "6" for sid in own) or (
            len(own) > 1 and c.flag(f"tp.{tid}.concurrent_employment")
        ):
            concurrent = True
    if concurrent:
        numbers.append("2")
    refunds = total(
        c.amount(f"tp.{tid}.{name}", ZERO)
        for tid in ids
        for name in ("health_refunds", "statutory_refunds", "foreign_refunds")
    )
    refunded = refunds > c.param_amount("employment.mandatory_assessment_refund_threshold")
    if wages > threshold and (refunded or _allowance_above_contributions(c, classes)):
        numbers.append("3")
    both_employed = all(c.assessment.sources_of(tid, "employment") for tid in ids)
    if is_joint(c) and both_employed and any(cls in {"5", "6", "4f"} for cls in classes.values()):
        numbers.append("3a")
    if any(c.flag(f"src.{s.id}.allowance_on_card", False) for s in employed) and wages > threshold:
        numbers.append("4")
    if employed_any and c.assessment.filing == "single" and _disability_amount_split(c):
        numbers.append("4a")
    if any(reduced_wages(c, s.id) > ZERO for s in employed):
        numbers.append("5")
    if any(c.flag(f"tp.{tid}.bonus_without_earlier_wages", False) for tid in ids):
        numbers.append("5a")
    if any(
        marriage_ended_in_year(c, tid)
        and (c.flag(f"tp.{tid}.married_again", False) or c.flag(f"tp.{tid}.former_spouse_remarried", False))
        for tid in ids
    ):
        numbers.append("6")
    abroad = any(c.flag(f"tp.{tid}.lives_abroad", False) for tid in ids)
    if employed_any and abroad and not limited_liability(c):
        numbers.append("7")
    if any(
        c.flag(f"tp.{tid}.cap_without_withholding", False)
        or c.amount(f"tp.{tid}.cap_late_interest", ZERO) > ZERO
        for tid in ids
    ):
        numbers.append("32d")
    return AssessmentReason("mandatory", tuple(numbers)) if numbers else AssessmentReason("application")
