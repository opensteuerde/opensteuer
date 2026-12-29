"""Limited tax liability (§ 1 Abs. 4, §§ 49, 50 EStG, form ESt 1 C): a person who lives abroad all year and
does not apply for § 1 Abs. 3.

Only German income is entered. What § 50 Abs. 1 Satz 4 takes away is left out where it is computed (children,
burdens, special expenses, §§ 35a and 35c). Spec: docs/engine/e3r-foreign-church.md."""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_euro
from steuerkern.nodes._common import ZERO, fraction_of
from steuerkern.nodes._country import listed_state
from steuerkern.nodes._residence import lump_sum_in_months

WAGE_ASSESSMENTS = ("application", "mandatory", "none")
_RATE_UNIT = 10000  # rate as whole ten-thousandths of a percent, as in `tax_at_special_rate`


def _employed(c: Calc, tid: str) -> bool:
    return bool(c.assessment.sources_of(tid, "employment"))


def _check_wages(c: Calc, tid: str) -> None:
    """§ 50 Abs. 2: wages are settled by the wage tax unless an assessment is mandatory or applied for."""
    key = f"tp.{tid}.limited_wage_assessment"
    choice = c.text(key)
    if choice not in WAGE_ASSESSMENTS:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    if choice == "none":
        raise c.unsupported(
            "limited_wages_final",
            "The wage tax settles the wages (§ 50 Abs. 2 Satz 1 EStG): they are not part of the assessment",
            key,
        )
    if choice == "mandatory":
        return
    home = f"tp.{tid}.residence_state"
    at_home = c.flag(f"tp.{tid}.residence_eu_eea") or listed_state(c, c.text(home), home) == "schweiz"
    if not (c.flag(f"tp.{tid}.eu_eea_national") and at_home):
        raise c.unsupported(
            "limited_wages_no_choice",
            "An application for assessment needs a citizen of the EU, the EEA or Switzerland who lives there "
            "(§ 50 Abs. 2 Satz 7 and 8 EStG)",
            key,
        )


def check_limited_liability(c: Calc) -> None:
    """Cases of limited liability that are asked for and refused."""
    ids = c.assessment.taxpayer_ids()
    tid = ids[0]
    if len(ids) > 1 or c.assessment.filing != "single":
        raise c.unsupported(
            "limited_joint",
            "Spouses choose their assessment only if both are liable without limits (§ 26 Abs. 1)",
            f"tp.{tid}.limited_liability",
        )
    if c.flag(f"tp.{tid}.treaty_limited_income"):
        raise c.unsupported(
            "treaty_limited_income",
            "German income that the treaty lets Germany tax only at a limited rate is not supported",
            f"tp.{tid}.treaty_limited_income",
        )
    if c.flag(f"tp.{tid}.limited_extended"):
        raise c.unsupported(
            "limited_extended",
            "Extended limited tax liability after a move to a low-tax area (§ 2 AStG)",
            f"tp.{tid}.limited_extended",
        )
    if c.amount(f"tp.{tid}.abroad_tax_withheld", ZERO) + c.get("mobility_premium") != ZERO:
        raise c.unsupported(
            "limited_withheld",
            "Tax withheld under § 50a EStG settles that income (§ 50 Abs. 2 Satz 1), and the mobility "
            "premium of § 101 is computed only for unlimited liability",
            f"tp.{tid}.limited_liability",
        )
    if _employed(c, tid):
        _check_wages(c, tid)
    withheld = c.amount(f"tp.{tid}.capital_tax_withheld", ZERO)
    withheld = withheld + c.amount(f"tp.{tid}.capital_tariff_tax_withheld", ZERO)
    if withheld + c.get("capital_flat_tax") + c.get("capital_tariff_income", tid) != ZERO:
        raise c.unsupported(
            "limited_capital",
            "Capital income with limited liability is settled by the withholding tax (§ 50 Abs. 2 Satz 1 "
            "EStG); an assessment of it is not supported",
            f"tp.{tid}.limited_liability",
        )


def employee_expenses(c: Calc) -> tuple[Euro, Euro]:
    """Provisions and lump sum of § 10c that § 50 Abs. 1 Satz 5 leaves to an employee, else 0."""
    tid = c.assessment.taxpayer_ids()[0]
    if not _employed(c, tid):
        return ZERO, ZERO
    provisions = c.get("pension_provisions") + max(ZERO, c.get("basic_health_provisions", tid))
    lump_sum = c.param_amount("special-expenses.special_expenses_lump_sum")
    return provisions, lump_sum_in_months(c, tid, lump_sum)


@node("limited_special_expenses", citation="§ 50 Abs. 1 Satz 4 bis 6 EStG")
def limited_special_expenses(c: Calc) -> Euro:
    """What an employee may deduct: pension, basic health and care insurance and the lump sum of § 10c (by
    months with wages), together at most the income from the job. 0 without a job."""
    tid = c.assessment.taxpayer_ids()[0]
    if not _employed(c, tid):
        return ZERO
    provisions, lump_sum = employee_expenses(c)
    claim = provisions + (lump_sum if _always_deductible(c) < lump_sum else ZERO)
    return min(claim, max(ZERO, c.get("employment_income", tid)))


def _always_deductible(c: Calc) -> Euro:
    """§ 10b and § 10 Abs. 1a Nr. 2 are not excluded by § 50 Abs. 1 Satz 4."""
    return (
        c.get("donations_deduction")
        + c.get("foundation_donations_deduction")
        + c.get("transfer_support_deduction")
    )


def limited_special_expenses_total(c: Calc) -> Euro:
    """All special expenses with limited liability."""
    return c.get("limited_special_expenses") + _always_deductible(c)


@node("limited_basic_allowance", citation="§ 50 Abs. 1 Satz 2 EStG")
def limited_basic_allowance(c: Calc) -> Euro:
    """Amount added to the taxable income so that the basic allowance is lost.

    For wages the allowance stays: it is added only as far as it exceeds the income from the job minus the
    deductions of Satz 5.
    """
    tid = c.assessment.taxpayer_ids()[0]
    allowance = Euro(c.tariff.einkommensteuer.zonen[0].bis)
    if not _employed(c, tid):
        return allowance
    kept = c.get("employment_income", tid) - c.get("limited_special_expenses")
    return max(ZERO, allowance - max(ZERO, kept))


def limited_special_rate(
    c: Calc, taxable: Euro, addition: Euro, progression: Euro, tariff_of_whole: Euro
) -> Euro:
    """§ 50 Abs. 1 Satz 3: the rate found for the raised income applies to the taxable income itself."""
    whole = Euro.gerundet((taxable + addition + progression).betrag, ab_euro("§ 32a Abs. 1 Satz 1 EStG"))
    if whole <= ZERO:
        return ZERO
    rate = tariff_of_whole.betrag * 100 * _RATE_UNIT // whole.betrag
    return fraction_of(
        taxable, rate, 100 * _RATE_UNIT, ab_euro("§ 32a Abs. 1 Satz 6 EStG (tax cut to full euros)")
    )
