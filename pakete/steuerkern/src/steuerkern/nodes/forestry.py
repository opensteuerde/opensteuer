"""Income from extraordinary wood use (§ 34b EStG, § 68 EStDV, EStR R 34b.1 to 34b.7).

The income of all wood use of a financial year is split by volume. Extraordinary use up to the yield rate
(Nutzungssatz) is taxed at half, use above it at a quarter of the average rate. See
docs/engine/e3l-agriculture.md.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_euro, geteilt_durch
from steuerkern.nodes._common import ZERO, fraction_of
from steuerkern.nodes.agriculture import KIND, ROUNDING, average_rate, financial_years, flat_wood_income
from steuerkern.nodes.progression import tax_at_special_rate

FULL_EURO = ab_euro("§ 32a Abs. 1 Satz 1 und 6 EStG")


def _volume(c: Calc, key: str) -> Decimal:
    value = c.number(key)
    if value < 0:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return value


def _yield(c: Calc, sid: str) -> Decimal | None:
    """Yield in cubic metres a year: the fixed rate, 5 per hectare up to 50 hectares (R 34b.6 Abs. 3), or None
    for a larger forest without a fixed rate, where all extraordinary use gets half the rate (R 34b.4 Abs.
    2)."""
    key = f"src.{sid}.wood_yield_rate"
    if c.has_fact(key):
        return _volume(c, key)
    area = _volume(c, f"src.{sid}.wood_forest_area")
    if area > c.param_number("agriculture.wood_simplified_area_limit"):
        return None
    return area * c.param_number("agriculture.wood_simplified_yield_per_hectare")


def _farm(c: Calc, sid: str) -> tuple[Euro, Euro]:
    """(income within, income above the yield rate) of one farm that falls on the calendar year."""
    if not c.flag(f"src.{sid}.wood_reduced_rate", False):
        return ZERO, ZERO
    if c.flag(f"src.{sid}.wood_special_order"):
        raise c.unsupported(
            "wood_special_order",
            f"Source {sid}: special rates by order or with a felling limit (§ 34b Abs. 5 EStG, Forstschaeden-"
            "Ausgleichsgesetz) depend on the single order and are not supported",
            f"src.{sid}.wood_special_order",
        )
    if not c.flag(f"src.{sid}.wood_conditions_met"):
        return ZERO, ZERO
    within = c.amount(f"src.{sid}.wood_notice_within", ZERO)
    above = c.amount(f"src.{sid}.wood_notice_above", ZERO)
    if c.flag(f"src.{sid}.wood_from_notice", False):
        return within, above
    if within != ZERO or above != ZERO:
        raise c.unsupported(
            "wood_notice_contradicts",
            f"Source {sid}: amounts of a finding without the answer that there is one",
            f"src.{sid}.wood_from_notice",
        )
    limit = _yield(c, sid)
    average = average_rate(c, sid)
    for n, months, inside in financial_years(c, sid):
        volume = _volume(c, f"src.{sid}.farm_year_{n}_wood_volume")
        damage = _volume(c, f"src.{sid}.farm_year_{n}_wood_volume_damage")
        if damage > volume:
            raise c.unsupported(
                "wood_damage_too_high",
                f"Source {sid}: more damaged wood than wood used in financial year {n}",
                f"src.{sid}.farm_year_{n}_wood_volume_damage",
            )
        if damage == 0:
            continue
        key = f"src.{sid}.farm_year_{n}_wood_income"
        if average:
            if c.has_fact(key):
                raise c.unsupported(
                    "wood_income_with_average_rate",
                    f"{key}: with average rates the wood income follows from the receipts",
                    key,
                )
            income = flat_wood_income(c, sid, n)
        else:
            income = c.amount(key)
        low = damage if limit is None else min(damage, limit)
        within = within + fraction_of(income, low * inside, volume * months, ROUNDING)
        above = above + fraction_of(income, (damage - low) * inside, volume * months, ROUNDING)
    return within, above


def _all(c: Calc) -> tuple[Euro, Euro]:
    within = above = ZERO
    for source in c.assessment.sources:
        if source.kind == KIND:
            low, high = _farm(c, source.id)
            within, above = within + low, above + high
    if within + above <= ZERO:  # R 34b.5 Abs. 1 Satz 4
        return ZERO, ZERO
    if within < ZERO or above < ZERO:
        raise c.unsupported(
            "wood_rates_combined",
            "Damaged wood with a loss at one of the two reduced rates and a gain at the other: how they "
            "are set off is not published",
        )
    return within, above


@node("wood_income_within_yield", citation="§ 34b Abs. 2 und 3 Nr. 1 EStG")
def wood_income_within_yield(c: Calc) -> Euro:
    """Income from extraordinary wood use up to the yield rate (half of the average tax rate)."""
    return _all(c)[0]


@node("wood_income_above_yield", citation="§ 34b Abs. 2 und 3 Nr. 2 EStG")
def wood_income_above_yield(c: Calc) -> Euro:
    """Income from extraordinary wood use above the yield rate (a quarter of the average tax rate)."""
    return _all(c)[1]


def tax_with_wood_income(
    c: Calc, taxable: Euro, within: Euro, above: Euro, tariff: Callable[[Euro], Euro]
) -> Euro:
    """§ 34b Abs. 3: the wood income at half and a quarter of the average rate, the rest at the tariff.

    Average rate = tariff tax on the taxable income plus the progression income / that base, in percent cut to
    four decimals (R 34b.4 Abs. 1). The wood income counts at most up to the taxable income (R 34b.5 Abs. 1
    Satz 5).
    """
    if within + above > taxable:
        if within != ZERO and above != ZERO:
            raise c.unsupported(
                "wood_rates_combined",
                "Damaged wood at both reduced rates above the taxable income: which of the two parts the "
                "deductions lower is not published",
            )
        within, above = min(within, taxable), min(above, taxable)
    base = Euro.gerundet((taxable + c.get("progression_amount")).betrag, FULL_EURO)
    unit = Decimal(10000)  # the average rate as whole ten-thousandths of a percent
    average = tariff(base).betrag * 100 * unit // base.betrag if base > ZERO else Decimal(0)
    weighted = within.betrag * c.param_number(
        "agriculture.wood_rate_within_yield_percent"
    ) + above.betrag * c.param_number("agriculture.wood_rate_above_yield_percent")
    reduced = Euro.gerundet(geteilt_durch(weighted * average, 100 * 100 * unit), FULL_EURO)
    rest = Euro.gerundet((taxable - within - above).betrag, FULL_EURO)
    return tax_at_special_rate(c, rest, tariff) + reduced
