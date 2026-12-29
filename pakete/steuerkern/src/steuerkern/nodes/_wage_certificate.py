"""The wage tax certificate as it is printed in the year (docs/engine/e3i-years.md).

Until 2024 the employer taxed severance and pay for several years at the reduced rate. The certificate then
shows them beside the gross wage (Nr. 9 and 10) with their own withheld taxes (Nr. 11 to 13). From 2025 on
they are part of the gross wage. `employment.reduced_wages_in_gross` says which of the two applies:
  src.<id>.reduced_wages                Nr. 10, not contained in `gross_wage`
  src.<id>.reduced_wage_tax             Nr. 11
  src.<id>.reduced_solidarity_withheld  Nr. 12
  src.<id>.reduced_church_tax_withheld  Nr. 13
"""

from __future__ import annotations

from steuerkern.engine import Calc
from steuerkern.geld import Euro
from steuerkern.nodes._common import ZERO
from steuerkern.nodes.assets import money

_REDUCED = {
    "wage_tax": "reduced_wage_tax",
    "solidarity_withheld": "reduced_solidarity_withheld",
    "church_tax_withheld": "reduced_church_tax_withheld",
}


def _beside_gross(c: Calc) -> bool:
    return c.param_number("employment.reduced_wages_in_gross") == 0


def reduced_wages(c: Calc, sid: str) -> Euro:
    """Severance and pay for several years that stand beside the gross wage (Nr. 10 until 2024)."""
    return money(c, f"src.{sid}.reduced_wages") if _beside_gross(c) else ZERO


def _reduced_pay(c: Calc, sid: str) -> Euro:
    """Nr. 9 and 10 together."""
    if c.flag(f"src.{sid}.service_pension_one_off", False):
        return money(c, f"src.{sid}.service_pension_multi_year") + reduced_wages(c, sid)
    return reduced_wages(c, sid)


def gross_wage(c: Calc, sid: str) -> Euro:
    """All taxable pay of the certificate, whichever number it stands in."""
    result = c.amount(f"src.{sid}.gross_wage")
    return result + _reduced_pay(c, sid) if _beside_gross(c) else result


def withheld(c: Calc, sid: str, field: str, *, required: bool = False) -> Euro:
    """Tax withheld on all pay of the certificate."""

    def amount(key: str) -> Euro:
        return c.amount(f"src.{sid}.{key}") if required else c.amount(f"src.{sid}.{key}", ZERO)

    result = amount(field)
    if _beside_gross(c) and _reduced_pay(c, sid) > ZERO:
        result = result + amount(_REDUCED[field])
    return result
