"""Tax free allowances for volunteer work next to the main job (§ 3 Nr. 26, 26a and 26b EStG).

Activities outside an employment; what stays taxable counts as self-employed income (§ 18 EStG). The same
work as an employee is in `nodes/side_job.py`. See docs/engine/e3g-business.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, total
from steuerkern.nodes.assets import money
from steuerkern.nodes.side_job import allowance_left, has_side_job_pay


def taxable_surplus(income: Euro, expenses: Euro, allowance: Euro) -> Euro:
    """§ 3 Nr. 26 Satz 2: expenses count only as far as they exceed the tax free receipts (may be a loss)."""
    exempt = min(income, allowance)
    return income - exempt - max(ZERO, expenses - exempt)


@node("volunteer_income", entity="taxpayer", citation="§ 3 Nr. 26, 26a und 26b, § 18 EStG")
def volunteer_income(c: Calc) -> Euro:
    """Taxable part of allowances for instructors and carers (with guardians, one common limit) and of the
    allowance for other honorary work. Without the conditions of the law nothing is tax free. A loss
    counts only for an activity that is meant to make a profit (§ 2 Abs. 1, § 15 Abs. 2, § 18 EStG)."""
    tid = c.entity_id
    instructor = money(c, f"tp.{tid}.volunteer_instructor_income")
    guardian = money(c, f"tp.{tid}.volunteer_guardian_income")
    honorary = money(c, f"tp.{tid}.volunteer_honorary_income")
    instructor_costs = money(c, f"tp.{tid}.volunteer_instructor_expenses")
    honorary_costs = money(c, f"tp.{tid}.volunteer_honorary_expenses")
    if c.flag(f"tp.{tid}.volunteer_as_employee", False) and not has_side_job_pay(c, tid):
        raise c.unsupported(
            "volunteer_as_employee",
            "Pay as an employee belongs into the facts of the side job (`side_job_*`), which are empty",
            f"tp.{tid}.volunteer_as_employee",
        )
    if instructor + guardian + honorary + instructor_costs + honorary_costs == ZERO:
        return ZERO
    c.flag(f"tp.{tid}.volunteer_as_employee")  # has to be answered
    met = c.flag(f"tp.{tid}.volunteer_conditions_met")
    first = allowance_left(c, tid, "instructor") if met and instructor + guardian > ZERO else ZERO
    second = allowance_left(c, tid, "honorary") if met and honorary > ZERO else ZERO
    results = (
        taxable_surplus(instructor + guardian, instructor_costs, first),
        taxable_surplus(honorary, honorary_costs, second),
    )
    if any(result < ZERO for result in results) and not c.flag(f"tp.{tid}.volunteer_profit_intent"):
        return total(max(ZERO, result) for result in results)
    return total(results)


__all__ = ["taxable_surplus", "volunteer_income"]
