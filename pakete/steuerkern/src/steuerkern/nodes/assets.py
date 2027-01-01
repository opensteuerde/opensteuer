"""Fixed assets of a business with cash accounting (§ 4 Abs. 3 Satz 3 to 5 EStG): purchase, depreciation,
special depreciation (§ 7g Abs. 5), investment addition and reduction (§ 7g Abs. 2) and disposal.

One register per source: `src.<id>.eur_assets` items with the keys `src.<id>.eur_asset_<n>_*`.
See docs/engine/e3g-business.md.
"""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, kaufmaennisch_cent
from steuerkern.nodes._business_cars import private_use_blocks_7g
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, fraction_of, series, table, total, whole_number

MAX_ASSETS = 100
MAX_LIFE_YEARS = 50
MAX_AGE_YEARS = 50

KINDS = ("movable", "vehicle", "intangible", "non_depreciable", "building")
LINEAR_METHODS = ("straight", "declining", "switched")
METHODS = ("immediate", "digital", "pool", "straight", "declining", "switched", "electric")
CONTRIBUTED_METHODS = ("immediate", "digital", "pool", "straight")
ROUNDING = kaufmaennisch_cent("§ 7 EStG: no rounding prescribed, commercial rounding to the cent")


@dataclass(frozen=True, slots=True)
class AssetYear:
    """What one asset adds to the profit of the year."""

    depreciation: Euro = ZERO  # depreciation, special depreciation and remaining value at disposal
    input_vat: Euro = ZERO  # deductible VAT paid on the purchase (regular VAT only)
    receipts: Euro = ZERO  # sale price and VAT on it
    addition: Euro = ZERO  # § 7g Abs. 2 Satz 1
    reduction: Euro = ZERO  # § 7g Abs. 2 Satz 3
    # Depreciation without special depreciation and remaining value (cost of a car, BMF 18.11.2009, Rn. 32);
    # None if the statute does not say how much falls on the year.
    regular: Euro | None = ZERO


def money(c: Calc, key: str, default: Euro | None = ZERO) -> Euro:
    """An amount that must not be negative; `default=None` makes the fact required."""
    value = c.amount(key) if default is None else c.amount(key, default)
    if value < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return value


def costs_and_union_fees(c: Calc, costs_key: str, fees_key: str) -> tuple[Euro, Euro]:
    """Costs of a pension that compete with its lump sum, and the union fees deducted beside it.

    § 9a Satz 3 EStG (from 2026) puts the union fees beside every lump sum of Satz 1; before, they are costs
    like all others.
    """
    costs, fees = money(c, costs_key), money(c, fees_key)
    if c.param_number("employment.union_fees_beside_lump_sum") == 1:
        return costs, fees
    return costs + fees, ZERO


def percent_of(amount: Euro, percent: Decimal | int) -> Euro:
    return fraction_of(amount, percent, 100, ROUNDING)


def _window(c: Calc, key: str, month: int) -> dict[str, Decimal] | None:
    for first, row in table(c, key).items():
        if int(first) <= month <= int(row["last"]):
            return row
    return None


def _special_percent(c: Calc, month: int) -> Decimal:
    rows = table(c, "business.special_depreciation_percent")
    return Decimal(rows[max((first for first in rows if int(first) <= month), key=int)])


def _closing_month(c: Calc, sid: str) -> int | None:
    """Month in which the whole business was sold or closed; None if it continues."""
    return c.day(f"src.{sid}.disposal_date").month if c.flag(f"src.{sid}.disposal", False) else None


def _last_month(c: Calc, sid: str, disposal: int) -> int:
    """Last month with depreciation (R 7.4 Abs. 8 EStR: only the time before the disposal): the last full
    month before an asset or the whole business was sold, else December."""
    last = disposal - 1 if disposal else MONTHS_PER_YEAR
    if _closing_month(c, sid) is None:
        return last
    day = c.day(f"src.{sid}.disposal_date")
    full = day.month if day.day == monthrange(day.year, day.month)[1] else day.month - 1
    return min(last, full)


