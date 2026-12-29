"""What business trips count for: days, meal allowances, the three month limit and all costs.

Every trip is entered as it was: from when to when, where, and what it cost. This module derives the rest and
turns it into the answers the engine works with. Amounts come from `regeln/<year>/` only; a test compares the
sum with the engine. Spec: docs/app/e4d-trips.md.

Rules: § 9 Abs. 4a EStG and BMF 25.11.2020, IV C 5 - S 2353/19/10011 :006 ("Rz." below), read 23.12.2026.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._country import NOT_LISTED
from steuerkern.parameters import load_parameters

from opensteuer_app.catalogue import places

__all__ = [
    "AT_HOME",
    "Book",
    "Day",
    "Hand",
    "Outcome",
    "Trip",
    "TripIn",
    "facts_of",
    "outcome_of",
    "problem_of",
]

ZERO = Euro(0)
# Stands in `countries` for a part of the trip inside Germany.
AT_HOME = "germany"
PLACES = "travel-abroad.meal_allowances"
MAX_DAYS = 366
# The engine and the catalogue take at most this many places abroad.
MAX_PLACES = 30
_DAY_MINUTES = 24 * 60
# § 9 Abs. 4a Satz 3 Nr. 3 EStG: more than 8 hours.
_LONG_DAY_MINUTES = 8 * 60

Meal = Literal["breakfast", "lunch", "dinner"]
Amount = Annotated[str, StringConstraints(pattern=r"^\d{1,7}(\.\d{1,2})?$")]
Line = StringConstraints(strip_whitespace=True, max_length=120)
DayIndex = Annotated[int, Field(ge=0, le=MAX_DAYS)]


# Whose hand fills the answers: the person, or the person's own assistant (docs/app/e9-assistants.md).
Hand = Literal["user", "assistant"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


# The minute of a short day is never added to others, see `outcome_of`.
_STAND_IN = {"long": (time(7), time(18)), "short": (time(12), time(12, 1))}


class Country(_Model):
    """From this day of the trip on, the person was in this place of the official list."""

    day: DayIndex
    place: Annotated[str, StringConstraints(max_length=80)]


class TripIn(_Model):
    """One trip as the person tells it. Days are counted from the day of departure, which is 0."""

    place: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    purpose: Annotated[str, Line] = ""
    # Local time without a zone.
    start: datetime
    end: datetime
    # `exact`: these times were said. Most trips need none: with a night the days count whatever the hours,
    # and without one it only matters whether it was more than 8 hours (`long`) or not (`short`). The times
    # then stand for that and are shown nowhere.
    hours: Literal["exact", "long", "short"] = "exact"
    # Whether the person slept away; only asked if the trip went over a single midnight.
    night: bool | None = None
    countries: Annotated[list[Country], Field(max_length=20)] = []
    # Meals the employer paid, by day.
    meals: dict[DayIndex, list[Meal]] = {}
    km: Annotated[int, Field(ge=0, le=50_000)] = 0
    # The company car was not available for this trip.
    car_needed: bool = False
    tickets: Amount = "0"
    hotel: Amount = "0"
    refund: Amount = "0"

    @model_validator(mode="after")
    def _times_of_hours(self) -> TripIn:
        if self.hours == "short" and self.start.date() != self.end.date():
            raise ValueError("Only a single day can be a short one")
        if self.hours != "exact":
            begin, stop = _STAND_IN[self.hours]
            self.start = datetime.combine(self.start.date(), begin)
            self.end = datetime.combine(self.end.date(), stop)
        return self

    def minutes(self) -> dict[date, int]:
        """Minutes away on each calendar day."""
        result: dict[date, int] = {}
        day = self.start.date()
        while day <= self.end.date():
            midnight = datetime.combine(day, datetime.min.time())
            begin, stop = max(self.start, midnight), min(self.end, midnight + timedelta(days=1))
            if stop > begin:
                result[day] = (stop - begin) // timedelta(minutes=1)
            day += timedelta(days=1)
        return result

    def is_before(self, year: int) -> bool:
        return max(self.minutes(), default=self.start.date()).year < year

    def total_minutes(self) -> int:
        return (self.end - self.start) // timedelta(minutes=1)

    def asks_night(self) -> bool:
        """Two calendar days, but less than 24 hours: only the person knows whether there was a bed."""
        return len(self.minutes()) == 2 and self.total_minutes() < _DAY_MINUTES

    def stayed(self) -> bool:
        return self.night is True if self.asks_night() else len(self.minutes()) > 1

    def country_on(self, day: date) -> str:
        """The last place reached that day decides, also for the day of return (Rz. 52)."""
        index = (day - self.start.date()).days
        reached = [c.place for c in sorted(self.countries, key=lambda c: c.day) if c.day <= index]
        return reached[-1] if reached else AT_HOME

    def last_abroad(self) -> str:
        """For a trip without a night: the last place of work abroad (R 9.6 Abs. 3 LStR)."""
        abroad = [c.place for c in sorted(self.countries, key=lambda c: c.day) if c.place != AT_HOME]
        return abroad[-1] if abroad else AT_HOME

    def meals_on(self, day: date) -> set[Meal]:
        return set(self.meals.get((day - self.start.date()).days, []))


class Trip(TripIn):
    id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{12}$")]
    # Whose word it is: the person's, or that of the person's own assistant.
    origin: Hand = "user"


class Book(_Model):
    """The trips for one employer or business, and what they last wrote into the answers."""

    way: Literal["trips", "totals"] | None = None
    trips: Annotated[list[Trip], Field(max_length=500)] = []
    # The answers as they were last written, by the last part of the key.
    written: dict[str, bool | str] = {}
    # What the person had typed in before the trips replaced it.
    before: dict[str, bool | str] = {}


@dataclass
class Day:
    """One calendar day of a trip and what it brings."""

    date: date
    # `none`: no allowance, see `why`.
    kind: Literal["full", "partial", "none"]
    country: str = AT_HOME
    meals: frozenset[Meal] = frozenset()
    amount: Euro = ZERO
    # `short`, `other_year`, `limit` (three months over), `other_trip` (the day counts there) or `other_day`
    # (the hours count for the other day of the trip).
    why: str | None = None


@dataclass
class Outcome:
    trip: Trip
    days: list[Day] = field(default_factory=list)
    car: Euro = ZERO

    @property
    def food(self) -> Euro:
        return _sum(day.amount for day in self.days)

    @property
    def amount(self) -> Euro:
        """Less than 0 if the employer paid back more than the trip counts for."""
        costs = self.food + self.car + Euro(self.trip.tickets) + Euro(self.trip.hotel)
        return costs - Euro(self.trip.refund)


def _sum(amounts: Any) -> Euro:
    result = ZERO
    for amount in amounts:
        result = result + amount
    return result


# -- checks -----------------------------------------------------------------------------------------------


def problem_of(trip: Trip, others: Sequence[Trip], year: int) -> str | None:
    """Why the trip cannot be counted, as a code."""
    if trip.start.tzinfo is not None or trip.end.tzinfo is not None:
        return "order"
    if trip.end <= trip.start:
        return "order"
    if trip.total_minutes() > MAX_DAYS * _DAY_MINUTES:
        return "too_long"
    if not year - 1 <= trip.start.year <= year:
        return "other_year"
    # A trip of the year before counts for nothing but the three months at one place.
    if trip.is_before(year) and (
        trip.km or any(Euro(x) != ZERO for x in (trip.tickets, trip.hotel, trip.refund))
    ):
        return "costs_before"
    if trip.asks_night() and trip.night is None:
        return "night_needed"
    known = {AT_HOME, *places(year, PLACES)}
    if any(country.place not in known for country in trip.countries):
        return "unknown_place"
    if any(_overlap(trip, other) for other in others if other.id != trip.id):
        return "overlap"
    return None


def _overlap(one: Trip, other: Trip) -> bool:
    """Whether somebody would have been on both trips at once."""
    if one.hours == other.hours == "exact":
        return one.start < other.end and other.start < one.end
    # Without the hours only the days speak. A day may end one trip and begin the next, and hold two
    # appointments.
    first, last = max(one.start.date(), other.start.date()), min(one.end.date(), other.end.date())
    if first > last:
        return False
    if first < last or _site(one) == _site(other):
        return True
    return any(trip.start.date() < first < trip.end.date() for trip in (one, other))


# -- the three months -------------------------------------------------------------------------------------


def _site(trip: TripIn) -> str:
    return " ".join(trip.place.casefold().split())


def _three_months_after(day: date) -> date:
    month = day.month + 3
    year, month = day.year + (month - 1) // 12, (month - 1) % 12 + 1
    try:
        return date(year, month, day.day)
    except ValueError:  # there is no such day, so the period ends with the month
        return date(year, month + 1, 1)


def _stays(trips: Sequence[Trip]) -> tuple[dict[str, list[tuple[date, date]]], dict[str, date]]:
    """By place: the periods without an allowance, and the first day of the first longer stay.

    § 9 Abs. 4a Satz 6 and 7 EStG: only the first three months at the same place of work; a break of four
    weeks starts them anew. They begin once the place is visited on three days a week (Rz. 55).
    """
    days: dict[str, set[date]] = defaultdict(set)
    for trip in trips:
        days[_site(trip)].update(trip.minutes())
    over: dict[str, list[tuple[date, date]]] = {}
    first: dict[str, date] = {}
    for site, found in days.items():
        dates = sorted(found)
        start: date | None = None
        for i, day in enumerate(dates):
            if i and day - dates[i - 1] > timedelta(days=28):
                start = None
            if start is None and i + 2 < len(dates) and dates[i + 2] - day < timedelta(days=7):
                start = day
                first.setdefault(site, day)
            if start is not None and day >= (limit := _three_months_after(start)):
                ends = over.setdefault(site, [])
                if ends and ends[-1][0] == limit:
                    ends[-1] = (limit, day)
                else:
                    ends.append((limit, day))
    return over, first


# -- the days ---------------------------------------------------------------------------------------------


class _Rates:
    """The amounts of the year; meal cuts are shares of the full day of the place (§ 9 Abs. 4a Satz 8)."""

    def __init__(self, year: int) -> None:
        self._parameters = load_parameters(year)
        self.car = Euro(self._number("employment.business_travel_car_rate"))
        self._abroad: Any = self._parameters.get(PLACES).value

    def _number(self, key: str) -> Decimal:
        value = self._parameters.get(key).value
        assert isinstance(value, Decimal)
        return value

    def gross(self, kind: str, country: str) -> Euro:
        if country == AT_HOME:
            return Euro(self._number(f"employment.meal_allowance_{kind}_day"))
        full, partial = self._abroad["luxemburg" if country == NOT_LISTED else country]
        return Euro(full if kind == "full" else partial)

    def net(self, day: Day) -> Euro:
        """Never below 0 for a day."""
        full = self.gross("full", day.country)
        cut = _sum(
            full.mal(
                prozent(
                    self._number(
                        "employment.meal_reduction_breakfast"
                        if meal == "breakfast"
                        else "employment.meal_reduction_main_meal"
                    )
                ),
                ab_cent("§ 9 Abs. 4a Satz 8 EStG: share of the full-day rate (exact cents)"),
            )
            for meal in day.meals
        )
        return max(ZERO, self.gross(day.kind, day.country) - cut)


@dataclass
class _Claim:
    """A trip that could bring the allowance of a day."""

    outcome: Outcome
    day: Day


def outcome_of(trips: Sequence[Trip], year: int, company_car: bool | None) -> list[Outcome]:
    """What each trip brings, in the order of the calendar. A day brings one allowance, however many trips."""
    rates = _Rates(year)
    outcomes = [Outcome(trip) for trip in sorted(trips, key=lambda t: (t.start, t.id))]
    over, _ = _stays(trips)
    claims: dict[date, list[_Claim]] = defaultdict(list)
    # Trips without a night that bring nothing on their own; several on one day may add up.
    left: list[Outcome] = []

    def limited(trip: Trip, day: date) -> bool:
        return any(begin <= day <= end for begin, end in over.get(_site(trip), []))

    for outcome in outcomes:
        trip, minutes = outcome.trip, outcome.trip.minutes()
        outcome.days = [Day(day, "none", why="short") for day in minutes]
        if company_car is not True or trip.car_needed:
            # § 9 Abs. 1 Satz 3 Nr. 4a Satz 2 EStG. With a company car free of charge the own car does not
            # count (BFH 21.01.2026, VI R 30/24), unless it was not available.
            outcome.car = rates.car.mal(Decimal(trip.km), ab_cent("whole km times the rate (exact)"))
        if trip.stayed():
            for day in outcome.days:
                # Satz 3 Nr. 1 and 2: 24 hours away, else the day of departure or return, however short.
                full = minutes[day.date] == _DAY_MINUTES
                claims[day.date].append(
                    _Claim(outcome, Day(day.date, "full" if full else "partial", trip.country_on(day.date)))
                )
        elif trip.total_minutes() > _LONG_DAY_MINUTES:
            # Satz 3 Nr. 3: hours over midnight add up and count for the day with more of them (Rz. 47).
            main = max(sorted(minutes), key=lambda day: minutes[day])
            whole = trip.total_minutes() == _DAY_MINUTES
            claims[main].append(
                _Claim(outcome, Day(main, "full" if whole else "partial", trip.last_abroad()))
            )
            for day in outcome.days:
                if day.date != main:
                    day.why = "other_day"
        else:
            if trip.hours != "short":
                left.append(outcome)

    def settle(claim: _Claim, involved: Sequence[Trip]) -> None:
        day = claim.day
        meals: set[Meal] = set()
        for trip in involved:
            meals |= trip.meals_on(day.date)
        if not claim.outcome.trip.stayed():
            # A meal on either day of a trip over midnight cuts its one allowance (Rz. 75, example 49).
            meals.update(meal for given in claim.outcome.trip.meals.values() for meal in given)
        day.meals = frozenset(meals)
        day.amount = rates.net(day)
        at = next(i for i, d in enumerate(claim.outcome.days) if d.date == day.date)
        claim.outcome.days[at] = day

    def refuse(claim: _Claim, why: str) -> None:
        for day in claim.outcome.days:
            if day.date == claim.day.date:
                day.why = why

    taken: set[date] = set()
    for date_, found in sorted(claims.items()):
        if date_.year != year:
            for claim in found:
                refuse(claim, "other_year")
            continue
        open_ = [claim for claim in found if not limited(claim.outcome.trip, date_)]
        for claim in found:
            if claim not in open_:
                refuse(claim, "limit")
        if not open_:
            continue
        # One allowance per day, the higher one (§ 9 Abs. 4a Satz 3; Rz. 49, example 33).
        best = max(open_, key=lambda claim: rates.gross(claim.day.kind, claim.day.country))
        settle(best, [o.trip for o in outcomes if date_ in o.trip.minutes()])
        taken.add(date_)
        for claim in open_:
            if claim is not best:
                refuse(claim, "other_trip")
                if not claim.outcome.trip.stayed():
                    left.append(claim.outcome)

    # Rz. 47: several absences on one day add up. The hours of a trip that brought something are used up.
    on_day: dict[date, list[Outcome]] = defaultdict(list)
    for outcome in left:
        for day in outcome.trip.minutes():
            if day.year != year:
                refuse(_Claim(outcome, Day(day, "none")), "other_year")
            elif day not in taken and not limited(outcome.trip, day):
                on_day[day].append(outcome)
    used: set[str] = set()
    for date_, found_ in sorted(on_day.items()):
        together = [outcome for outcome in found_ if outcome.trip.id not in used]
        if sum(outcome.trip.minutes()[date_] for outcome in together) <= _LONG_DAY_MINUTES:
            continue
        together.sort(key=lambda outcome: outcome.trip.start)
        abroad = [outcome for outcome in together if outcome.trip.last_abroad() != AT_HOME]
        last = (abroad or together)[-1]
        settle(_Claim(last, Day(date_, "partial", last.trip.last_abroad())), [o.trip for o in together])
        used.update(outcome.trip.id for outcome in together)
        for outcome in together:
            if outcome is not last:
                refuse(_Claim(outcome, Day(date_, "none")), "other_trip")
    return outcomes


def long_stays(trips: Sequence[Trip], year: int) -> list[dict[str, str]]:
    """Places with more than three months in the year, and the day from which meals no longer count."""
    over, _ = _stays(trips)
    names = {_site(trip): trip.place for trip in trips}
    return [
        {"place": names[site], "from": begin.isoformat()}
        for site, periods in over.items()
        for begin, end in periods
        if end.year >= year
    ]


def stays_from_january(trips: Sequence[Trip], year: int) -> list[str]:
    """Places with a longer stay early in January: the three months may have begun in the year before."""
    _, first = _stays(trips)
    names = {_site(trip): trip.place for trip in trips}
    return [names[site] for site, day in first.items() if date(year, 1, 1) <= day < date(year, 1, 29)]


# -- the answers ------------------------------------------------------------------------------------------


def _abroad_part(meals: frozenset[Meal]) -> str | None:
    mains = len(meals - {"breakfast"})
    if mains == 2:
        return "two_meals"
    if mains == 1:
        return "breakfast_main" if "breakfast" in meals else "one_main_meal"
    return "breakfast_only" if meals else None


def _counts(days: Sequence[Day], prefix: str, *, abroad: bool) -> dict[str, str]:
    """The number of days by kind and by meals the employer paid."""
    full = [day for day in days if day.kind == "full"]
    partial = [day for day in days if day.kind == "partial"]
    kinds = ["breakfast_only", "one_main_meal", *(["breakfast_main"] if abroad else []), "two_meals"]
    parts = [_abroad_part(day.meals) for day in partial]
    if not abroad:
        parts = ["two_meals" if part == "breakfast_main" else part for part in parts]
    return {
        f"{prefix}days_full": str(len(full)),
        f"{prefix}days_partial": str(len(partial)),
        **{
            f"{prefix}full_{meal}_days": str(sum(meal in day.meals for day in full))
            for meal in ("breakfast", "lunch", "dinner")
        },
        **{f"{prefix}part_{kind}_days": str(parts.count(kind)) for kind in kinds},
    }


def facts_of(outcomes: Sequence[Outcome], company_car: bool | None) -> dict[str, bool | str]:
    """The answers of the yearly questions, by the last part of their key. Empty without a trip."""
    if not outcomes:
        return {}
    days = [day for outcome in outcomes for day in outcome.days if day.kind != "none"]
    abroad: dict[str, list[Day]] = defaultdict(list)
    for day in sorted(days, key=lambda day: day.date):
        if day.country != AT_HOME:
            abroad[day.country].append(day)
    trips = [outcome.trip for outcome in outcomes]
    facts: dict[str, bool | str] = {
        "business_travel": True,
        "travel_abroad": bool(abroad),
        "travel_car_km": str(sum(t.km for t in trips if company_car is not True or t.car_needed)),
        "travel_other_costs": str(_sum(Euro(t.tickets) for t in trips).betrag),
        "travel_accommodation": str(_sum(Euro(t.hotel) for t in trips).betrag),
        "travel_reimbursement": str(_sum(Euro(t.refund) for t in trips).betrag),
        # Days beyond the three months are left out above.
        "travel_three_month_limit_ok": True,
        **_counts([day for day in days if day.country == AT_HOME], "travel_", abroad=False),
    }
    if abroad:
        facts["trip_abroad_items"] = str(len(abroad))
    for n, (place, there) in enumerate(abroad.items(), start=1):
        facts[f"trip_abroad_{n}_place"] = place
        facts |= _counts(there, f"trip_abroad_{n}_", abroad=True)
    return facts
