"""Moving costs of employees (R 9.9 LStR with §§ 6 to 10 BUKG), E3j. Spec: docs/engine/e3j-small-gaps.md."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, table, whole_number
from steuerkern.nodes.foreign import not_fully_taxable

MAX_PERSONS = 20


def _amounts(c: Calc, sid: str, moved: date) -> dict[str, Any]:
    """The amounts in force on the day the household goods were loaded (keys YYYY_MM_DD)."""
    entries = table(c, "employment.moving_amounts")
    valid = [start for start in sorted(entries) if date.fromisoformat(start.replace("_", "-")) <= moved]
    if not valid:
        raise c.unsupported(
            "moving_date_without_amounts",
            "Moving costs: no amounts on file for the day of the move",
            f"src.{sid}.moving_date",
        )
    amounts: dict[str, Any] = entries[valid[-1]]
    return amounts


def _lump_sum(c: Calc, sid: str, amounts: dict[str, Any]) -> Euro:
    """§ 10 BUKG: person entitled, every other person of the household, 50 percent for a second move."""
    if not c.flag(f"src.{sid}.moving_own_dwelling"):
        return Euro(amounts["without_dwelling"])
    others = whole_number(c, f"src.{sid}.moving_other_persons", MAX_PERSONS)
    movers = [
        s.id for s in c.assessment.sources if s.kind == "employment" and c.flag(f"src.{s.id}.moving", False)
    ]
    if len(movers) > 1 and others > 0:
        raise c.unsupported(
            "moving_several",
            "Several moves with moving costs and further persons: each person counts only once "
            "(§ 10 Abs. 6 BUKG), who counts them is not asked",
            f"src.{sid}.moving_other_persons",
        )
    result = Euro(amounts["entitled"]) + Euro(amounts["other_person"]).mal(
        Decimal(others), ab_cent("§ 10 Abs. 1 BUKG: amount per person (exact)")
    )
    if c.flag(f"src.{sid}.moving_again_within_five_years", False):
        result = result + result.mal(
            prozent(c.param_number("employment.moving_frequency_supplement")),
            ab_cent("§ 10 Abs. 5 BUKG (cents kept)"),
        )
    return result


def _move(c: Calc, sid: str) -> Euro:
    key = f"src.{sid}.moving_abroad"
    # With a residence abroad or a move to or from Germany in the year the answer must be given.
    if c.flag(key) if not_fully_taxable(c, c.entity_id) else c.flag(key, False):
        raise c.unsupported(
            "moving_abroad",
            f"Source {sid}: a move from or to another country (AUV) is not supported yet",
            key,
        )
    moved = c.day(f"src.{sid}.moving_date")
    amounts = _amounts(c, sid, moved)
    costs = (
        c.amount(f"src.{sid}.moving_transport", ZERO)
        + c.amount(f"src.{sid}.moving_travel", ZERO)
        + c.amount(f"src.{sid}.moving_double_rent", ZERO)
        + c.amount(f"src.{sid}.moving_agent_fees", ZERO)
    )
    for n in range(1, whole_number(c, f"src.{sid}.moving_tuition_children", MAX_PERSONS) + 1):
        costs = costs + min(c.amount(f"src.{sid}.moving_child_{n}_tuition"), Euro(amounts["tuition"]))
    other = c.amount(f"src.{sid}.moving_other_costs", ZERO)
    # The lump sum belongs to the year of the move and not to a double household (R 9.11 Abs. 9 LStR).
    if moved.year == c.year and not c.flag(f"src.{sid}.moving_double_household", False):
        other = max(other, _lump_sum(c, sid, amounts))
    return max(ZERO, costs + other - c.amount(f"src.{sid}.moving_reimbursement", ZERO))


@node("moving_expenses", entity="taxpayer", citation="§ 9 Abs. 1 Satz 1 EStG")
def moving_expenses(c: Calc) -> Euro:
    """Costs of a move for work: transport, travel, double rent, agent for a rented home, extra tuition (cap
    per child) and the other costs as a lump sum or, if higher, as proven. Reimbursements are deducted.

    That the move has a professional reason (new job, one hour less travel per day) is the user's statement.
    """
    result = ZERO
    for sid in c.assessment.sources_of(c.entity_id, "employment"):
        if c.flag(f"src.{sid}.moving", False):
            result = result + _move(c, sid)
    return result
