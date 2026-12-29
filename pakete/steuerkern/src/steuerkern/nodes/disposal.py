"""Sale or closure of a business, practice or farm (§ 14, § 16, § 18 Abs. 3, § 34 EStG).

The gain is not part of the current profit (`src.<id>.profit` or `cash_profit`). It is taxed with the
five-year rule of § 34 Abs. 1 or, on request once in a lifetime, at the reduced rate of § 34 Abs. 3.
See docs/engine/e3g-business.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, total
from steuerkern.nodes._home_office import KINDS
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes.assets import money
from steuerkern.nodes.participations import Participation, participations_of


@dataclass(frozen=True, slots=True)
class Disposal:
    """Taxable disposal result of one taxpayer, split by how it is taxed."""

    taxable: Euro
    five_year: Euro
    reduced_rate: Euro


def _old_enough(c: Calc, tid: str, prefix: str, day: date) -> bool:
    """55th year of life completed (the day before the birthday) or permanently unable to work."""
    if c.flag(f"{prefix}disposal_incapable", False):
        return True
    birth = c.day(f"tp.{tid}.birth_date")
    year = birth.year + int(c.param_number("business.disposal_age"))
    # Born on 29 February: the year of life ends with 28 February.
    birthday = date(year, 3, 1) if (birth.month, birth.day) == (2, 29) else birth.replace(year=year)
    return day >= birthday - timedelta(days=1)


def _disposed(c: Calc, sid: str) -> bool:
    """The question has to be answered as soon as there is a sale price."""
    if c.has_fact(f"src.{sid}.disposal_price"):
        return c.flag(f"src.{sid}.disposal")
    return c.flag(f"src.{sid}.disposal", False)


@node("disposal_gain", entity="source", citation="§ 16 Abs. 2, § 18 Abs. 3 EStG")
def disposal_gain(c: Calc) -> Euro:
    """Sale price minus costs of the sale minus the value of the business assets (may be a loss)."""
    sid = c.entity_id
    if not _disposed(c, sid):
        return ZERO
    day = c.day(f"src.{sid}.disposal_date")
    if day.year != c.year:
        raise c.unsupported(
            "disposal_outside_year",
            f"Source {sid}: the sale or closure must lie in the assessment year",
            f"src.{sid}.disposal_date",
        )
    if c.flag(f"src.{sid}.disposal_special"):
        raise c.unsupported(
            "disposal_special",
            f"Source {sid}: sales with shares in companies, to oneself, of a part of the business or of a "
            "share, with reserves (§§ 6b, 6c), against a pension or instalments, over two years, division in "
            "kind or lease of the business are not supported: the entries for them (tax value of the "
            "part, value of the pension, state of the reserve) are not part of the questions",
            f"src.{sid}.disposal_special",
        )
    return (
        money(c, f"src.{sid}.disposal_price", None)
        - money(c, f"src.{sid}.disposal_costs")
        - c.amount(f"src.{sid}.disposal_assets_value")
    )


def taxable_disposal(c: Calc, tid: str, sid: str) -> Euro:
    """Gain or loss of one source after the allowance of § 16 Abs. 4 EStG."""
    gain = c.get("disposal_gain", sid)
    return _after_allowance(c, tid, f"src.{sid}.", gain) if _disposed(c, sid) else gain


def taxable_share_disposal(c: Calc, tid: str, entry: Participation) -> Euro:
    """Gain or loss from the sale of a share in a partnership after the allowance, which every partner gets
    in full and only here, not in the finding (R 16 Abs. 13 EStR)."""
    if entry.disposal is None:
        return ZERO
    return _after_allowance(c, tid, f"{entry.prefix}_", entry.disposal)


def _after_allowance(c: Calc, tid: str, prefix: str, gain: Euro) -> Euro:
    if not c.flag(f"{prefix}disposal_allowance_request", False):
        return gain
    if limited_liability(c):
        raise c.unsupported(
            "disposal_allowance_not_allowed",
            f"{prefix}: no allowance under § 16 Abs. 4 with limited liability (§ 50 Abs. 1 Satz 4 EStG)",
            f"{prefix}disposal_allowance_request",
        )
    day = c.day(f"{prefix}disposal_date")
    if c.flag(f"{prefix}disposal_allowance_used_before") or not _old_enough(c, tid, prefix, day):
        raise c.unsupported(
            "disposal_allowance_not_allowed",
            f"{prefix}: no allowance under § 16 Abs. 4 EStG",
            f"{prefix}disposal_allowance_request",
        )
    excess = max(ZERO, gain - c.param_amount("business.disposal_allowance_threshold"))
    allowance = max(ZERO, c.param_amount("business.disposal_allowance") - excess)
    return gain - min(allowance, max(ZERO, gain))


def disposals_of_kind(c: Calc, tid: str, kind: str) -> list[Euro]:
    own = [taxable_disposal(c, tid, sid) for sid in c.assessment.sources_of(tid, kind)]
    return own + [taxable_share_disposal(c, tid, entry) for entry in participations_of(c, tid, kind)]


def _sold(c: Calc, tid: str) -> list[tuple[str, Euro]]:
    """Fact prefix and taxable result of every sale or closure."""
    own = [
        (f"src.{sid}.", taxable_disposal(c, tid, sid))
        for kind in KINDS
        for sid in c.assessment.sources_of(tid, kind)
        if _disposed(c, sid)
    ]
    shares = participations_of(c, tid, *KINDS)
    return own + [
        (f"{entry.prefix}_", taxable_share_disposal(c, tid, entry))
        for entry in shares
        if entry.disposal is not None
    ]


def _disposals(c: Calc, tid: str) -> Disposal:
    taxable = five_year = reduced = ZERO
    allowances = reduced_requests = 0
    for prefix, gain in _sold(c, tid):
        day = c.day(f"{prefix}disposal_date")
        if c.flag(f"{prefix}disposal_allowance_request", False):
            allowances += 1
        taxable = taxable + gain
        if c.flag(f"{prefix}disposal_reduced_rate", False):
            reduced_requests += 1
            used = c.flag(f"{prefix}disposal_reduced_rate_used_before")
            if used or not _old_enough(c, tid, prefix, day):
                raise c.unsupported(
                    "disposal_reduced_rate_not_allowed",
                    f"{prefix}: no reduced rate under § 34 Abs. 3 EStG",
                    f"{prefix}disposal_reduced_rate",
                )
            # § 34 Abs. 3 Satz 1 and 3: only the part up to the limit; the rest stays under Abs. 1.
            part = min(max(ZERO, gain), c.param_amount("business.reduced_rate_cap"))
            reduced = reduced + part
            five_year = five_year + max(ZERO, gain) - part
        else:
            five_year = five_year + max(ZERO, gain)
    if allowances > 1 or reduced_requests > 1:
        raise c.unsupported(
            "disposal_relief_twice", "§ 16 Abs. 4 and § 34 Abs. 3 EStG apply to one disposal only"
        )
    return Disposal(taxable, five_year, reduced)


@node("disposal_income", entity="taxpayer", citation="§ 16 Abs. 1 und 4, § 18 Abs. 3 EStG")
def disposal_income(c: Calc) -> Euro:
    """Taxable gain or loss of all sales and closures of the taxpayer, after the allowance.

    Includes farms, whose part counts in `farm_disposal_income`."""
    return _disposals(c, c.entity_id).taxable


@node("disposal_five_year_income", entity="taxpayer", citation="§ 34 Abs. 1, Abs. 2 Nr. 1 EStG")
def disposal_five_year_income(c: Calc) -> Euro:
    """Taxable disposal gains that get the five-year rule, also the part of a gain above 5,000,000 EUR."""
    return _disposals(c, c.entity_id).five_year


@node("reduced_rate_income", citation="§ 34 Abs. 3 EStG")
def reduced_rate_income(c: Calc) -> Euro:
    """Disposal gains of all taxpayers for which the reduced rate is requested, each up to 5,000,000 EUR."""
    return total(_disposals(c, tid).reduced_rate for tid in c.assessment.taxpayer_ids())
