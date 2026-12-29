"""Home office of business sources with cash accounting, shared with the employee nodes. Not a node module.

The day rate has one cap for the whole business and professional activity (§ 4 Abs. 5 Satz 1 Nr. 6c Satz 1
EStG). Business days are counted first, because they reduce the profit directly while employee expenses only
count above the lump sum.
"""

from __future__ import annotations

from steuerkern.engine import Calc
from steuerkern.nodes._common import MONTHS_PER_YEAR, days_in_year, whole_number

# Kinds with cash accounting and disposals: `business.BUSINESS_KINDS` and farms (no node imports here).
KINDS = ("business", "self_employed", "agriculture")


def cash_accounting_sources(c: Calc, tid: str) -> list[str]:
    return [
        sid
        for kind in KINDS
        for sid in c.assessment.sources_of(tid, kind)
        if c.flag(f"src.{sid}.cash_accounting", False)
    ]


def uses_flat_expenses(c: Calc, sid: str) -> bool:
    """Flat expense rates (EStH H 18.2) replace all actual expenses of the source."""
    if c.text(f"src.{sid}.eur_flat_activity", "none") == "none":
        return False
    return c.flag(f"src.{sid}.eur_flat_use")


def day_rate_days(c: Calc, sid: str) -> int:
    """Home office days of one source without the days in months with a deducted home office room."""
    if uses_flat_expenses(c, sid):
        return 0
    days = whole_number(c, f"src.{sid}.home_office_days", days_in_year(c.year))
    if c.flag(f"src.{sid}.home_office_room", False):
        days -= whole_number(c, f"src.{sid}.home_office_days_in_room_months", days, required=days > 0)
    return days


def business_days(c: Calc, tid: str) -> int:
    return sum(day_rate_days(c, sid) for sid in cash_accounting_sources(c, tid))


def room_months(c: Calc, sid: str) -> int:
    if uses_flat_expenses(c, sid) or not c.flag(f"src.{sid}.home_office_room", False):
        return 0
    return whole_number(c, f"src.{sid}.home_office_room_months", MONTHS_PER_YEAR, required=True)


def business_room_months(c: Calc, tid: str) -> int:
    return sum(room_months(c, sid) for sid in cash_accounting_sources(c, tid))
