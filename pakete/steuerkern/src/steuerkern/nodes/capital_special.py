"""Life insurance payouts, fund units bought before 2009 and capital income of a community (E3j).

Spec: docs/engine/e3j-small-gaps.md. Used by the netting in `capital.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, kaufmaennisch_cent, prozent
from steuerkern.nodes._common import ZERO, is_joint, total, whole_number

MAX_POLICIES = 20


@dataclass(frozen=True, slots=True)
class InsuranceIncome:
    """Taxable part of the payouts of one taxpayer, before the saver allowance."""

    flat: Euro  # special rate of § 32d Abs. 1
    tariff: Euro  # half of the difference, taxed at the tariff (§ 32d Abs. 2 Nr. 2)


def _years_later(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February
        return date(day.year + years, 3, 1)


def _half_applies(c: Calc, tid: str, signed: date, paid: date) -> bool:
    """§ 20 Abs. 1 Nr. 6 Satz 2, § 52 Abs. 28 Satz 7: twelve years and age 60 (contracts from 2012: 62)."""
    late = signed.year >= c.param_number("capital.insurance_age_later_contract_year")
    age = int(c.param_number("capital.insurance_age_later" if late else "capital.insurance_age"))
    years = int(c.param_number("capital.insurance_min_years"))
    return paid >= _years_later(c.day(f"tp.{tid}.birth_date"), age) and paid > _years_later(signed, years)


def _policy(c: Calc, tid: str, n: int) -> InsuranceIncome:
    prefix = f"tp.{tid}.insurance_{n}"
    signed = c.day(f"tp.{tid}.insurance_{n}_contract_date")
    if c.flag(f"tp.{tid}.insurance_{n}_bought_or_managed", False):
        raise c.unsupported(
            "insurance_bought_or_managed",
            f"{prefix}: a policy bought from another person or with assets managed for the owner alone "
            "(§ 20 Abs. 1 Nr. 6 Satz 3, 5, 7 EStG) is not supported yet",
            f"{prefix}_bought_or_managed",
        )
    if signed.year < c.param_number("capital.insurance_new_law_contract_year"):
        # § 52 Abs. 28 Satz 5: the law of 2004 stays; the insurer states whether interest is taxable.
        if c.flag(f"tp.{tid}.insurance_{n}_old_tax_free"):
            return InsuranceIncome(ZERO, ZERO)
        return InsuranceIncome(c.amount(f"tp.{tid}.insurance_{n}_old_interest"), ZERO)
    paid = c.day(f"tp.{tid}.insurance_{n}_payment_date")
    if paid.year != c.year:
        raise c.unsupported(
            "insurance_payout_year",
            f"{prefix}: the payout belongs to the year in which it was paid",
            f"{prefix}_payment_date",
        )
    gain = c.amount(f"tp.{tid}.insurance_{n}_payout") - c.amount(f"tp.{tid}.insurance_{n}_premiums")
    fund_part = c.amount(f"tp.{tid}.insurance_{n}_fund_part", ZERO)
    if fund_part < ZERO or fund_part > max(ZERO, gain):
        raise c.unsupported(
            "insurance_fund_part_invalid",
            f"{prefix}_fund_part must lie between 0 and the gain",
            f"{prefix}_fund_part",
        )
    half = _half_applies(c, tid, signed, paid)
    if half and gain > ZERO:
        half = not c.flag(f"tp.{tid}.insurance_{n}_low_death_cover")
    if not half:
        exempt = fund_part.mal(
            prozent(c.param_number("capital.insurance_fund_exemption")),
            kaufmaennisch_cent("§ 20 Abs. 1 Nr. 6 Satz 9 EStG (no rounding stated)"),
        )
        return InsuranceIncome(gain - exempt, ZERO)
    if gain < ZERO or fund_part > ZERO:
        raise c.unsupported(
            "insurance_half_gain",
            f"{prefix}: a loss or fund income of a unit-linked policy where only half of the difference "
            "counts (§ 20 Abs. 1 Nr. 6 Satz 2 and 9 EStG) is not supported yet",
            f"{prefix}_payout",
        )
    share = prozent(c.param_number("capital.insurance_half_share"))
    return InsuranceIncome(ZERO, gain.mal(share, ab_cent("§ 20 Abs. 1 Nr. 6 Satz 2 EStG (cents kept)")))


@node("insurance_income", entity="taxpayer", citation="§ 20 Abs. 1 Nr. 6, § 52 Abs. 28 EStG")
def insurance_income(c: Calc) -> InsuranceIncome:
    """Life insurance and pension insurance paid out as capital: payout minus premiums.

    Half of it at the tariff if paid after twelve years and after the age of 60 (62 for contracts from
    2012), unless the death cover is too low (Satz 6); otherwise all of it at the flat rate, investment
    income of a unit-linked policy with 15 percent exempt. Contracts before 2005: tax-free or the interest
    the insurer certified.
    """
    tid = c.entity_id
    policies = [
        _policy(c, tid, n) for n in range(1, whole_number(c, f"tp.{tid}.insurance_items", MAX_POLICIES) + 1)
    ]
    return InsuranceIncome(total(p.flat for p in policies), total(p.tariff for p in policies))


@node("insurance_saver_allowance", entity="taxpayer", citation="§ 20 Abs. 9, § 32d Abs. 2 Nr. 2 EStG")
def insurance_saver_allowance(c: Calc) -> Euro:
    """Saver allowance used by the half gains of insurance policies, before all other capital income.

    Order: BMF letter on the flat tax of 14.05.2025, Rn. 129. Spouses: half each, the unused rest goes to
    the other (§ 20 Abs. 9 Satz 3).
    """
    single = c.param_amount("capital.saver_allowance")
    own = c.get("insurance_income").tariff
    used = min(single, own)
    if not is_joint(c):
        return used
    free = total(
        single - min(single, c.get("insurance_income", tid).tariff)
        for tid in c.assessment.taxpayer_ids()
        if tid != c.entity_id
    )
    return used + min(own - used, free)


@node("old_fund_allowance_used", entity="taxpayer", citation="§ 56 Abs. 6 InvStG")
def old_fund_allowance_used(c: Calc) -> Euro:
    """Gains since 2018 from fund units bought before 2009, tax-free up to 100,000 EUR per person for life.

    The gain is the amount of the tax certificate (after the partial exemption); it is part of the capital
    income entered there. Losses are not netted against it (BMF letter on certificates).
    """
    tid = c.entity_id
    gains = c.amount(f"tp.{tid}.old_fund_gains", ZERO)
    if gains < ZERO:
        raise c.unsupported(
            "old_fund_loss",
            f"tp.{tid}.old_fund_gains: enter gains only, losses are ordinary capital losses",
            f"tp.{tid}.old_fund_gains",
        )
    if gains == ZERO:
        return ZERO
    left = c.amount(f"tp.{tid}.old_fund_allowance_left")
    if not ZERO <= left <= c.param_amount("capital.old_fund_allowance"):
        raise c.unsupported(
            "number_out_of_range",
            f"tp.{tid}.old_fund_allowance_left must lie between 0 and 100,000 EUR",
            f"tp.{tid}.old_fund_allowance_left",
        )
    return min(gains, left)
