"""Versorgungsbezuege (§ 19 Abs. 2 EStG): civil servant pensions and company pensions from direct commitments.

They are part of the wage of an employment source (line 3 of the wage tax certificate). Facts per employment
source (all optional, 0 without Versorgungsbezuege):
  src.<id>.service_pension_gross       part of the gross wage that are Versorgungsbezuege
  src.<id>.service_pension_start_year  year the benefit started (decides percentage, maximum and Zuschlag)
  src.<id>.service_pension_base        Bemessungsgrundlage: 12 x first full month plus special payments
  src.<id>.service_pension_gap_months  full calendar months of the year without payment (each reduces by 1/12)
  src.<id>.service_pension_costs       work expenses for these benefits, instead of the lump sum of 102 EUR
  src.<id>.service_pension_union_fees  union fees, from 2026 beside the lump sum (§ 9a Satz 3)
One-off payments, only read if src.<id>.service_pension_one_off is true (docs/engine/e3o-employment.md):
  src.<id>.service_pension_special     death grant, lump sum or arrears (certificate Nr. 32, part of Nr. 8)
  src.<id>.service_pension_multi_year  benefits for several years (Nr. 9, not in Nr. 8; since 2025 in Nr. 3)
  src.<id>.service_pension_one_off_start_year  start year for them, if not service_pension_start_year
  src.<id>.service_pension_multi_year_costs    work expenses for the benefits for several years
  src.<id>.service_pension_concentrated        the benefits for several years were paid in one year (§ 34)
See docs/engine/e3d-pensions.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, auf_cent, auf_euro, prozent
from steuerkern.nodes._common import (
    MONTHS_PER_YEAR,
    ZERO,
    fraction_of,
    months_fact,
    table,
    total,
    whole_number,
)
from steuerkern.nodes._wage_certificate import gross_wage
from steuerkern.nodes.assets import costs_and_union_fees, money

_FIRST_ROW = 2005  # "bis 2005" is one row of the table
_LAST_ROW = 2058  # the last row is 0; all later starts use it


@dataclass(frozen=True)
class _Benefit:
    sid: str
    current: Euro  # paid every month, with a base and months without payment
    special: Euro  # death grant, lump sum, arrears: a benefit of its own (BMF 19.08.2013, Rz. 182 to 185)
    several_years: Euro

    @property
    def gross(self) -> Euro:
        return self.current + self.special + self.several_years


def _benefits(c: Calc) -> list[_Benefit]:
    result: list[_Benefit] = []
    for sid in c.assessment.sources_of(c.entity_id, "employment"):
        regular = c.amount(f"src.{sid}.service_pension_gross", ZERO)
        special = several_years = ZERO
        if c.flag(f"src.{sid}.service_pension_one_off", False):
            special = money(c, f"src.{sid}.service_pension_special")
            several_years = money(c, f"src.{sid}.service_pension_multi_year")
        if special > max(ZERO, regular):
            raise c.unsupported(
                "service_pension_special_too_high",
                f"Source {sid}: death grants, lump sums and arrears are part of the Versorgungsbezuege",
                f"src.{sid}.service_pension_special",
            )
        if regular < ZERO or regular + several_years > gross_wage(c, sid):
            raise c.unsupported(
                "service_pension_too_high",
                f"Source {sid}: Versorgungsbezuege must be between 0 and the gross wage",
                f"src.{sid}.service_pension_gross",
            )
        if regular + several_years > ZERO:
            result.append(_Benefit(sid, regular - special, special, several_years))
    return result


@node("service_pension_gross", entity="taxpayer", citation="§ 19 Abs. 2 EStG")
def service_pension_gross(c: Calc) -> Euro:
    """Versorgungsbezuege of the taxpayer: the part of the wages from civil servant or company pensions."""
    return total(benefit.gross for benefit in _benefits(c))


def _start_year(c: Calc, sid: str) -> int:
    return whole_number(c, f"src.{sid}.service_pension_start_year", c.year, required=True)


def _one_off_start_year(c: Calc, sid: str) -> int:
    own = f"src.{sid}.service_pension_one_off_start_year"
    if not c.has_fact(own) and c.has_fact(f"src.{sid}.service_pension_start_year"):
        return _start_year(c, sid)
    return whole_number(c, own, c.year, required=True)


def table_row(c: Calc, year: int) -> dict[str, Any]:
    """Row (percent, max, surcharge) of § 19 Abs. 2 Satz 3 for a benefit that started in `year`."""
    row: dict[str, Any] = table(c, "pensions.service_pension_table")[
        str(min(_LAST_ROW, max(_FIRST_ROW, year)))
    ]
    return row


_UP_CENT = auf_cent("Programmablaufplan Lohnsteuer (BMF) MZTABFB: FVB rounded up to the cent")
_UP_EURO = auf_euro("Programmablaufplan Lohnsteuer (BMF) MZTABFB: maximum, Zuschlag up to the euro")


def relief_share(c: Calc, year: int, base: Euro) -> Euro:
    """Percentage of the start year on a base, before the maximum."""
    return base.mal(prozent(table_row(c, year)["percent"]), _UP_CENT)


def capped_relief(first_row: dict[str, Any], base: Euro, share: Euro, kept: int) -> tuple[Euro, Euro]:
    """Versorgungsfreibetrag and Zuschlag of a base for `kept` months, capped by the row of the first year."""
    maximum, surcharge = Euro(first_row["max"]), Euro(first_row["surcharge"])
    allowance = min(share, maximum)
    extra = min(surcharge, Euro.gerundet((base - allowance).betrag, _UP_EURO))
    if kept == MONTHS_PER_YEAR:
        return allowance, extra
    rounding = _UP_EURO if share >= maximum else _UP_CENT
    return (
        fraction_of(allowance, kept, MONTHS_PER_YEAR, rounding),
        fraction_of(extra, kept, MONTHS_PER_YEAR, _UP_EURO),
    )


@node("service_pension_relief", entity="taxpayer", citation="§ 19 Abs. 2 Satz 3 bis 12 EStG")
def service_pension_relief(c: Calc) -> Euro:
    """Versorgungsfreibetrag plus Zuschlag zum Versorgungsfreibetrag, at most the Versorgungsbezuege.

    Percentage of each benefit follows its own start year; the maximum and the Zuschlag follow the year of the
    first benefit (Satz 6). The Zuschlag is limited to the base minus the Versorgungsfreibetrag (Satz 5).
    Both amounts are reduced by 1/12 for every full month without payment (Satz 12; with several benefits the
    months must agree). Death grants, lump sums, arrears and benefits for several years are benefits of their
    own: the amount paid is the base, there is no reduction by twelfths, and together with the monthly
    benefits the maximum and the Zuschlag of the year apply once (BMF 19.08.2013, Rz. 182 to 185).

    Rounding: § 19 Abs. 2 EStG states none. The Versorgungsfreibetrag from the percentage is rounded up to the
    cent, the maximum and the Zuschlag (also after the 1/12 reduction) up to full euros, the same as the
    official Programmablaufplan fuer den Lohnsteuerabzug (BMF, § 39b Abs. 6 EStG, section MZTABFB, 2026:
    FVB ROUND_UP at scale 2, HFVB/FVBZ ROUND_UP at scale 0). R 19.8 LStR could not be read (open point).
    """
    benefits = _benefits(c)
    if not benefits:
        return ZERO
    current = [b for b in benefits if b.current > ZERO]
    one_off = [b for b in benefits if b.special + b.several_years > ZERO]
    starts = {b.sid: _start_year(c, b.sid) for b in current}
    one_off_starts = {b.sid: _one_off_start_year(c, b.sid) for b in one_off}
    gaps = {months_fact(c, f"src.{b.sid}.service_pension_gap_months") for b in current}
    if len(gaps) > 1:
        raise c.unsupported(
            "service_pension_gaps_differ",
            "Several Versorgungsbezuege with different months without payment (Satz 12)",
            f"src.{current[0].sid}.service_pension_gap_months",
        )
    first_row = table_row(c, min([*starts.values(), *one_off_starts.values()]))
    maximum, surcharge = Euro(first_row["max"]), Euro(first_row["surcharge"])

    base_total = share_total = ZERO
    for benefit in current:
        key = f"src.{benefit.sid}.service_pension_base"
        base = c.amount(key)
        if base <= ZERO:
            raise c.unsupported("service_pension_base_missing", f"{key} must be positive", key)
        base_total = base_total + base
        share_total = share_total + relief_share(c, starts[benefit.sid], base)
    kept = MONTHS_PER_YEAR - (next(iter(gaps)) if gaps else 0)
    allowance, extra = capped_relief(first_row, base_total, share_total, kept)
    paid_total = one_off_share = ZERO
    for benefit in one_off:
        paid = benefit.special + benefit.several_years
        paid_total = paid_total + paid
        one_off_share = one_off_share + relief_share(c, one_off_starts[benefit.sid], paid)
    one_off_allowance, one_off_extra = capped_relief(first_row, paid_total, one_off_share, MONTHS_PER_YEAR)
    whole = min(maximum, allowance + one_off_allowance) + min(surcharge, extra + one_off_extra)
    return min(whole, c.get("service_pension_gross"))


def _costs(c: Calc) -> tuple[Euro, Euro, Euro]:
    """Work expenses for the benefits: (for benefits for several years, for all others, union fees beside the
    lump sum)."""
    several_years = other = unions = ZERO
    for benefit in _benefits(c):
        own, fees = costs_and_union_fees(
            c, f"src.{benefit.sid}.service_pension_costs", f"src.{benefit.sid}.service_pension_union_fees"
        )
        other, unions = other + own, unions + fees
        if benefit.several_years > ZERO:
            several_years = several_years + money(c, f"src.{benefit.sid}.service_pension_multi_year_costs")
    return several_years, other, unions


@node(
    "service_pension_expenses",
    entity="taxpayer",
    citation="§ 9 Abs. 1, § 9a Satz 1 Nr. 1 Buchst. b, Satz 3 EStG",
)
def service_pension_expenses(c: Calc) -> Euro:
    """Work expenses for the Versorgungsbezuege or, if higher, the lump sum of 102 EUR, which is never more
    than what is left after the relief (§ 9a Satz 2). From 2026 union fees come on top (Satz 3)."""
    left = c.get("service_pension_gross") - c.get("service_pension_relief")
    several_years, other, unions = _costs(c)
    return max(several_years + other, min(left, c.param_amount("pensions.service_pension_lump_sum"))) + unions


@node("service_pension_income", entity="taxpayer", citation="§ 19 Abs. 2, § 9a Satz 1 Nr. 1 Buchst. b EStG")
def service_pension_income(c: Calc) -> Euro:
    """Income from Versorgungsbezuege: after the relief minus the work expenses or their lump sum."""
    if c.get("service_pension_gross") == ZERO:
        return ZERO
    return (
        c.get("service_pension_gross") - c.get("service_pension_relief") - c.get("service_pension_expenses")
    )


@node("service_pension_extraordinary", entity="taxpayer", citation="§ 34 Abs. 2 Nr. 4 EStG")
def service_pension_extraordinary(c: Calc) -> Euro:
    """Income from benefits for several years that gets the five-year rule.

    Only if they were paid in one year. Their own costs reduce them; the relief and the other costs reduce
    them only as far as the ordinary benefits do not cover them, the same as the employee lump sum
    (H 34.4 EStH).
    """
    gross = total(
        benefit.several_years
        for benefit in _benefits(c)
        if benefit.several_years > ZERO and c.flag(f"src.{benefit.sid}.service_pension_concentrated")
    )
    if gross == ZERO:
        return ZERO
    several_years, other, unions = _costs(c)
    expenses = c.get("service_pension_expenses")
    direct = several_years if several_years + other + unions == expenses else ZERO
    ordinary = c.get("service_pension_gross") - gross
    shared = c.get("service_pension_relief") + expenses - direct
    return max(ZERO, gross - direct - max(ZERO, shared - ordinary))
