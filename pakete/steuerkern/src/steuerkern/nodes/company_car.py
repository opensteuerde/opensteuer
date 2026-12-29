"""Company car of an employee: the taxed benefit is corrected in the return (docs/engine/e4e-company-car.md).

The employer taxes the way to work with 0.03 % of the list price per kilometre and month, which stands for
15 trips. In the return the employee may switch to 0.002 % per kilometre and actual trip, for the whole year
and all cars, and may take off what the contract makes them pay. Both lower the wage. No list price is asked:
the amounts of the payslip contain it, also for electric cars, so 0.002 % is the share 0.002 / 0.03 of the
monthly amount.

Facts of a source, all of them about the year:
  company_car            whether there was one
  company_car_method     what the payslip shows for the way to work: flat, days, logbook, none, unknown
  company_car_payslips   the payslips are there; without this proof nothing is corrected
  company_car_contract   the contract makes the employee pay for the car, and there are receipts
  company_car_special    cases without a rule here, see `SPECIAL`
  company_car_periods    number of periods with the same amounts, 1..N:
    company_car_<n>_from, _to      first and last month
    company_car_<n>_private        monthly amount for private trips
    company_car_<n>_commute        monthly amount for the way to work
    company_car_<n>_paid           paid by the employee, not yet taken off on the payslips
    company_car_<n>_deducted       taken off on the payslips already
  company_car_days       days with a trip to work in the car, ISO dates joined by commas, or "none"
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, auf_cent, geteilt_durch
from steuerkern.nodes._common import MONTHS_PER_YEAR, ZERO, fraction_of, ticked, total, whole_number
from steuerkern.nodes.assets import money

SPECIAL = ("several_cars", "shared", "driver", "homes", "flat_tax")
METHODS = ("flat", "days", "logbook", "none", "unknown")
MAX_PERIODS = 12
_KM_TOLERANCE = 1


@dataclass(frozen=True)
class _Period:
    first: int
    last: int
    private: Euro
    commute: Euro
    paid: Euro
    deducted: Euro

    def benefit(self, commute: Euro, paid: Euro) -> Euro:
        """What is left of the benefit after the payments, never below zero (BMF 03.03.2022, Rn. 56)."""
        return max(ZERO, self.taxed_private() + commute - self.deducted - paid)

    def taxed_private(self) -> Euro:
        return total([self.private] * (self.last - self.first + 1))

    def taxed_commute(self) -> Euro:
        return total([self.commute] * (self.last - self.first + 1))


def _cars(c: Calc) -> list[str]:
    sources = c.assessment.sources_of(c.entity_id, "employment")
    return [sid for sid in sources if c.flag(f"src.{sid}.company_car", False)]


def _method(c: Calc, sid: str) -> str:
    key = f"src.{sid}.company_car_method"
    method = c.text(key)
    if method not in METHODS:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    return method


def _provable(c: Calc, sid: str, method: str) -> bool:
    """Whether there is something to correct, with proof, and the rules here cover the case."""
    if method in ("logbook", "unknown") or not c.flag(f"src.{sid}.company_car_payslips"):
        return False
    if method != "flat" and not c.flag(f"src.{sid}.company_car_contract"):
        return False
    # Which part of a lower benefit the flat tax of § 40 Abs. 2 EStG has covered is not settled.
    if money(c, f"src.{sid}.commuting_flat_taxed_reimbursement") > ZERO:
        return False
    return not ticked(c, f"src.{sid}.company_car_special", SPECIAL)


def _periods(c: Calc, sid: str, *, flat: bool, pays: bool) -> list[_Period]:
    count = whole_number(c, f"src.{sid}.company_car_periods", MAX_PERIODS, required=True)
    found: list[_Period] = []
    for n in range(1, count + 1):
        key = f"src.{sid}.company_car_{n}_"
        first = whole_number(c, f"{key}from", MONTHS_PER_YEAR, required=True)
        last = whole_number(c, f"{key}to", MONTHS_PER_YEAR, required=True)
        if first == 0 or last < first or any(p.first <= last and first <= p.last for p in found):
            raise c.unsupported(
                "company_car_months", f"Source {sid}: months of the car contradict or overlap", f"{key}from"
            )
        period = _Period(
            first,
            last,
            private=money(c, f"{key}private", None),
            commute=money(c, f"{key}commute", None) if flat else ZERO,
            paid=money(c, f"{key}paid", None) if pays else ZERO,
            deducted=money(c, f"{key}deducted", None) if pays else ZERO,
        )
        if flat:
            _check_distance(c, sid, n, period)
        found.append(period)
    return found


def _check_distance(c: Calc, sid: str, n: int, period: _Period) -> None:
    """Private trips are taxed with 1 % and the way with 0.03 % per kilometre of the same price, so the two
    amounts say how far the way is. If that is not the way of the answers, an amount is misread."""
    if period.private == ZERO:
        return
    count = whole_number(c, f"src.{sid}.commuting_routes", 20)
    keys = [f"src.{sid}.route_{i}_km" for i in range(1, count + 1)] or [f"src.{sid}.commuting_km"]
    ways = [km for key in keys if (km := whole_number(c, key, 1000)) > 0]
    if not ways:
        return
    percent = c.param_number("employment.company_car_commute_percent")
    per_km = geteilt_durch(period.private.betrag * percent, c.param_number("business.car_private_percent"))
    # The payslip rounds to cents, which matters for small amounts only.
    cent = Decimal("0.01")
    low, high = (min(ways) - _KM_TOLERANCE) * per_km - cent, (max(ways) + _KM_TOLERANCE) * per_km + cent
    if not low <= period.commute.betrag <= high:
        raise c.unsupported(
            "company_car_amounts",
            f"Source {sid}: the two amounts of the payslip do not fit the distance to work",
            f"src.{sid}.company_car_{n}_commute",
        )


def driven_days(c: Calc, sid: str) -> list[date]:
    """The days of `company_car_days` in order, each once."""
    key = f"src.{sid}.company_car_days"
    text = c.text(key)
    if text == "none":
        return []
    try:
        days = sorted({date.fromisoformat(day) for day in text.split(",")})
    except ValueError:
        raise c.unsupported("company_car_days_unreadable", f"{key}: not a list of dates", key) from None
    if days[0].year != c.year or days[-1].year != c.year:
        raise c.unsupported("company_car_days_outside", f"{key}: a day of another year", key)
    return days


def _trips_per_period(c: Calc, sid: str, periods: Sequence[_Period]) -> list[int]:
    """The trips that count, at most the yearly maximum in the order of the calendar (Rn. 13 Buchst. c)."""
    days = driven_days(c, sid)
    if any(not any(p.first <= day.month <= p.last for p in periods) for day in days):
        raise c.unsupported(
            "company_car_days_outside",
            f"Source {sid}: a day in a month without a car",
            f"src.{sid}.company_car_days",
        )
    counted = days[: int(c.param_number("employment.company_car_max_trips"))]
    return [sum(p.first <= day.month <= p.last for day in counted) for p in periods]


def _trips_amount(c: Calc, commute: Euro, trips: int) -> Euro:
    """The way to work with 0.002 % per trip, from the monthly amount with 0.03 % (Rn. 13)."""
    trip = c.param_number("employment.company_car_trip_percent")
    month = c.param_number("employment.company_car_commute_percent")
    return fraction_of(commute, trip * trips, month, auf_cent("§ 8 Abs. 2 Satz 3 EStG (cents kept)"))


@dataclass(frozen=True)
class CarLine:
    """One period of one car for the statement to the tax office."""

    source: str
    first: int
    last: int
    private: Euro
    commute: Euro
    paid: Euro
    deducted: Euro
    # With 0.002 %; None where the way to work stays as the employer taxed it.
    trips: int | None = None
    by_trips: Euro | None = None

    def taxed(self) -> Euro:
        """What the employer put on the certificate."""
        return max(ZERO, self.private + self.commute - self.deducted)

    def right(self) -> Euro:
        """What is left of it after the correction."""
        way = self.commute if self.by_trips is None else self.by_trips
        return max(ZERO, self.private + way - self.deducted - self.paid)


@dataclass(frozen=True)
class CarSheet:
    reduction: Euro
    lines: tuple[CarLine, ...] = ()


def car_sheet(c: Calc) -> CarSheet:
    """The correction of all cars of the taxpayer; see `company_car_reduction`."""
    methods = {sid: _method(c, sid) for sid in _cars(c)}
    provable = {sid: _provable(c, sid, method) for sid, method in methods.items()}
    flat = [sid for sid, method in methods.items() if method == "flat"]
    switches = (
        bool(flat)
        and "unknown" not in methods.values()
        and all(provable[sid] and c.has_fact(f"src.{sid}.company_car_days") for sid in flat)
    )
    if switches and len(flat) > 1:
        trips = sum(len(driven_days(c, sid)) for sid in flat)
        if trips > c.param_number("employment.company_car_max_trips"):
            raise c.unsupported(
                "company_car_trips_two_jobs",
                "More trips than the yearly maximum over the cars of several employers",
                f"src.{flat[-1]}.company_car_days",
            )
    kept: list[CarLine] = []
    changed: list[CarLine] = []
    as_taxed = switched = ZERO
    for sid, method in methods.items():
        if not provable[sid]:
            continue
        periods = _periods(c, sid, flat=method == "flat", pays=c.flag(f"src.{sid}.company_car_contract"))
        by_day = switches and method == "flat"
        counts = _trips_per_period(c, sid, periods) if by_day else [0] * len(periods)
        for p, trips in zip(periods, counts, strict=True):
            taxed = p.benefit(p.taxed_commute(), ZERO)
            line = CarLine(sid, p.first, p.last, p.taxed_private(), p.taxed_commute(), p.paid, p.deducted)
            kept.append(line)
            as_taxed = as_taxed + taxed - p.benefit(p.taxed_commute(), p.paid)
            way = _trips_amount(c, p.commute, trips) if by_day else p.taxed_commute()
            changed.append(replace(line, trips=trips, by_trips=way) if by_day else line)
            switched = switched + taxed - p.benefit(way, p.paid)
    result = max(as_taxed, switched)
    if result > ZERO and result > total(c.amount(f"src.{sid}.gross_wage") for sid in methods):
        raise c.unsupported("company_car_exceeds_wage", "The benefit of the car exceeds the gross wage")
    return CarSheet(result, tuple(changed if switched > as_taxed else kept))


@node(
    "company_car_reduction",
    entity="taxpayer",
    citation="§ 8 Abs. 2 Satz 2 und 3, § 19 Abs. 1 EStG; BMF 03.03.2022, Rn. 13, 52-56, 64",
)
def company_car_reduction(c: Calc) -> Euro:
    """By how much the wage is lower than on the certificates because the benefit of the car was too high.

    The switch to single trips holds for all cars of the year (Rn. 13 Buchst. g): it is made only if every
    employer that taxed the monthly rate can be corrected, and only if it pays off. Without payslips, with a
    logbook, a flat tax or one of the special cases nothing is corrected.
    """
    return car_sheet(c).reduction