def _contribution(c: Calc, sid: str, n: int, value: Euro) -> tuple[Euro, Euro]:
    """Value and depreciation base of an asset moved from private property (§ 6 Abs. 1 Nr. 5 Satz 1 and 2,
    § 7 Abs. 1 Satz 5 EStG; BMF 27.10.2010). `value` is the going value on the day of the contribution."""
    original = money(c, f"src.{sid}.eur_asset_{n}_original_cost", None)
    prior = money(c, f"src.{sid}.eur_asset_{n}_prior_depreciation", None)
    if prior > original:
        raise c.unsupported(
            "asset_prior_depreciation_too_high",
            f"Source {sid}, asset {n}: the earlier depreciation exceeds the original cost",
            f"src.{sid}.eur_asset_{n}_prior_depreciation",
        )
    continued = original - prior
    if c.flag(f"src.{sid}.eur_asset_{n}_within_three_years"):
        return min(value, continued), min(value, continued)
    if not c.flag(f"src.{sid}.eur_asset_{n}_used_for_income") or value < continued:
        return value, value
    return value, value - prior if value >= original else continued


def _building_percent(c: Calc, sid: str, n: int) -> Decimal:
    """§ 7 Abs. 4 Satz 1: yearly percentage by kind and age of the building."""
    choice = c.text(f"src.{sid}.eur_asset_{n}_building_class")
    if choice == "business_old":
        raise c.unsupported(
            "asset_old_building",
            f"Source {sid}, asset {n}: for business buildings begun or bought by contract before 2001 the "
            "percentage of the version of § 7 Abs. 4 EStG of 31.12.2000 applies (§ 52 Abs. 15 Satz 2); that "
            "version was not read, so it is not supported",
            f"src.{sid}.eur_asset_{n}_building_class",
        )
    rates = table(c, "business.building_percent")
    if choice not in rates:
        raise c.unsupported(
            "asset_building_other_depreciation",
            f"Source {sid}, asset {n}: a shorter useful life of a building (§ 7 Abs. 4 Satz 2 EStG) or "
            "declining depreciation (§ 7 Abs. 5a) is not supported",
            f"src.{sid}.eur_asset_{n}_building_class",
        )
    return Decimal(rates[choice])


def _limit_prices(c: Calc, sid: str, n: int, small_business: bool) -> tuple[Euro, Euro]:
    """Lowest and highest reading of the price without VAT after the reduction of § 7g Abs. 2 Satz 3.

    § 6 Abs. 2 and 2a compare the reduced cost "minus the input VAT contained in it". For a small business
    the reduction is taken from the gross cost; whether the contained VAT shrinks with it is not stated, so
    an asset has to keep to the limits in both readings. With regular VAT both are the same."""
    net = money(c, f"src.{sid}.eur_asset_{n}_net_price", None)
    if c.flag(f"src.{sid}.eur_asset_{n}_from_private", False):
        value, _ = _contribution(c, sid, n, net)  # § 6 Abs. 2 Satz 1: the value of Abs. 1 Nr. 5 counts
        return value, value
    vat = money(c, f"src.{sid}.eur_asset_{n}_vat")
    reduction = money(c, f"src.{sid}.eur_asset_{n}_iab_reduction")
    if not small_business or net == ZERO:
        return net - reduction, net - reduction
    return net - reduction, net - fraction_of(reduction, net.betrag, (net + vat).betrag, ROUNDING)


