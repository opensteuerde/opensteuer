"""Marital status and the tariff it leads to: spouse, widow and dissolution-year splitting (§ 26, § 32a)."""

from __future__ import annotations

from steuerkern.engine import Calc, node
from steuerkern.nodes._residence import limited_liability

_SPOUSE_FILINGS = ("joint", "separate")


def _year_of(c: Calc, key: str) -> int | None:
    """Calendar year of an optional date fact; None if the fact is not given."""
    return c.day(key).year if c.has_fact(key) else None


def marriage_ended_in_year(c: Calc, taxpayer_id: str) -> bool:
    """The marriage of the taxpayer ended in the assessment year by death or by dissolution (divorce)."""
    prefix = f"tp.{taxpayer_id}."
    return c.year in (
        _year_of(c, prefix + "spouse_death_date"),
        _year_of(c, prefix + "marriage_dissolved_date"),
    )


def _check_spouses(c: Calc) -> None:
    """Joint or separate assessment needs the conditions of § 26 Abs. 1 Satz 1 at some time in the year."""
    for tid in c.assessment.taxpayer_ids():
        prefix = f"tp.{tid}."
        if not c.flag(prefix + "marriage_conditions_in_year", True):
            raise c.unsupported(
                "joint_without_marriage",
                "Joint or separate assessment needs a marriage with both spouses fully taxable in Germany "
                "and not permanently separated at some time in the year (§ 26 Abs. 1 Satz 1 EStG); "
                f"{prefix}marriage_conditions_in_year says no, so the assessment must be filed as single",
                f"{prefix}marriage_conditions_in_year",
            )
        dissolved = _year_of(c, prefix + "marriage_dissolved_date") == c.year
        if not dissolved or c.flag(prefix + "married_again", False):
            continue
        # The dissolved marriage still gives the choice of § 26, unless a new qualifying one displaces it.
        if not c.flag(prefix + "joint_conditions_before_dissolution"):
            raise c.unsupported(
                "joint_without_marriage",
                "The dissolved marriage did not meet § 26 Abs. 1 Satz 1 EStG at any time in the year, so the "
                "assessment must be filed as single",
                f"{prefix}joint_conditions_before_dissolution",
            )
        if c.flag(prefix + "former_spouse_remarried") and c.flag(
            prefix + "former_spouse_new_marriage_qualifies"
        ):
            raise c.unsupported(
                "marriage_dissolved",
                "The former spouse married again in the year and the new marriage meets § 26 Abs. 1 Satz 1 "
                "EStG: the dissolved marriage no longer counts (Satz 2), the assessment must be filed as "
                "single",
                f"{prefix}former_spouse_remarried",
            )


def _check_single(c: Calc, prefix: str) -> None:
    """Single assessment excludes a marriage that gives the spouses the choice of § 26."""
    if c.flag(prefix + "marriage_conditions_in_year", False):
        raise c.unsupported(
            "married_filing_single",
            "Spouses who meet § 26 Abs. 1 Satz 1 EStG are assessed jointly or separately, not as single",
            f"{prefix}marriage_conditions_in_year",
        )
    if c.flag(prefix + "married_again", False):
        raise c.unsupported(
            "remarried_filing_single",
            "A new marriage without the conditions of § 26 Abs. 1 Satz 1 EStG (assessment as single) is not "
            "modelled",
            f"{prefix}married_again",
        )


@node("splitting_tariff", citation="§ 32a Abs. 5, 6 EStG, § 26 Abs. 1 EStG")
def splitting_tariff(c: Calc) -> bool:
    """Whether the splitting tariff applies.

    Joint assessment: yes (§ 32a Abs. 5). Separate assessment: no (§ 32a Abs. 6 Satz 2 excludes it).
    Single assessment (all facts are `tp.<id>.<field>`):
    - widow splitting (Abs. 6 Satz 1 Nr. 1): the spouse died in the year before the assessment year
      (`spouse_death_date`), the conditions of § 26 Abs. 1 Satz 1 held at the death
      (`joint_conditions_at_death`) and the taxpayer has not married again (`married_again`);
    - special splitting (Nr. 2): the marriage was dissolved in the assessment year
      (`marriage_dissolved_date`),
      the former spouses met § 26 Abs. 1 Satz 1 in that year (`joint_conditions_before_dissolution`), the
      former spouse married again (`former_spouse_remarried`) and that new marriage meets § 26 Abs. 1 Satz 1
      (`former_spouse_new_marriage_qualifies`).
    Joint and separate assessment need `marriage_conditions_in_year` (default yes); a single assessment
    with that fact set to yes is rejected, as is a spouse who died in the assessment year while the
    conditions held at the death (the survivor then chooses joint or separate assessment).
    """
    if limited_liability(c):
        return False  # § 50 Abs. 1 Satz 4 EStG
    filing = c.assessment.filing
    if filing in _SPOUSE_FILINGS:
        _check_spouses(c)
        return filing == "joint"
    prefix = f"tp.{c.assessment.taxpayer_ids()[0]}."
    _check_single(c, prefix)
    death_year = _year_of(c, prefix + "spouse_death_date")
    if death_year == c.year - 1:
        return c.flag(prefix + "joint_conditions_at_death")
    if death_year == c.year and c.flag(prefix + "joint_conditions_at_death"):
        raise c.unsupported(
            "spouse_died_filing_single",
            "The spouse died in the year and the conditions of § 26 Abs. 1 Satz 1 EStG held: the survivor is "
            "assessed jointly with the deceased or separately, not as single",
            f"{prefix}joint_conditions_at_death",
        )
    if _year_of(c, prefix + "marriage_dissolved_date") == c.year:
        return (
            c.flag(prefix + "joint_conditions_before_dissolution")
            and c.flag(prefix + "former_spouse_remarried")
            and c.flag(prefix + "former_spouse_new_marriage_qualifies")
        )
    return False
