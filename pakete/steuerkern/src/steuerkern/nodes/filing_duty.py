"""Duty to file an income tax return (§ 25 Abs. 3 EStG, § 56 EStDV)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, is_joint
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes._wage_certificate import withheld

Doubt = Literal["abroad", "separate", "no_wage_tax"]


@dataclass(frozen=True, slots=True)
class FilingDuty:
    """`state` is "must" (with the sections in `reasons`), "voluntary" or "unknown" (with the `doubt`).

    A missing answer gives no value at all: the node is incomplete and names the keys."""

    state: Literal["must", "voluntary", "unknown"]
    reasons: tuple[str, ...] = ()
    doubt: Doubt | None = None


def _section(number: str) -> str:
    return "§ 32d Abs. 3 EStG" if number == "32d" else f"§ 46 Abs. 2 Nr. {number} EStG"


def _basic_allowance(c: Calc) -> Euro:
    """End of the zero zone of § 32a Abs. 1 Satz 2 Nr. 1 EStG, twice for spouses assessed jointly."""
    allowance = Euro(c.tariff.einkommensteuer.zonen[0].bis or 0)
    return allowance + allowance if is_joint(c) else allowance


@node("filing_duty", citation="§ 25 Abs. 3 EStG, § 56 EStDV, § 46 Abs. 2 EStG")
def filing_duty(c: Calc) -> FilingDuty:
    """Whether the return must be filed.

    - § 56 Satz 2 EStDV: a loss under § 10d EStG carried forward to the start of the year obliges everybody.
      The amount of § 34a Abs. 3 Satz 3 EStG is named there too; § 34a is not supported.
    - With wages that had wage tax withheld (also pensions of former civil servants): the cases of § 46 Abs. 2
      EStG (`assessment_reason`), § 56 Satz 1 Nr. 1 Buchst. b and Nr. 2 Buchst. b EStDV.
    - Otherwise: total income above the basic allowance, for spouses assessed jointly above twice the
      allowance (Nr. 1 Buchst. a, Nr. 2 Buchst. a). Capital income counts only where the tariff applies by
      law: at the flat rate it is no part of the total income (§ 2 Abs. 5b EStG), and the application of
      § 32d Abs. 6 EStG makes no duty.

    Unknown, never "voluntary", where the law read here gives no certain answer:
    - `abroad`: no home in Germany for all or part of the year; § 56 EStDV is about people who are liable
      without limits, and only a case of § 46 or a loss is certain then.
    - `separate`: spouses of whom one chooses § 26a EStG are in neither number of § 56 Satz 1 EStDV.
    - `no_wage_tax`: wages without any wage tax and a total income above the allowance. § 46 EStG asks for tax
      that was in fact withheld (BFH 07.03.2023, VI B 4/22).

    A request by the tax office (§ 149 Abs. 1 Satz 2 AO) obliges too and cannot be known here.
    """
    ids = c.assessment.taxpayer_ids()
    abroad = any(
        c.flag(f"tp.{tid}.{name}", False) for tid in ids for name in ("lives_abroad", "part_year_residence")
    )
    if limited_liability(c):
        return FilingDuty("unknown", doubt="abroad")
    if any(c.get("loss_opening", tid) > ZERO for tid in ids):
        return FilingDuty("must", ("§ 56 Satz 2 EStDV",))
    reason = c.get("assessment_reason")
    if reason.kind == "mandatory":
        return FilingDuty("must", tuple(_section(number) for number in reason.numbers))
    if abroad:
        return FilingDuty("unknown", doubt="abroad")
    jobs = [source for tid in ids for source in c.assessment.sources_of(tid, "employment")]
    if any(withheld(c, source, "wage_tax", required=True) > ZERO for source in jobs):
        for tid in ids:
            if len(c.assessment.sources_of(tid, "employment")) > 1:
                # Nr. 5a: only the certificates show it, so without the answer nothing is promised.
                c.flag(f"tp.{tid}.bonus_without_earlier_wages")
        return FilingDuty("voluntary")
    if c.assessment.filing == "separate":
        return FilingDuty("unknown", doubt="separate")
    if c.get("total_income") - c.get("capital_income_in_sum") <= _basic_allowance(c):
        return FilingDuty("voluntary")
    if jobs:
        return FilingDuty("unknown", doubt="no_wage_tax")
    letter = "Nr. 1" if is_joint(c) else "Nr. 2"
    return FilingDuty("must", (f"§ 56 Satz 1 {letter} Buchst. a EStDV",))