def _asset(c: Calc, sid: str, n: int, small_business: bool) -> AssetYear:
    where = f"Source {sid}, asset {n}"
    kind = c.text(f"src.{sid}.eur_asset_{n}_kind")
    if kind not in KINDS:
        raise c.unsupported("unknown_choice", f"{where}: unknown kind", f"src.{sid}.eur_asset_{n}_kind")
    year = whole_number(c, f"src.{sid}.eur_asset_{n}_year", c.year, required=True)
    month = whole_number(c, f"src.{sid}.eur_asset_{n}_month", MONTHS_PER_YEAR, required=True)
    if month < 1 or year < c.year - MAX_AGE_YEARS:
        raise c.unsupported(
            "asset_dates_contradict",
            f"{where}: invalid purchase month or year",
            f"src.{sid}.eur_asset_{n}_year",
        )
    bought = year * 100 + month
    age = c.year - year
    disposal = whole_number(c, f"src.{sid}.eur_asset_{n}_disposal_month", MONTHS_PER_YEAR)
    if disposal and age == 0 and disposal < month:
        raise c.unsupported(
            "asset_dates_contradict",
            f"{where}: the disposal month lies before the purchase",
            f"src.{sid}.eur_asset_{n}_disposal_month",
        )
    closing = _closing_month(c, sid)
    if closing and (disposal > closing or (age == 0 and month > closing)):
        raise c.unsupported(
            "asset_dates_contradict",
            f"{where}: bought or sold after the business was sold or closed",
            f"src.{sid}.eur_asset_{n}_disposal_month",
        )
    if not disposal and c.amount(f"src.{sid}.eur_asset_{n}_sale_price", ZERO) != ZERO:
        raise c.unsupported(
            "asset_sale_without_month",
            f"{where}: a sale price needs the month of the sale",
            f"src.{sid}.eur_asset_{n}_disposal_month",
        )
    if kind == "vehicle":
        c.flag(f"src.{sid}.eur_vehicle_private_use")  # has to be answered, see `business_cars`
    private = whole_number(c, f"src.{sid}.eur_asset_{n}_private_share", 100)
    if private > c.param_number("business.asset_max_private_percent"):
        raise c.unsupported(
            "asset_mostly_private",
            f"{where}: below 10 percent business use it is no business asset",
            f"src.{sid}.eur_asset_{n}_private_share",
        )
    if private and kind == "vehicle":
        raise c.unsupported(
            "asset_vehicle_private_share",
            f"{where}: enter the private use of a vehicle with the car, not as a share",
            f"src.{sid}.eur_asset_{n}_private_share",
        )
    if private and kind == "building":
        raise c.unsupported(
            "asset_building_private_share",
            f"{where}: enter only the business part of a building, without a private share",
            f"src.{sid}.eur_asset_{n}_private_share",
        )
    # Use until the end of the year after the purchase. A closure in that following year is harmless
    # (BMF 15.06.2022 on § 7g; BFH 28.07.2021), a sale of the asset or a closure in the purchase year is not.
    too_private = age <= 1 and (
        private > c.param_number("business.investment_max_private_percent")
        or (kind == "vehicle" and private_use_blocks_7g(c, sid, n))
    )
    kept = not too_private and not (disposal and age <= 1) and not (closing and age == 0)

    net = money(c, f"src.{sid}.eur_asset_{n}_net_price", None)
    vat = money(c, f"src.{sid}.eur_asset_{n}_vat")
    basis = net + vat if small_business else net  # § 9b Abs. 1: VAT that cannot be deducted is cost
    rest = ZERO  # part of a contributed asset that counts only when it leaves the business
    contributed = c.flag(f"src.{sid}.eur_asset_{n}_from_private", False)
    if contributed:
        if vat > ZERO:
            raise c.unsupported(
                "asset_vat_after_private_use",
                f"{where}: no VAT on an asset moved from private property",
                f"src.{sid}.eur_asset_{n}_vat",
            )
        value, basis = _contribution(c, sid, n, net)
        rest = value - basis
    half = percent_of(basis, c.param_number("business.investment_deduction_percent"))
    reduction = money(c, f"src.{sid}.eur_asset_{n}_iab_reduction")
    addition = money(c, f"src.{sid}.eur_asset_{n}_iab_addition") if age == 0 else ZERO
    if addition > half or reduction > half or (age == 0 and reduction > addition):
        raise c.unsupported(
            "investment_deduction_amounts",
            f"{where}: the addition is at most 50 percent of the cost, the reduction at most the addition",
            f"src.{sid}.eur_asset_{n}_iab_reduction",
        )
    if (addition > ZERO or reduction > ZERO) and (kind not in ("movable", "vehicle") or not kept):
        raise c.unsupported(
            "investment_deduction_reversed",
            f"{where}: § 7g needs a movable asset used at least 90 percent for the business until the end "
            "of the year after the purchase; reversing it is not computed (§ 7g Abs. 4 EStG)",
            f"src.{sid}.eur_asset_{n}_iab_reduction",
        )
    cost = basis - reduction
    fixed = {"non_depreciable": "none", "building": "building"}
    method = fixed[kind] if kind in fixed else c.text(f"src.{sid}.eur_asset_{n}_method")
    if kind not in fixed and method not in METHODS:
        raise c.unsupported(
            "unknown_choice", f"{where}: unknown depreciation method", f"src.{sid}.eur_asset_{n}_method"
        )

    if method == "none":
        cost, rest = cost + rest, ZERO
    if contributed and (
        addition > ZERO
        or reduction > ZERO
        or (kind not in fixed and method not in CONTRIBUTED_METHODS)
        or (rest > ZERO and method not in ("straight", "building"))
    ):
        raise c.unsupported(
            "asset_from_private_method",
            f"{where}: moved from private property, so not bought or made by the business: only "
            "straight-line depreciation, or the low value rules without earlier use for income",
            f"src.{sid}.eur_asset_{n}_from_private",
        )

    special = money(c, f"src.{sid}.eur_asset_{n}_special")
    special_prior = money(c, f"src.{sid}.eur_asset_{n}_special_prior") if age else ZERO
    if (special > ZERO or special_prior > ZERO) and method not in LINEAR_METHODS:
        raise c.unsupported(
            "special_depreciation_not_allowed",
            f"{where}: no special depreciation with this method (§ 7g Abs. 5 EStG)",
            f"src.{sid}.eur_asset_{n}_special",
        )
    if special > ZERO and contributed:
        raise c.unsupported(
            "special_depreciation_not_allowed",
            f"{where}: special depreciation needs a purchase (§ 7g Abs. 5 EStG)",
            f"src.{sid}.eur_asset_{n}_special",
        )
    if special_prior > ZERO and not kept:
        raise c.unsupported(
            "special_depreciation_reversed",
            f"{where}: sold or used privately before the end of the year after the purchase, the earlier "
            "special depreciation has to be reversed (§ 7g Abs. 6 Nr. 2, Abs. 4 EStG), which is not computed",
            f"src.{sid}.eur_asset_{n}_special_prior",
        )
    lowest, highest = _limit_prices(c, sid, n, small_business)

    depreciation = ZERO
    regular: Euro | None = None
    opening = ZERO  # book value before the depreciation of this year
    if method in ("immediate", "digital"):
        limit = c.param_amount("employment.low_value_asset_limit_net")
        if method == "immediate" and (kind not in ("movable", "vehicle") or highest > limit):
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: only movable assets up to 800 EUR net are low value assets",
                f"src.{sid}.eur_asset_{n}_method",
            )
        if method == "digital" and kind not in ("movable", "intangible"):
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: one year of useful life only applies to computers and software",
                f"src.{sid}.eur_asset_{n}_method",
            )
        depreciation = percent_of(cost, 100 - private) if age == 0 else ZERO
    elif method == "pool":
        lower = c.param_amount("business.pool_lower_limit_net")
        upper = c.param_amount("business.pool_upper_limit_net")
        if kind not in ("movable", "vehicle") or not (lower < lowest and highest <= upper):
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: the collective item takes movable assets over 250 to 1,000 EUR net",
                f"src.{sid}.eur_asset_{n}_method",
            )
        if disposal and age == 0:
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: an asset that left in the year of purchase is not part of the collective item",
                f"src.{sid}.eur_asset_{n}_method",
            )
        years = int(c.param_number("business.pool_years"))
        if age < years:  # § 6 Abs. 2a Satz 2, 3: one fifth a year, also after the asset has left
            depreciation = fraction_of(cost, 100 - private, years * 100, ROUNDING)
    elif method == "electric":
        window = table(c, "business.electric_window")
        if kind != "vehicle" or not int(window["first"]) <= bought <= int(window["last"]):
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: § 7 Abs. 2a EStG needs an electric vehicle bought 07/2025 to 12/2027",
                f"src.{sid}.eur_asset_{n}_method",
            )
        if closing:
            raise c.unsupported(
                "electric_vehicle_business_closed",
                f"{where}: the business was sold or closed; how much of the depreciation under § 7 Abs. "
                "2a EStG falls on the time before is not stated",
                f"src.{sid}.eur_asset_{n}_method",
            )
        percentages = series(c, "business.electric_percentages")
        if disposal:
            # The depreciation of the year and the remaining value together are the book value of 1 January,
            # however they are split; so only their sum is known.
            depreciation = cost - total(percent_of(cost, percent) for percent in percentages[:age])
        else:
            depreciation = percent_of(cost, percentages[age]) if age < len(percentages) else ZERO
            regular = depreciation
    elif method == "none":
        opening = money(c, f"src.{sid}.eur_asset_{n}_book_value", None) if age else cost
    elif method == "building":
        opening = money(c, f"src.{sid}.eur_asset_{n}_book_value", None) - rest if age else cost
        if opening > cost or opening < ZERO:
            raise c.unsupported(
                "asset_book_value_wrong",
                f"{where}: the book value does not fit the cost",
                f"src.{sid}.eur_asset_{n}_book_value",
            )
        months = max(0, _last_month(c, sid, disposal) - (month if age == 0 else 1) + 1)
        share = _building_percent(c, sid, n) * months
        depreciation = min(opening, fraction_of(cost, share, 100 * MONTHS_PER_YEAR, ROUNDING))
        if disposal:
            depreciation = opening + rest
    else:
        opening = money(c, f"src.{sid}.eur_asset_{n}_book_value", None) - rest if age else cost
        life = whole_number(c, f"src.{sid}.eur_asset_{n}_life_years", MAX_LIFE_YEARS, required=True)
        if life < 1:
            raise c.unsupported(
                "useful_life_invalid",
                f"{where}: the useful life must be 1 to 50 whole years",
                f"src.{sid}.eur_asset_{n}_life_years",
            )
        if opening > cost or opening < ZERO:
            raise c.unsupported(
                "asset_book_value_wrong",
                f"{where}: the book value is higher than the cost or below the fixed rest",
                f"src.{sid}.eur_asset_{n}_book_value",
            )
        # § 7 Abs. 1 Satz 4: the purchase month counts in full.
        first = month if age == 0 else 1
        last = _last_month(c, sid, disposal)
        months = max(0, last - first + 1)
        elapsed = max(0, age * MONTHS_PER_YEAR - (month - 1))  # months of use before this year
        remaining = life * MONTHS_PER_YEAR - elapsed
        years_7g = int(c.param_number("business.special_depreciation_years"))
        # § 7a Abs. 9: after the period of § 7g Abs. 5 the remaining value over the remaining life.
        over_remaining = method == "switched" or (special_prior > ZERO and age >= years_7g)
        if method == "switched" and (age == 0 or kind not in ("movable", "vehicle")):
            raise c.unsupported(
                "asset_method_not_allowed",
                f"{where}: the change to straight-line needs a movable asset with an earlier declining year",
                f"src.{sid}.eur_asset_{n}_method",
            )
        if over_remaining:
            depreciation = (
                opening if remaining <= months else fraction_of(opening, months, remaining, ROUNDING)
            )
        elif method == "straight":
            depreciation = fraction_of(cost, months, life * MONTHS_PER_YEAR, ROUNDING)
        else:
            row = _window(c, "business.declining_windows", bought)
            if row is None or kind not in ("movable", "vehicle"):
                raise c.unsupported(
                    "asset_method_not_allowed",
                    f"{where}: declining depreciation needs a movable asset bought 2020 to 2022, "
                    "04/2024 to 12/2024 or 07/2025 to 12/2027 (§ 7 Abs. 2 EStG)",
                    f"src.{sid}.eur_asset_{n}_method",
                )
            factor, cap = Decimal(row["factor"]), Decimal(row["max_percent"])
            percent, per = (factor * 100, life) if factor * 100 <= cap * life else (cap, 1)
            depreciation = fraction_of(opening, percent * months, per * 100 * MONTHS_PER_YEAR, ROUNDING)
        depreciation = min(depreciation, opening)
        regular = depreciation

        if special > ZERO:
            prior_profit = c.amount(f"src.{sid}.eur_asset_{n}_prior_profit")
            allowed = percent_of(cost, _special_percent(c, bought))
            if kind not in ("movable", "vehicle"):
                raise c.unsupported(
                    "special_depreciation_not_allowed",
                    f"{where}: special depreciation needs a movable asset",
                    f"src.{sid}.eur_asset_{n}_special",
                )
            if age >= years_7g or not kept:
                raise c.unsupported(
                    "special_depreciation_not_allowed",
                    f"{where}: outside the period or the use condition of § 7g Abs. 5, 6 EStG",
                    f"src.{sid}.eur_asset_{n}_special",
                )
            if prior_profit > c.param_amount("business.investment_deduction_profit_limit"):
                raise c.unsupported(
                    "special_depreciation_not_allowed",
                    f"{where}: the profit before the purchase exceeds the limit of § 7g Abs. 6",
                    f"src.{sid}.eur_asset_{n}_prior_profit",
                )
            if special + special_prior > allowed or special > opening - depreciation:
                raise c.unsupported(
                    "special_depreciation_not_allowed",
                    f"{where}: special depreciation exceeds the limit of § 7g Abs. 5 EStG",
                    f"src.{sid}.eur_asset_{n}_special",
                )
        book = opening - depreciation - special
        depreciation = percent_of(depreciation + special, 100 - private)
        if disposal:
            depreciation = depreciation + book + rest

    if regular is None and method in ("immediate", "digital", "pool"):
        regular = depreciation
    receipts = ZERO
    if disposal:
        if method == "none":
            depreciation = opening  # § 4 Abs. 3 Satz 4: the cost counts only when the proceeds flow in
        sale_vat = money(c, f"src.{sid}.eur_asset_{n}_sale_vat")
        if small_business and sale_vat > ZERO:
            raise c.unsupported(
                "small_business_with_vat",
                f"{where}: a small business charges no VAT on the sale",
                f"src.{sid}.eur_asset_{n}_sale_vat",
            )
        receipts = money(c, f"src.{sid}.eur_asset_{n}_sale_price", None) + sale_vat

    input_vat = vat if age == 0 and not small_business else ZERO
    return AssetYear(
        depreciation, input_vat, receipts, addition, reduction if age == 0 else ZERO, regular=regular
    )


