"""Duty to send the return electronically (§ 25 Abs. 4 EStG, § 60 Abs. 4 EStDV, § 13a Abs. 3 EStG)."""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.nodes._common import ZERO

PROFIT_KINDS = ("business", "self_employed", "agriculture")
# Assessment cases of § 46 Abs. 2 Nr. 2 to 7 EStG; Nr. 8 is the application, Nr. 1 does not lift the duty.
_LIFTING_NUMBERS = frozenset({"2", "3", "3a", "4", "4a", "5", "5a", "6", "7"})


@node("electronic_filing", citation="§ 25 Abs. 4 EStG, § 60 Abs. 4 EStDV, § 13a Abs. 3 Satz 4 EStG")
def electronic_filing(c: Calc) -> bool:
    """True if the return, or a part of it, must be sent electronically.

    A cash accounting (§ 60 Abs. 4 EStDV) and the average rates of a farm (§ 13a Abs. 3 Satz 4 EStG) must
    be sent in any case. Otherwise income from farms, business or self-employment needs it, unless the case
    is one of § 46 Abs. 2 Nr. 2 to 8 EStG; those presuppose wages. The waiver for hardship (§ 150 Abs. 8 AO)
    needs an application and is not decided here.
    """
    sources = [s for s in c.assessment.sources if s.kind in PROFIT_KINDS]
    if any(c.flag(f"src.{s.id}.cash_accounting", False) for s in sources) or any(
        c.flag(f"src.{s.id}.farm_average_rate", False) for s in sources if s.kind == "agriculture"
    ):
        return True
    ids = c.assessment.taxpayer_ids()
    if not sources and all(
        c.get("business_profit", tid) == ZERO
        and c.get("agriculture_income", tid) == ZERO
        and not c.get("participations", tid)
        for tid in ids
    ):
        return False
    if not any(c.assessment.sources_of(tid, "employment") for tid in ids):
        return True
    reason = c.get("assessment_reason")
    return reason.kind == "mandatory" and not _LIFTING_NUMBERS.intersection(reason.numbers)
