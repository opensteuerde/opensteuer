"""Pensions (Anlage R, R-AV/bAV): Leibrenten of every kind and payouts of § 22 Nr. 5 EStG.

Per pension a source with kind `pension` and the facts
  src.<id>.pension_kind           "statutory" (§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. aa: statutory pension
                                  insurance, professional pension schemes, Basisrente), "annuity" (bb:
                                  Ertragsanteil by age), "temporary" (abgekuerzte Leibrente, § 55 Abs. 2
                                  EStDV)
                                  or "payout" (§ 22 Nr. 5: Riester, Pensionskasse, Pensionsfonds,
                                  Direktversicherung)
  src.<id>.pension_annual         gross amount received in the year (payout: all payments of the notice)
  src.<id>.pension_start_year     year the pension started (statutory)
  src.<id>.pension_start_age      age at the start (annuity, temporary, payout lines with Ertragsanteil)
  src.<id>.pension_term_years     term of a temporary pension in years
  src.<id>.pension_reference_annual  annual amount of the year after the start (statutory, if the start was
                                     before the year; fixes the tax-free part, Satz 4 to 5)
  src.<id>.pension_changed_annual optional: new annual amount after a change that is not a regular adjustment
                                     (Satz 6: the tax-free part changes in the same ratio)
  src.<id>.pension_exempt_amount  optional: the tax-free part as stated in an assessment notice (replaces the
                                     computation, also carries adjustments of Satz 6)
  src.<id>.pension_follow_up      true if it follows another pension of the same insurance (Satz 8); then
  src.<id>.pension_previous_years the duration of the earlier pensions in years shifts the start year
  src.<id>.pension_payout_full, _life_annuity, _difference  lines of the payout notice (§ 22 Nr. 5 Satz 7)
Two more lines of a payout notice are kinds of their own: "payout_share" (Nr. 4, taxed like "statutory") and
"payout_fund" (Nr. 2, node text of `_fund`). The opening clause, foreign pensions and costs: see
docs/engine/e3p-pensions-other.md.
Back payments are part of the annual amount (Satz 2: the base is the annual amount received); adjusted amounts
and a changed tax-free part are covered by the facts above. See docs/engine/e3d-pensions.md.
"""

from __future__ import annotations

from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, fraction_of, months_fact, table
from steuerkern.nodes.assets import costs_and_union_fees, money
from steuerkern.nodes.foreign_pensions import foreign_currency_adjustment, treaty_method
from steuerkern.nodes.service_pensions import capped_relief, relief_share, table_row

_EARLIEST = 2005  # "bis 2005" is one row of the table


def _whole_number(c: Calc, key: str, minimum: int) -> int:
    value = c.number(key)
    if value != value.to_integral_value() or value < minimum:
        raise c.unsupported("number_out_of_range", f"{key} must be a whole number of at least {minimum}", key)
    return int(value)


def _start_year(c: Calc, sid: str) -> int:
    start = _whole_number(c, f"src.{sid}.pension_start_year", 1)
    if start > c.year:
        raise c.unsupported(
            "pension_start_in_future",
            f"src.{sid}.pension_start_year must be a whole year not after {c.year}",
            f"src.{sid}.pension_start_year",
        )
    return start


def _statutory(c: Calc, sid: str, annual: Euro, part: Decimal = Decimal(1)) -> Euro:
    """`annual` is taxed with the Besteuerungsanteil; `part` is its share of the whole pension (below 1 only
    with the opening clause) and scales the amounts that were entered for the whole pension."""
    start = _start_year(c, sid)
    share_year = start
    if c.flag(f"src.{sid}.pension_follow_up", False):
        # Satz 8: the percentage follows the year that results from deducting the duration of the earlier
        # pensions from the start year of the later one, but not below the row 2005.
        share_year = start - _whole_number(c, f"src.{sid}.pension_previous_years", 0)
    shares = table(c, "pensions.statutory_taxable_share")
    share = prozent(shares[str(max(_EARLIEST, share_year))])
    rounding = ab_cent("§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. aa EStG (no rounding stated, cents kept)")
    if start == c.year:
        return annual.mal(share, rounding)
    adjustment = foreign_currency_adjustment(c, sid)
    if adjustment is not None:
        # The exchange rate changes the annual amount without a regular adjustment: the tax-free part is
        # computed anew from the amount without the adjustments (Satz 6, 7; BMF 19.08.2013, Rz. 232, 233).
        base = annual - adjustment.mal(part, rounding)
        if base < ZERO:
            raise c.unsupported(
                "pension_adjustment_too_high",
                f"Source {sid}: the adjustments are part of the annual amount",
                f"src.{sid}.pension_adjustment",
            )
        exempt = base - base.mal(share, rounding)
    elif c.has_fact(f"src.{sid}.pension_exempt_amount"):
        exempt = c.amount(f"src.{sid}.pension_exempt_amount")
    else:
        reference = c.amount(f"src.{sid}.pension_reference_annual")
        base = reference.mal(part, rounding)
        exempt = base - base.mal(share, rounding)
        if c.has_fact(f"src.{sid}.pension_changed_annual"):
            if reference <= ZERO:
                raise c.unsupported(
                    "pension_reference_missing",
                    f"src.{sid}.pension_reference_annual must be positive for a changed pension",
                    f"src.{sid}.pension_reference_annual",
                )
            exempt = fraction_of(
                exempt,
                c.amount(f"src.{sid}.pension_changed_annual").betrag,
                reference.betrag,
                ab_cent("§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. aa Satz 6 EStG (cents kept)"),
            )
    return max(ZERO, annual - exempt)