def _check_pool(c: Calc, sid: str, count: int, small_business: bool) -> None:
    """§ 6 Abs. 2a Satz 5: the collective item is chosen for all assets of a purchase year together, so no
    movable asset in its price range may be written off in another way."""
    lower = c.param_amount("business.pool_lower_limit_net")
    upper = c.param_amount("business.pool_upper_limit_net")
    methods: dict[int, set[bool]] = {}
    for n in range(1, count + 1):
        if c.text(f"src.{sid}.eur_asset_{n}_kind") not in ("movable", "vehicle"):
            continue
        year = whole_number(c, f"src.{sid}.eur_asset_{n}_year", c.year, required=True)
        lowest, highest = _limit_prices(c, sid, n, small_business)
        if highest > lower and lowest <= upper:
            pooled = c.text(f"src.{sid}.eur_asset_{n}_method") == "pool"
            methods.setdefault(year, set()).add(pooled)
    if any(len(used) > 1 for used in methods.values()):
        raise c.unsupported(
            "asset_pool_incomplete",
            f"Source {sid}: the collective item takes all assets over 250 to 1,000 EUR of a purchase year, "
            "not only some of them (§ 6 Abs. 2a Satz 5 EStG)",
            f"src.{sid}.eur_assets",
        )


def asset_years(c: Calc, sid: str, small_business: bool) -> list[AssetYear]:
    count = whole_number(c, f"src.{sid}.eur_assets", MAX_ASSETS)
    _check_pool(c, sid, count, small_business)
    return [_asset(c, sid, n, small_business) for n in range(1, count + 1)]


