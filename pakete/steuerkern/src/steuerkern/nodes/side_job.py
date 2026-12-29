"""Tax-free allowances for a side job as an employee (§ 3 Nr. 26 and 26a EStG): trainers, carers and other
honorary work paid as wages, as far as the employer has not applied the allowance.

Facts per taxpayer, only read if `volunteer_as_employee` is true: `side_job_instructor_pay` and
`side_job_honorary_pay` (the pay), `side_job_instructor_costs` and `side_job_honorary_costs` (costs of the
job), `side_job_on_certificate` (whether the pay is part of the gross wage of the wage tax certificate). The
allowance exists once per person: what an employer already paid tax-free (`volunteer_<kind>_paid_tax_free`)
and the same work without an employment (`nodes/volunteer.py`) use up the same amount. Spec:
docs/engine/e3o-employment.md.
"""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO, total
from steuerkern.nodes._wage_certificate import gross_wage
from steuerkern.nodes.assets import money

KINDS = ("instructor", "honorary")


def allowance_left(c: Calc, tid: str, kind: str) -> Euro:
    """The yearly limit minus what an employer already paid tax free under the same number."""
    used = money(c, f"tp.{tid}.volunteer_{kind}_paid_tax_free", None)
    return max(ZERO, c.param_amount(f"business.volunteer_{kind}_allowance") - used)


def has_side_job_pay(c: Calc, tid: str) -> bool:
    return any(money(c, f"tp.{tid}.side_job_{kind}_pay") > ZERO for kind in KINDS)


def _pay(c: Calc, kind: str) -> Euro:
    tid = c.entity_id
    if not c.flag(f"tp.{tid}.volunteer_as_employee", False):
        return ZERO
    return money(c, f"tp.{tid}.side_job_{kind}_pay")


def _exempt(c: Calc, kind: str) -> Euro:
    tid = c.entity_id
    pay = _pay(c, kind)
    if pay == ZERO or not c.flag(f"tp.{tid}.volunteer_conditions_met"):
        return ZERO
    left = allowance_left(c, tid, kind)
    other = money(c, f"tp.{tid}.volunteer_{kind}_income")
    if kind == "instructor":
        other = other + money(c, f"tp.{tid}.volunteer_guardian_income")
    if other > ZERO and pay + other > left:
        raise c.unsupported(
            "side_job_allowance_split",
            f"The {kind} allowance does not cover the pay as an employee and the other income together; how "
            "it is split between them is not stated (§ 3 Nr. 26, 26a EStG)",
            f"tp.{tid}.side_job_{kind}_pay",
        )
    return min(pay, left)


@node("side_job_exempt", entity="taxpayer", citation="§ 3 Nr. 26 Satz 1, Nr. 26a Satz 1 EStG")
def side_job_exempt(c: Calc) -> Euro:
    """Pay of a side job as an employee that stays tax-free: per allowance at most what is left of it."""
    return total(_exempt(c, kind) for kind in KINDS)


@node("side_job_wages", entity="taxpayer", citation="§ 19 Abs. 1, § 3 Nr. 26, 26a EStG")
def side_job_wages(c: Calc) -> Euro:
    """Correction of the gross wages: pay on the certificate loses its tax-free part (negative), pay without
    a certificate adds the part above the allowance."""
    tid = c.entity_id
    pay = total(_pay(c, kind) for kind in KINDS)
    if pay == ZERO:
        return ZERO
    exempt = c.get("side_job_exempt")
    if not c.flag(f"tp.{tid}.side_job_on_certificate"):
        return pay - exempt
    sources = c.assessment.sources_of(tid, "employment")
    if pay > total(gross_wage(c, sid) for sid in sources) - c.get("service_pension_gross"):
        raise c.unsupported(
            "side_job_pay_not_in_wages",
            "The pay of the side job is higher than the wages of the certificates that contain it",
            f"tp.{tid}.side_job_on_certificate",
        )
    return ZERO - exempt


@node("side_job_costs", entity="taxpayer", citation="§ 3 Nr. 26 Satz 2, Nr. 26a Satz 3 EStG")
def side_job_costs(c: Calc) -> Euro:
    """Costs of the side job count only as far as they exceed its tax-free pay."""
    result = ZERO
    for kind in KINDS:
        if _pay(c, kind) > ZERO:
            costs = money(c, f"tp.{c.entity_id}.side_job_{kind}_costs")
            result = result + max(ZERO, costs - _exempt(c, kind))
    return result
