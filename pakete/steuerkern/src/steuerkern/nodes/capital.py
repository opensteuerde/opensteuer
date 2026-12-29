"""Capital income (Anlage KAP and KAP-INV) as aggregates per taxpayer, flat tax and tariff option.

The input are the totals of the bank tax certificates, not single transactions. The engine nets the loss pots
(§ 20 Abs. 6 EStG), applies the saver allowance (§ 20 Abs. 9) and taxes the rest at the special rate
(§ 32d Abs. 1) or, on application, at the tariff (§ 32d Abs. 6). Income that § 32d Abs. 2 takes out of the
flat tax (related parties, option for shareholdings) is `capital_tariff_income` and part of the sum of
income. Foreign tax is credited per § 32d Abs. 5; fund advance lump sums are computed per holding
(§ 18 InvStG). See docs/engine/e3e-extraordinary-and-capital.md.
See docs/engine/e1b-business-and-calibration.md, part B.

Rule against double counting: the certificate figures are the gross result per category before any
allowance. A saver allowance exemption order (Freistellungsauftrag) used by a bank is NOT an input, the
engine applies the allowance once. Losses a bank already netted inside its own certificate are in the figures;
the same losses must not be entered again as an opening pot. Tax the bank withheld is credited
(`capital_tax_withheld` and the surcharges), however high it is.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, geteilt_durch, kaufmaennisch_cent, prozent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    capital_mode,
    church_rate,
    fraction_of,
    is_joint,
    table,
    total,
    whole_number,
)
from steuerkern.nodes.assets import money
from steuerkern.nodes.losses import pot_balances

SHARES_POT = "capital_loss_shares"
OTHER_POT = "capital_loss_other"
FUND_TYPES = ("equity", "mixed", "real_estate", "foreign_real_estate", "other")
MAX_ITEMS = 50  # sanity limit for repeated holdings and foreign income items
CLAIM = "capital_tariff_check"  # listed in steuerkern.model.CLAIM_KINDS


def _own(c: Calc, tid: str, suffix: str) -> Euro:
    return c.amount(f"tp.{tid}.{suffix}", ZERO)


def _shares_of(c: Calc, tid: str) -> Euro:
    """Result from the sale of shares (signed), with the part in a community (Anlage KAP-BET)."""
    return _own(c, tid, "cap_shares") + _own(c, tid, "cap_community_shares")


def _other_of(c: Calc, tid: str) -> Euro:
    """Other capital income of the taxpayer (signed), funds after the partial exemption."""
    exemption = table(c, "capital.fund_exemption")
    result = _own(c, tid, "cap_other") + _own(c, tid, "cap_community_other")
    result = result + money(c, f"tp.{tid}.cap_late_interest")
    result = result + c.get("insurance_income", tid).flat - c.get("old_fund_allowance_used", tid)
    if not _option_requested(c, tid):
        result = result + _own(c, tid, "cap_option_dividends")
    advance = c.get("fund_advance_lump_sums", tid)
    for fund in FUND_TYPES:
        gross = _own(c, tid, f"cap_fund_{fund}") + advance[fund]
        keep = prozent(100 - exemption[fund])
        result = result + gross.mal(keep, kaufmaennisch_cent("§ 20 InvStG (no rounding stated)"))
    return result


def _option_requested(c: Calc, tid: str) -> bool:
    """The application of § 32d Abs. 2 Nr. 3; asked only if such dividends or expenses exist."""
    if _own(c, tid, "cap_option_dividends") == ZERO and _own(c, tid, "cap_option_expenses") == ZERO:
        return False
    return c.flag(f"tp.{tid}.cap_option_request")


def _share(c: Calc, amount: Euro, key: str) -> Euro:
    return amount.mal(prozent(c.param_number(key)), kaufmaennisch_cent("§ 3 Nr. 40, § 3c Abs. 2 EStG"))


def _option_parts(c: Calc, tid: str) -> tuple[Euro, Euro]:
    """(tax free part of the dividends, expenses that are not deductible) under the option."""
    if not _option_requested(c, tid):
        return ZERO, ZERO
    dividends = _own(c, tid, "cap_option_dividends")
    expenses = _own(c, tid, "cap_option_expenses")
    if dividends < ZERO or expenses < ZERO:
        raise c.unsupported(
            "negative_amount",
            "Dividends and expenses of the option must not be negative",
            f"tp.{tid}.cap_option_{'dividends' if dividends < ZERO else 'expenses'}",
        )
    return (
        _share(c, dividends, "capital.partial_income_exempt_share"),
        expenses - _share(c, expenses, "capital.partial_income_deductible_share"),
    )


@node("capital_tariff_income", entity="taxpayer", citation="§ 32d Abs. 2, § 3 Nr. 40 EStG")
def capital_tariff_income(c: Calc) -> Euro:
    """Capital income of the taxpayer that is taxed at the tariff instead of the flat rate (may be negative).

    Nr. 1 (`tp.<id>.cap_tariff_taxed`): interest and gains between related parties or from a company in
    which the creditor holds at least 10 %, net of the actual expenses. Nr. 3 on application: dividends of
    a qualifying shareholding, of which 40 % are tax free and 60 % of the expenses are deductible. Neither
    has the saver allowance or the loss pots of § 20 Abs. 6, so losses offset other income. Nr. 2: half gains
    of insurance policies, after the saver allowance (`insurance_saver_allowance`). Without the
    application the dividends are ordinary capital income (`_other_of`) and expenses are not deducted.
    """
    tid = c.entity_id
    result = _own(c, tid, "cap_tariff_taxed")
    result = result + c.get("insurance_income").tariff - c.get("insurance_saver_allowance")
    if _option_requested(c, tid):
        exempt, nondeductible = _option_parts(c, tid)
        dividends = _own(c, tid, "cap_option_dividends")
        expenses = _own(c, tid, "cap_option_expenses")
        result = result + (dividends - exempt) - (expenses - nondeductible)
    return result


@node("partial_income_adjustment", citation="§ 51a Abs. 2 Satz 2 EStG")
def partial_income_adjustment(c: Calc) -> Euro:
    """Tax free amounts of § 3 Nr. 40 minus the expenses not deductible under § 3c Abs. 2, all taxpayers."""
    result = ZERO
    for tid in c.assessment.taxpayer_ids():
        exempt, nondeductible = _option_parts(c, tid)
        result = result + exempt - nondeductible
        result = result + total(entry.exempt for entry in c.get("participations", tid))
        result = result + total(sale.exempt for sale in c.get("share_sales", tid))
    for source in c.assessment.sources:
        if source.kind in ("business", "self_employed", "agriculture"):
            result = result + c.amount(f"src.{source.id}.partial_income_exempt", ZERO)
            result = result - c.amount(f"src.{source.id}.partial_income_nondeductible", ZERO)
    return result


def _advance_lump_sum(c: Calc, tid: str, n: int) -> tuple[str, Euro]:
    """Advance lump sum of one fund holding for the previous calendar year (§ 18 Abs. 1 and 2 InvStG).

    Basic return = price at the start of the year x base rate x 70 %, at most the rise of the price plus
    the distributions; minus the distributions; one twelfth less for each full month before the month of
    purchase. No rounding is stated; the result is rounded to the cent.
    """
    prefix = f"tp.{tid}.fund_{n}"
    fund = c.text(f"tp.{tid}.fund_{n}_type")
    if fund not in FUND_TYPES:
        raise c.unsupported("unknown_choice", f"{prefix}_type is not a known fund type", f"{prefix}_type")
    start = c.amount(f"tp.{tid}.fund_{n}_value_start")
    end = c.amount(f"tp.{tid}.fund_{n}_value_end")
    paid = c.amount(f"tp.{tid}.fund_{n}_distributions", ZERO)
    months = whole_number(c, f"tp.{tid}.fund_{n}_months_before", MONTHS_PER_YEAR - 1)
    if start < ZERO or end < ZERO or paid < ZERO:
        raise c.unsupported(
            "negative_amount",
            f"{prefix}: values and distributions must not be negative",
            f"{prefix}_{'value_start' if start < ZERO else 'value_end' if end < ZERO else 'distributions'}",
        )
    rate = prozent(c.param_number("capital.advance_lump_sum_base_rate_previous_year"))
    share = prozent(c.param_number("capital.advance_lump_sum_rate_share"))
    basic = start.mal(rate * share, kaufmaennisch_cent("§ 18 Abs. 1 Satz 2 InvStG"))
    limit = max(ZERO, end - start + paid)
    amount = max(ZERO, min(basic, limit) - paid)
    return fund, fraction_of(
        amount, MONTHS_PER_YEAR - months, MONTHS_PER_YEAR, kaufmaennisch_cent("§ 18 Abs. 2 InvStG")
    )


@node("fund_advance_lump_sums", entity="taxpayer", citation="§§ 16, 18 InvStG")
def fund_advance_lump_sums(c: Calc) -> dict[str, Euro]:
    """Advance lump sums by fund type, computed for holdings without a German tax certificate.

    Count in `tp.<id>.fund_items`, per holding `tp.<id>.fund_<n>_type`, `_value_start`, `_value_end`,
    `_distributions`, `_months_before`. The figures refer to the calendar year before the assessment year
    (the amount counts as received on the first working day of the next year, § 18 Abs. 3).
    """
    tid = c.entity_id
    result = {fund: ZERO for fund in FUND_TYPES}
    for n in range(1, whole_number(c, f"tp.{tid}.fund_items", MAX_ITEMS) + 1):
        fund, amount = _advance_lump_sum(c, tid, n)
        result[fund] = result[fund] + amount
    return result


@node("capital_foreign_tax_creditable", citation="§ 32d Abs. 5 EStG")
def capital_foreign_tax_creditable(c: Calc) -> Euro:
    """Foreign tax on capital income that can be credited, all taxpayers.

    `tp.<id>.cap_foreign_tax` is the creditable, not yet credited tax from German bank certificates (the bank
    already applied the limit). Own items (`tp.<id>.foreign_tax_items`, `foreign_tax_<n>_income`,
    `foreign_tax_<n>_paid`, `foreign_tax_<n>_notional` for tax a treaty lets count although it was not paid,
    § 32d Abs. 5 Satz 2, § 34c Abs. 6 Satz 2) count with at most 25 % of the income of the item, each on its
    own. The limit of the German tax of the year (Satz 3) is applied where the tax is computed.
    """
    cap = prozent(c.param_number("capital.foreign_tax_credit_cap"))
    result = ZERO
    for tid in c.assessment.taxpayer_ids():
        certificate = _own(c, tid, "cap_foreign_tax")
        if certificate < ZERO:
            raise c.unsupported(
                "negative_amount",
                f"tp.{tid}.cap_foreign_tax must not be negative",
                f"tp.{tid}.cap_foreign_tax",
            )
        result = result + certificate
        for n in range(1, whole_number(c, f"tp.{tid}.foreign_tax_items", MAX_ITEMS) + 1):
            income = c.amount(f"tp.{tid}.foreign_tax_{n}_income")
            paid = c.amount(f"tp.{tid}.foreign_tax_{n}_paid")
            if paid < ZERO or income < ZERO:
                raise c.unsupported(
                    "negative_amount",
                    f"tp.{tid}.foreign_tax_{n}: amounts must not be negative",
                    f"tp.{tid}.foreign_tax_{n}_{'paid' if paid < ZERO else 'income'}",
                )
            paid = paid + money(c, f"tp.{tid}.foreign_tax_{n}_notional")
            result = result + min(paid, income.mal(cap, ab_cent("§ 32d Abs. 5 Satz 1 EStG")))
    return result


def _check_inputs(c: Calc) -> None:
    for tid in c.assessment.taxpayer_ids():
        for suffix in (
            "capital_tax_withheld",
            "capital_soli_withheld",
            "capital_church_tax_withheld",
            "capital_tariff_tax_withheld",
            "capital_tariff_soli_withheld",
            "capital_tariff_church_withheld",
        ):
            if _own(c, tid, suffix) < ZERO:
                raise c.unsupported(
                    "negative_amount", f"tp.{tid}.{suffix} must not be negative", f"tp.{tid}.{suffix}"
                )


@dataclass(frozen=True, slots=True)
class CapitalNetting:
    """Result of the loss netting of § 20 Abs. 6 for all taxpayers together (spouses net jointly)."""

    after_losses: Euro  # positive capital income after the loss pots, before the saver allowance
    shares_closing: Euro  # loss pot shares at the end of the year (all taxpayers)
    other_closing: Euro  # loss pot other at the end of the year


@node("capital_netting", citation="§ 20 Abs. 6 EStG")
def capital_netting(c: Calc) -> CapitalNetting:
    """Net the capital income of the year with the loss pots.

    Losses from the sale of shares offset only gains from the sale of shares (Satz 4); other losses offset all
    positive capital income, shares gains included (Satz 1, 2); what stays is carried forward per pot. The
    pot of shares is used first, then the pot of other losses. A 20,000 EUR cap for derivatives is not part
    of the text (repealed), nothing to apply. BVerfG 17.11.2026 (2 BvL 3/21) declared Satz 4
    incompatible with the constitution but applicable to income received up to a new rule, at the latest
    31.12.2027 (Nr. 3 of the operative part), so VZ 2025 and 2026 apply it unchanged.
    """
    _check_inputs(c)
    ids = c.assessment.taxpayer_ids()
    opening_shares = total(pot_balances(c, SHARES_POT).values())
    opening_other = total(pot_balances(c, OTHER_POT).values())
    shares = total(_shares_of(c, tid) for tid in ids) - opening_shares
    shares_gain = max(ZERO, shares)
    combined = shares_gain + total(_other_of(c, tid) for tid in ids)
    if combined < ZERO:
        return CapitalNetting(ZERO, max(ZERO, -shares), opening_other - combined)
    used = min(opening_other, combined)
    return CapitalNetting(combined - used, max(ZERO, -shares), opening_other - used)


@node("saver_allowance_used", citation="§ 20 Abs. 9 EStG")
def saver_allowance_used(c: Calc) -> Euro:
    """Saver allowance: 1,000 EUR, 2,000 EUR for spouses assessed jointly, at most the capital income.

    What half gains of insurance policies used up first (§ 32d Abs. 2 Nr. 2) is no longer available."""
    cap = c.param_amount("capital.saver_allowance_joint" if is_joint(c) else "capital.saver_allowance")
    cap = cap - total(c.get("insurance_saver_allowance", tid) for tid in c.assessment.taxpayer_ids())
    return min(cap, c.get("capital_netting").after_losses)


@node("capital_taxable", citation="§ 20 Abs. 9, § 32d Abs. 1 EStG")
def capital_taxable(c: Calc) -> Euro:
    """Capital income after loss netting and saver allowance (never negative)."""
    return c.get("capital_netting").after_losses - c.get("saver_allowance_used")


def capital_shares(c: Calc) -> dict[str, Euro]:
    """Taxable capital income of each spouse; needed only where the spouses differ in the church tax.

    Each spouse has half of the joint saver allowance, the unused rest goes to the other (§ 20 Abs. 9 Satz 3).
    Losses, loss pots and foreign tax are netted jointly and cannot be assigned: not supported.
    """
    ids = c.assessment.taxpayer_ids()
    own = {tid: _shares_of(c, tid) + _other_of(c, tid) for tid in ids}
    pots = total(pot_balances(c, SHARES_POT).values()) + total(pot_balances(c, OTHER_POT).values())
    losses = any(_shares_of(c, tid) < ZERO or _other_of(c, tid) < ZERO for tid in ids)
    insured = any(c.get("insurance_income", tid).tariff > ZERO for tid in ids)
    if pots > ZERO or losses or insured or c.get("capital_foreign_tax_creditable") > ZERO:
        raise c.unsupported(
            "church_capital_split",
            "Church tax for spouses with different rates together with capital losses, foreign tax or half "
            "gains of insurance policies",
        )
    half = c.param_amount("capital.saver_allowance")
    unused = {tid: max(ZERO, half - own[tid]) for tid in ids}
    return {
        tid: max(ZERO, own[tid] - half - total(unused[other] for other in ids if other != tid)) for tid in ids
    }


def _flat_tax(c: Calc, taxable: Euro, foreign: Euro, k: Decimal) -> Euro:
    rate = prozent(c.param_number("capital.flat_rate"))
    numerator = max(Decimal(0), taxable.betrag * rate - foreign.betrag)
    return Euro.gerundet(
        geteilt_durch(numerator, 1 + rate * k),
        ab_cent("§ 32d Abs. 1 Satz 4 EStG (cut to the cent)"),
    )


def flat_tax_by_spouse(c: Calc) -> dict[str, Euro]:
    shares = capital_shares(c)
    return {tid: _flat_tax(c, shares[tid], ZERO, church_rate(c, tid)) for tid in shares}


@node("capital_flat_tax", citation="§ 32d Abs. 1 EStG")
def capital_flat_tax(c: Calc) -> Euro:
    """Income tax at the special rate on the taxable capital income, with the church tax reduction.

    Satz 4: ESt = (e - 4q) / (4 + k) with the church tax rate k and the creditable foreign tax q; written as
    (rate x e - q) / (1 + rate x k), equal to the formula at 25 %. q counts at most up to the German tax
    (Abs. 5 Satz 3). Cut to the cent. 0 in the tariff variant. Spouses with different church tax rates are
    computed one by one.
    """
    if capital_mode(c) == "tariff":
        return ZERO
    taxable = c.get("capital_taxable")
    if taxable == ZERO:
        return ZERO
    rates = {church_rate(c, tid) for tid in c.assessment.taxpayer_ids()}
    if len(rates) > 1:
        return total(flat_tax_by_spouse(c).values())
    return _flat_tax(c, taxable, c.get("capital_foreign_tax_creditable"), rates.pop())


@node("capital_income_in_sum", citation="§ 32d Abs. 6 EStG")
def capital_income_in_sum(c: Calc) -> Euro:
    """Capital income that enters the sum of income: all of it in the tariff variant, else 0."""
    return c.get("capital_taxable") if capital_mode(c) == "tariff" else ZERO


def _tax_in(c: Calc, variant: str) -> Euro:
    return (
        c.get("assessed_income_tax", context=variant)
        + c.get("solidarity_surcharge", context=variant)
        + c.get("church_tax", context=variant)
    )


@node("capital_tax_option", citation="§ 32d Abs. 6 EStG")
def capital_tax_option(c: Calc) -> str:
    """Günstigerprüfung: "tariff" if the claim `capital_tariff_check` is set and the tariff is cheaper.

    Compares income tax, solidarity surcharge and church tax of both variants (Satz 1 and Abs. 6 Satz 2 with
    the surcharges); a tie keeps the special rate. The application covers all capital income and, for spouses
    assessed jointly, both spouses (Satz 2 and 3), so one claim per assessment.
    """
    if c.assessment.claim(CLAIM) is None or c.get("capital_taxable") == ZERO:
        return "flat"
    return "tariff" if _tax_in(c, "capital_tariff") < _tax_in(c, "capital_flat") else "flat"


def _closing(c: Calc, pot: str, field: str) -> Euro:
    closing = getattr(c.get("capital_netting"), field)
    if closing == ZERO:
        return ZERO
    tid = c.entity_id
    holders = [
        t for t in c.assessment.taxpayer_ids() if pot_balances(c, pot)[t] > ZERO or _own_loss(c, t, pot)
    ]
    if len(holders) != 1:
        raise c.unsupported(
            "couple_loss_split",
            f"The loss pot {pot} of spouses cannot be allocated: it needs exactly one holder of a loss",
        )
    return closing if tid == holders[0] else ZERO


def _own_loss(c: Calc, tid: str, pot: str) -> bool:
    if pot == SHARES_POT:
        return _shares_of(c, tid) < ZERO
    return _other_of(c, tid) < ZERO


@node("capital_loss_shares_closing", entity="taxpayer", citation="§ 20 Abs. 6 Satz 4, 5 EStG")
def capital_loss_shares_closing(c: Calc) -> Euro:
    """Loss pot shares at the end of the year for the taxpayer (a joint pot goes to its single holder)."""
    return _closing(c, SHARES_POT, "shares_closing")


@node("capital_loss_other_closing", entity="taxpayer", citation="§ 20 Abs. 6 Satz 2, 3 EStG")
def capital_loss_other_closing(c: Calc) -> Euro:
    """Loss pot other capital losses at the end of the year for the taxpayer."""
    return _closing(c, OTHER_POT, "other_closing")