@node(
    "business_depreciation",
    entity="source",
    citation="§ 4 Abs. 3 Satz 3 und 4, § 6 Abs. 2 und 2a, § 7 Abs. 1, 2 und 2a, § 7g Abs. 5 EStG",
)
def business_depreciation(c: Calc) -> Euro:
    """Depreciation of all assets of the source, special depreciation and remaining values at disposal."""
    small = c.flag(f"src.{c.entity_id}.eur_small_business")
    result = ZERO
    for asset in asset_years(c, c.entity_id, small):
        result = result + asset.depreciation
    return result


@node("investment_deduction", entity="source", citation="§ 7g Abs. 1 EStG")
def investment_deduction(c: Calc) -> Euro:
    """Investment deduction claimed this year: at most 50 percent of the planned cost. The deductions of the
    three years before that are still open after the additions of this year plus the new one are at most
    200,000 EUR. The profit limit is checked in `cash_profit`."""
    sid = c.entity_id
    amount = money(c, f"src.{sid}.eur_iab_deduction")
    if amount == ZERO:
        return ZERO
    planned = money(c, f"src.{sid}.eur_iab_planned_costs", None)
    if amount > percent_of(planned, c.param_number("business.investment_deduction_percent")):
        raise c.unsupported(
            "investment_deduction_not_allowed",
            f"Source {sid}: the investment deduction exceeds 50 percent of the planned cost",
            f"src.{sid}.eur_iab_deduction",
        )
    if not c.flag(f"src.{sid}.eur_iab_conditions_met"):
        raise c.unsupported(
            "investment_deduction_not_allowed",
            f"Source {sid}: the conditions of § 7g Abs. 1 EStG are not met, no deduction",
            f"src.{sid}.eur_iab_conditions_met",
        )
    if c.flag(f"src.{sid}.disposal", False):
        raise c.unsupported(
            "investment_deduction_not_allowed",
            f"Source {sid}: no investment deduction in the year of the sale or closure",
            f"src.{sid}.eur_iab_deduction",
        )
    additions = total(a.addition for a in asset_years(c, sid, c.flag(f"src.{sid}.eur_small_business")))
    open_prior = money(c, f"src.{sid}.eur_iab_open_prior") - additions
    if open_prior + amount > c.param_amount("business.investment_deduction_total_limit"):
        raise c.unsupported(
            "investment_deduction_not_allowed",
            f"Source {sid}: investment deductions exceed 200,000 EUR (§ 7g Abs. 1 Satz 4)",
            f"src.{sid}.eur_iab_deduction",
        )
    return amount


@node("investment_deduction_reversal_hint", entity="source", citation="§ 7g Abs. 3 EStG")
def investment_deduction_reversal_hint(c: Calc) -> Euro:
    """Hint only: deductions of the third year before that are not added by the end of this year. The
    return of that earlier year has to be changed; this is not computed and does not change this year."""
    return money(c, f"src.{c.entity_id}.eur_iab_expiring")


__all__ = [
    "AssetYear",
    "asset_years",
    "business_depreciation",
    "investment_deduction",
    "money",
    "percent_of",
]