def _lifetime_share(c: Calc, age: int) -> Decimal:
    """Ertragsanteil in percent from the table of § 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. bb Satz 4."""
    shares = table(c, "pensions.annuity_yield_share")
    steps = sorted(int(key) for key in shares)
    return shares[str(max(key for key in steps if key <= age))]


_BB_ROUNDING = "§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. bb EStG (no rounding stated, cents kept)"


def _annuity(c: Calc, sid: str, annual: Euro) -> Euro:
    age = _whole_number(c, f"src.{sid}.pension_start_age", 0)
    return annual.mal(prozent(_lifetime_share(c, age)), ab_cent(_BB_ROUNDING))


def _temporary(c: Calc, sid: str, annual: Euro, term_key: str = "pension_term_years") -> Euro:
    """Abgekuerzte Leibrente: Ertragsanteil by term (§ 55 Abs. 2 EStDV), or by age where the table says so."""
    age = _whole_number(c, f"src.{sid}.pension_start_age", 0)
    term = _whole_number(c, f"src.{sid}.{term_key}", 1)
    if term >= int(c.param_number("pensions.temporary_annuity_lifetime_term")):
        percent = _lifetime_share(c, age)
    else:
        rows = table(c, "pensions.temporary_annuity_yield_share")
        row = rows[str(max(key for key in (int(k) for k in rows) if key <= term))]
        limit = row.get("age")
        percent = _lifetime_share(c, age) if limit is not None and age >= int(limit) else row["percent"]
    return annual.mal(prozent(percent), ab_cent("§ 55 Abs. 2 EStDV (no rounding stated, cents kept)"))


def _payout(c: Calc, sid: str, annual: Euro) -> Euro:
    """Payout notice of § 22 Nr. 5 (Satz 7): fully taxable lines, Ertragsanteil line, taxable difference."""
    full = c.amount(f"src.{sid}.pension_payout_full", ZERO)
    life = c.amount(f"src.{sid}.pension_payout_life_annuity", ZERO)
    difference = c.amount(f"src.{sid}.pension_payout_difference", ZERO)
    if min(full, life, difference) < ZERO:
        line = "full" if full < ZERO else "life_annuity" if life < ZERO else "difference"
        raise c.unsupported(
            "negative_amount",
            f"Source {sid}: the lines of a payout notice must not be negative",
            f"src.{sid}.pension_payout_{line}",
        )
    if full + life + difference > annual:
        raise c.unsupported(
            "pension_payout_too_high",
            f"Source {sid}: the taxable lines of the payout notice exceed the payments",
            f"src.{sid}.pension_payout_full",
        )
    yield_part = ZERO
    if life > ZERO:
        age = _whole_number(c, f"src.{sid}.pension_start_age", 0)
        yield_part = life.mal(
            prozent(_lifetime_share(c, age)), ab_cent("§ 22 Nr. 5 Satz 2 Buchst. a EStG (cents kept)")
        )
    return full + yield_part + difference


def _opening_clause(c: Calc, sid: str, annual: Euro) -> Euro:
    """Opening clause (Satz 2 of Doppelbuchst. bb): the certified percentage is taxed with the Ertragsanteil,
    the rest with the Besteuerungsanteil. One-off payments are not taxed as far as the clause applies
    (BMF 19.08.2013, Rz. 256, 257)."""
    key = f"src.{sid}.pension_opening_share"
    percent = c.number(key)
    if not 0 < percent <= 100:
        raise c.unsupported("number_out_of_range", f"{key} must lie between 0 and 100", key)
    one_off = money(c, f"src.{sid}.pension_one_off")
    if one_off > annual:
        raise c.unsupported(
            "pension_one_off_too_high",
            f"Source {sid}: the one-off payment is part of the annual amount",
            f"src.{sid}.pension_one_off",
        )
    if one_off > ZERO and _start_year(c, sid) < c.year:
        raise c.unsupported(
            "pension_one_off_later",
            f"Source {sid}: a one-off payment after the first year is a benefit of its own, enter it as "
            "another pension that starts in this year",
            f"src.{sid}.pension_one_off",
        )
    rounding = ab_cent("§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. bb Satz 2 EStG (cents kept)")
    part = prozent(percent)
    rest = annual - annual.mal(part, rounding)
    current = (annual - one_off).mal(part, rounding)
    if c.has_fact(f"src.{sid}.pension_opening_term_years"):
        yield_part = _temporary(c, sid, current, "pension_opening_term_years")
    else:
        yield_part = _annuity(c, sid, current)
    return _statutory(c, sid, rest, Decimal(1) - part) + yield_part


