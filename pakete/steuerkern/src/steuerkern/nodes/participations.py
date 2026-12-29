"""Income found in a separate notice: partnerships, joint practices, own businesses with a notice.

The notice of the tax office of the business (gesonderte und einheitliche Feststellung, §§ 179, 180 AO)
binds the income tax assessment (§ 182 Abs. 1 AO), so its amounts are facts. What the notice leaves to the
income tax office is computed here: the partial income method, the reliefs for the sale of a share
(`nodes/disposal.py`) and the reduction for trade tax (`nodes/business.py`).
See docs/engine/e3q-participations.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._common import ZERO, fraction_of, ticked, total, whole_number
from steuerkern.nodes.assets import money

MAX_PARTICIPATIONS = 30
TYPES = ("partnership", "own_business", "minor", "carried_interest")
INCOME_KINDS = ("business", "self_employed", "agriculture")
# §§ 15b, 15 Abs. 4, 3a, 34a, 5a EStG, § 2 Abs. 4 UmwStG, § 14 KStG, § 50d Abs. 10 EStG.
RARE_CASES = (
    "tax_deferral",
    "animal_breeding",
    "futures",
    "silent_losses",
    "restructuring",
    "retained_profit",
    "tonnage",
    "conversion",
    "group",
    "foreign_pay",
)
ROUNDING = kaufmaennisch_cent("§ 3 Nr. 40 EStG (no rounding stated)")


@dataclass(frozen=True, slots=True)
class Participation:
    """One entry; `prefix` starts its fact keys. All amounts belong to the taxpayer alone."""

    prefix: str
    type: str
    kind: str
    current: Euro  # taxable current income after § 3 Nr. 40 and § 15a, without the sale of the share
    exempt: Euro  # tax free part of partial income (negative for a loss)
    extraordinary: Euro
    disposal: Euro | None  # result of the sale of the share before the allowance
    trade_tax_base: Euro = ZERO
    trade_tax_payable: Euro = ZERO
    trade_tax_indirect: Euro = ZERO  # maximum already capped at the lower partnerships


def _choice(c: Calc, key: str, options: tuple[str, ...]) -> str:
    value = c.text(key)
    if value not in options:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    return value


def _loss_limit(c: Calc, prefix: str, share: Euro) -> Euro:
    """§ 15a EStG: loss of this year that must not be deducted minus losses of earlier years used now."""
    blocked = money(c, f"{prefix}_loss_not_deductible")
    used = money(c, f"{prefix}_loss_offset")
    if blocked > max(ZERO, -share) or used > max(ZERO, share):
        raise c.unsupported(
            "participation_loss_contradicts",
            f"{prefix}: the loss that is not deductible must not exceed the loss share, the losses "
            "of earlier years not the profit share (§ 15a Abs. 1 and 2 EStG)",
            f"{prefix}_loss_not_deductible" if blocked > max(ZERO, -share) else f"{prefix}_loss_offset",
        )
    return blocked - used


def _exempt(c: Calc, prefix: str) -> tuple[Euro, bool]:
    """Tax free part of the partial income, and whether the profit share still contains it."""
    whole = c.amount(f"{prefix}_partial_income", ZERO)
    if whole == ZERO:
        return ZERO, False
    exempt = fraction_of(whole, c.param_number("capital.partial_income_exempt_share"), 100, ROUNDING)
    return exempt, c.flag(f"{prefix}_partial_income_included")


def _disposal(c: Calc, prefix: str) -> Euro | None:
    if not c.flag(f"{prefix}_disposal", False):
        return None
    if c.day(f"{prefix}_disposal_date").year != c.year:
        raise c.unsupported(
            "disposal_outside_year",
            f"{prefix}: the sale must lie in the assessment year",
            f"{prefix}_disposal_date",
        )
    if c.flag(f"{prefix}_disposal_partial_income"):
        raise c.unsupported(
            "participation_disposal_shares",
            f"{prefix}: the gain contains shares in companies (§ 3 Nr. 40 Satz 1 Buchst. b EStG); the "
            "allowance and the reduced rate then have to be split between both parts of the gain, whose "
            "amounts and costs are not part of the questions",
            f"{prefix}_disposal_partial_income",
        )
    return c.amount(f"{prefix}_disposal_gain")


def _participation(c: Calc, prefix: str) -> Participation:
    entry_type = _choice(c, f"{prefix}_type", TYPES)
    if entry_type == "carried_interest":
        # § 18 Abs. 1 Nr. 4, § 3 Nr. 40a: the notice states the taxable part.
        share = c.amount(f"{prefix}_share")
        return Participation(prefix, entry_type, "self_employed", share, ZERO, ZERO, None)
    kind = _choice(c, f"{prefix}_kind", INCOME_KINDS)
    share = c.amount(f"{prefix}_share")
    current = share + c.amount(f"{prefix}_special_result", ZERO)
    exempt = extraordinary = indirect = ZERO
    disposal = None
    if c.flag(f"{prefix}_more"):
        if ticked(c, f"{prefix}_rare_cases", RARE_CASES):
            raise c.unsupported(
                "participation_special_cases",
                f"{prefix}: tax deferral schemes (§ 15b), animal breeding, forward contracts and silent "
                "partnerships (§ 15 Abs. 4), restructuring gains (§ 3a), retained profits (§ 34a), tonnage "
                "tax (§ 5a), reorganisations (§ 2 Abs. 4 UmwStG), groups of companies (§ 14 KStG) and "
                "special remuneration abroad (§ 50d Abs. 10) need findings of other years or "
                "amounts that are not asked",
                f"{prefix}_rare_cases",
            )
        exempt, included = _exempt(c, prefix)
        current = current + _loss_limit(c, prefix, share) - (exempt if included else ZERO)
        extraordinary = money(c, f"{prefix}_extraordinary")
        if extraordinary != ZERO and not c.flag(f"{prefix}_extraordinary_concentrated"):
            extraordinary = ZERO
        disposal = _disposal(c, prefix)
        if kind == "business":
            indirect = money(c, f"{prefix}_trade_tax_indirect")
    if kind != "business":
        return Participation(prefix, entry_type, kind, current, exempt, extraordinary, disposal)
    # Without a positive income § 35 EStG gives nothing, so the amounts may be missing.
    needed = None if current > ZERO else ZERO
    base = money(c, f"{prefix}_trade_tax_base", needed)
    payable = money(c, f"{prefix}_trade_tax_payable", needed)
    return Participation(
        prefix, entry_type, kind, current, exempt, extraordinary, disposal, base, payable, indirect
    )


@node(
    "participations",
    entity="taxpayer",
    citation="§ 15 Abs. 1 Satz 1 Nr. 2, § 15a, § 18 Abs. 4, § 3 Nr. 40 EStG",
)
def participations(c: Calc) -> tuple[Participation, ...]:
    """All entries of the taxpayer. Current income = profit share + special business result + loss that is
    not deductible - losses of earlier years - tax free part of partial income still contained."""
    tid = c.entity_id
    count = whole_number(c, f"tp.{tid}.participations", MAX_PARTICIPATIONS)
    return tuple(_participation(c, f"tp.{tid}.participation_{n}") for n in range(1, count + 1))


def participations_of(c: Calc, tid: str, *kinds: str) -> list[Participation]:
    return [entry for entry in c.get("participations", tid) if entry.kind in kinds]


def participation_income(c: Calc, tid: str, *kinds: str) -> Euro:
    """Current income of the entries of these kinds."""
    return total(entry.current for entry in participations_of(c, tid, *kinds))


def participation_credits(c: Calc, suffix: str) -> Euro:
    """Own share of a credit in all notices (`construction_tax`, `research_allowance`)."""
    return total(
        money(c, f"{entry.prefix}_{suffix}")
        for tid in c.assessment.taxpayer_ids()
        for entry in c.get("participations", tid)
        if entry.type != "carried_interest" and c.flag(f"{entry.prefix}_more")
    )


__all__ = ["Participation", "participation_credits", "participation_income", "participations_of"]