def _with_besteuerungsanteil(c: Calc, sid: str, annual: Euro) -> Euro:
    if c.flag(f"src.{sid}.pension_opening_clause", False):
        return _opening_clause(c, sid, annual)
    return _statutory(c, sid, annual)


def fund_relief(c: Calc, sid: str, annual: Euro) -> Euro:
    """Tax-free part of a benefit from a pension fund (Nr. 2 of the payout notice), see `_fund`."""
    start = _start_year(c, sid)
    base_key = f"src.{sid}.pension_fund_base"
    base = c.amount(base_key)
    if base <= ZERO:
        raise c.unsupported("service_pension_base_missing", f"{base_key} must be positive", base_key)
    kept = MONTHS_PER_YEAR - months_fact(c, f"src.{sid}.pension_fund_gap_months")
    allowance, extra = capped_relief(table_row(c, start), base, relief_share(c, start, base), kept)
    return min(annual, allowance + extra)


def _fund(c: Calc, sid: str, annual: Euro) -> Euro:
    """Pension fund, Nr. 2 of the payout notice (§ 22 Nr. 5 Satz 11): the reliefs of § 19 Abs. 2 and the lump
    sum of § 9a Satz 1 Nr. 1 Buchst. b (or higher costs) apply, so the result is income after costs.

    `src.<id>.pension_fund_base` is the base of the relief, `pension_fund_gap_months` the full months of the
    year without payment. The maximum of the relief holds for all such benefits of a person together, so a
    second one or civil servant pensions beside it are refused.
    """
    kind_key = f"src.{sid}.pension_kind"
    owner = next(s.taxpayer_id for s in c.assessment.sources if s.id == sid)
    funds = [
        other
        for other in c.assessment.sources_of(owner, "pension")
        if c.text(f"src.{other}.pension_kind") == "payout_fund"
    ]
    if len(funds) > 1 or c.get("service_pension_gross", owner) > ZERO:
        raise c.unsupported(
            "pension_fund_with_service_pension",
            "Several benefits with the relief of § 19 Abs. 2 EStG, one of them from a pension fund",
            kind_key,
        )
    left = annual - fund_relief(c, sid, annual)
    lump_sum = min(left, c.param_amount("pensions.service_pension_lump_sum"))
    costs, unions = costs_and_union_fees(c, f"src.{sid}.pension_costs", f"src.{sid}.pension_union_fees")
    return left - max(costs, lump_sum) - unions


@node("pension_taxable_part", entity="source", citation="§ 22 Nr. 1 Satz 3 Buchst. a, Nr. 5 EStG")
def pension_taxable_part(c: Calc) -> Euro:
    """Taxable part of one pension or payout notice, before the lump sum for income-related expenses (only a
    pension fund has its own lump sum, already deducted)."""
    sid = c.entity_id
    annual = c.amount(f"src.{sid}.pension_annual")
    kind = c.text(f"src.{sid}.pension_kind")
    handlers = {
        "statutory": _with_besteuerungsanteil,
        "annuity": _annuity,
        "temporary": _temporary,
        "payout": _payout,
        "payout_share": _statutory,
        "payout_fund": _fund,
    }
    if kind not in handlers:
        raise c.unsupported(
            "unknown_choice",
            "This pension kind is not supported (statutory, annuity, temporary, payout, payout_share, "
            "payout_fund)",
            f"src.{sid}.pension_kind",
        )
    treaty_method(c, sid)  # refuses a foreign pension whose treatment is not settled
    return handlers[kind](c, sid, annual)


@node("pension_income", entity="taxpayer", citation="§ 22 Nr. 1, 5, § 9a Satz 1 Nr. 3 EStG")
def pension_income(c: Calc) -> Euro:
    """Income from pensions: taxable parts minus the costs or the lump sum (`pension_expenses`). Pensions that
    a treaty exempts are not part of it, they only raise the tax rate (`exempt_pension_income`)."""
    result = ZERO - c.get("pension_expenses").pensions
    for sid in c.assessment.sources_of(c.entity_id, "pension"):
        if treaty_method(c, sid) != "exempt":
            result = result + c.get("pension_taxable_part", sid)
    return result
