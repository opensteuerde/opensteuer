"""What a calendar says about each day of the year (docs/app/e4c-calendar-import.md).

Rules only: words in the title, the place and the length of an event. What they do not settle is given back
without a kind, and the person is asked. Everything here is a proposal; nothing is counted.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, NamedTuple

from opensteuer_app.working_days import public_holidays

__all__ = ["sort_days"]

ASK = "ask"
# From here on an entry such as "Büro" describes the day and not an errand.
_HALF_DAY_MINUTES = 4 * 60
# An event without a place says nothing about where somebody was, unless it takes most of the day.
_MOST_OF_THE_DAY_MINUTES = 5 * 60
# § 9 Abs. 4a Satz 3 Nr. 3 EStG: more than 8 hours.
_MEAL_MINUTES = 8 * 60
_DAY_MINUTES = 24 * 60
# Entries outside these hours are private unless they name a trip.
_WORK_STARTS, _WORK_ENDS = 7 * 60, 17 * 60


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b")


_CANCELLED = _words(r"abgesagt|abgelehnt|entfällt|fällt aus|storniert|canceled|cancelled|declined")
_PRIVATE = _words(
    r"geburtstage?|birthday|hochzeitstag|namenstag|feiertag|public holiday|schulferien|sommerferien"
    r"|herbstferien|winterferien|osterferien|pfingstferien|weihnachtsferien|fastnachtsferien|zeitumstellung"
    r"|müllabfuhr|biotonne|restmüll|gelber sack|papiertonne|altpapier"
    r"|(?:zahn|haus|haut|kinder|tier|augen)?arzt|(?:zahn|haus|haut|kinder|tier|augen)?arzttermin|zahnreinigung|physio\w*|friseur\w*|elternabend"
)
_SICK = _words(r"krank\w*|arbeitsunfähig\w*|au|sick(?: day| leave)?|kind krank")
_LEAVE = _words(
    r"(?:rest|sonder|bildungs|jahres|erholungs)?urlaub(?:stage?)?|urlaub|betriebsferien"
    r"|(?:über|ueber)stundenabbau|(?:zeit|freizeit)ausgleich|gleittag|brückentag|elternzeit|frei|vacation"
    r"|annual leave|pto|day off|holidays?"
)
_HOME = _words(
    r"home[ -]?office|ho|wfh|working from home|work from home|mobiles? arbeiten|telearbeit"
    r"|zu ?hause(?: arbeiten)?|home"
)
_OFFICE = _words(r"büro(?:tag)?|buero|office|in der firma|firma|präsenz(?:tag)?|im betrieb|vor ort im büro")
# Words that change nothing about the ones above.
_FILLER = _words(r"tag|ganztägig|ganzer|ganze|im|in|ich|mein|meine|heute|den|der|gemeldet|geplant|genehmigt")
_TRIP = _words(
    r"dienstreisen?|geschäftsreisen?|business trip|außendienst|aussendienst|außentermin|aussentermin"
    r"|auswärtstermin|auswärts|baustelle|montage|messebesuch"
)
# These may also take place in the own office, so they need a place.
_MAYBE_TRIP = _words(
    r"kunden?|kunden\w*|vor[ -]ort\w*|\w*messe|\w*schulung|\w*seminar|fortbildung|weiterbildung|lehrgang"
    r"|\w*konferenz|conference|kongress|\w*tagung|\w*workshop|training|offsite"
)
_ONLINE = re.compile(
    r"https?://|\b(?:online|remote|virtuell|digital|teams|zoom|webex|skype|google meet|hangouts?|webinar"
    r"|telko|telefon\w*|telefonat|anruf\w*|anrufen|call|video\w*|dial[ -]?in)\b"
)
_INHOUSE = re.compile(
    r"\b(?:raum|\w*besprechungsraum|\w*besprechungszimmer|meetingraum|\w*konferenzraum|room|sitzungssaal|kantine)\b"
)


class _Event(NamedTuple):
    kind: str
    title: str
    place: str
    # Where the person was: the place, or the title if there is none.
    site: str
    days: int
    minutes: int
    # Start and end on the day in minutes; None for a whole day.
    span: tuple[int, int] | None


def _plain(text: str) -> str:
    return " ".join(re.sub(r"str(?:aße|asse|\.)", "str", text.casefold().replace("ß", "ss")).split())


def _is_at(place: str, address: str) -> bool:
    """The place names the street and number of the address."""
    street = _plain(address).partition(",")[0]
    return (
        bool(re.search(r"\d", street)) and re.search(rf"(?<!\w){re.escape(street)}(?!\w)", place) is not None
    )


def _day_word(title: str) -> tuple[str, bool] | None:
    """Kind of day the title names, and whether it says nothing else: "Urlaub Tom" may mean a colleague."""
    for kind, words in (("sick", _SICK), ("leave", _LEAVE), ("home", _HOME), ("office", _OFFICE)):
        if words.search(title):
            rest = _FILLER.sub(" ", words.sub(" ", title))
            return kind, not re.search(r"[\w?]", rest)
    return None


def _kind(event: dict[str, Any], *, home: str, work: str, workday: bool) -> str | None:
    """The kind of day an event proposes, `ASK`, or None if it says nothing about the day."""
    title, place = event["title"].casefold(), _plain(event["place"])
    minutes = _DAY_MINUTES if event["minutes"] is None else event["minutes"]
    if _CANCELLED.search(title) or _PRIVATE.search(title):
        return None
    sure = not event["open"]
    named = _day_word(title)
    if named is not None:
        kind, clean = named
        if clean:
            return kind if sure and minutes >= _HALF_DAY_MINUTES else ASK
        # "Urlaub planen" for an hour is a note; a whole day with more words may be somebody else's.
        if minutes >= _HALF_DAY_MINUTES and not _TRIP.search(title) and not _MAYBE_TRIP.search(title):
            return ASK
    if _ONLINE.search(title) or _ONLINE.search(place) or (home and _is_at(place, home)):
        return None
    if (work and _is_at(place, work)) or _OFFICE.fullmatch(place):
        return "office" if sure else ASK
    if _INHOUSE.search(place):
        return None
    if _TRIP.search(title) and (place or minutes >= _HALF_DAY_MINUTES):
        return "trip" if sure else ASK
    if _MAYBE_TRIP.search(title):
        return "trip" if place and sure and workday else ASK
    if not workday:
        return None
    if event["minutes"] is None:
        return ASK
    if place:
        start = event["start_minute"]
        return ASK if start < _WORK_ENDS and start + minutes > _WORK_STARTS else None
    return ASK if minutes >= _MOST_OF_THE_DAY_MINUTES else None


def _spans(event: dict[str, Any], first: date, last: date) -> dict[date, tuple[int, int] | None]:
    """The part of the event on each of its days."""
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    if event["minutes"] is None:
        return dict.fromkeys(days)
    start, end = event["start_minute"], event["start_minute"] + event["minutes"]
    if len(days) == 1:
        # A night shift stands on one day although it ends on the next.
        return {days[0]: (start, end)}
    return {
        day: (max(0, start - n * _DAY_MINUTES), min(_DAY_MINUTES, end - n * _DAY_MINUTES))
        for n, day in enumerate(days)
    }


def _settle(events: list[_Event]) -> tuple[str | None, str | None, list[_Event]]:
    """The kind of one day, what it is if the open event does not matter, and the events that decide it."""
    by_kind: dict[str, list[_Event]] = defaultdict(list)
    for event in events:
        by_kind[event.kind].append(event)
    away = by_kind["sick"] or by_kind["leave"]
    trips = by_kind["trip"]
    if away:
        return (None, None, away + trips) if trips else (away[0].kind, None, away)
    if trips:
        return "trip", None, trips
    at = by_kind["home"] + by_kind["office"]
    if by_kind["home"] and by_kind["office"]:
        return None, None, at
    if by_kind[ASK]:
        return None, at[0].kind if at else None, by_kind[ASK]
    return at[0].kind, None, at


def sort_days(
    events: list[dict[str, Any]], year: int, state: str, *, home: str = "", work: str = ""
) -> dict[str, Any]:
    """The days with an entry that matters. A day the rules cannot settle has the kind None."""
    holidays = public_holidays(year, state)
    by_day: dict[date, list[_Event]] = defaultdict(list)
    for event in events:
        first, last = date.fromisoformat(event["first"]), date.fromisoformat(event["last"])
        days = _spans(event, first, last)
        workday = any(day.weekday() < 5 and day not in holidays for day in days)
        kind = _kind(event, home=home, work=work, workday=workday)
        if kind is None:
            continue
        for day, span in days.items():
            free = day.weekday() > 4 or day in holidays
            # Nobody takes leave on a free day, and a repeated "Homeoffice" does not mean the holiday.
            if free and (
                kind in {"leave", "sick"}
                or (kind in {"home", "office"} and (day in holidays or len(days) > 1))
            ):
                continue
            minutes = _DAY_MINUTES if span is None else span[1] - span[0]
            site = _plain(event["place"]) or event["title"].casefold()
            by_day[day].append(_Event(kind, event["title"], event["place"], site, len(days), minutes, span))

    settled = {}
    for day, found in by_day.items():
        kind, otherwise, deciding = _settle(found)
        # The event with the most days, then the longest one, gives the day its name.
        deciding.sort(key=lambda e: (-e.days, -e.minutes, e.title))
        settled[day] = (kind, otherwise, deciding)

    series: dict[tuple[str, str], int] = {}
    labels: list[dict[str, str]] = []
    sites: dict[str, int] = {}
    result = []
    for day in sorted(settled):
        if day.year != year:
            continue
        kind, otherwise, deciding = settled[day]
        main = deciding[0]
        title = main.title
        if kind is None and len({e.kind for e in deciding}) > 1:
            title = " + ".join(dict.fromkeys(e.title for e in deciding))
        name = (title.casefold(), main.place.casefold())
        if name not in series:
            series[name] = len(series)
            labels.append({"title": title, "place": main.place})
        spans = [e.span for e in deciding if e.span is not None]
        beyond = settled.get(day + timedelta(days=1 if day.month == 12 else -1))
        result.append(
            {
                "date": day.isoformat(),
                "kind": kind,
                "otherwise": otherwise,
                "series": series[name],
                "site": sites.setdefault(main.site, len(sites)),
                # From the first to the last entry in minutes of the day; None if only whole days are known.
                "hours": [min(start for start, _ in spans), max(end for _, end in spans)] if spans else None,
                "long": bool(spans)
                and max(end for _, end in spans) - min(start for start, _ in spans) > _MEAL_MINUTES,
                # The trip began before the first or goes on after the last day of the year.
                "runs_on": (day.month, day.day) in {(1, 1), (12, 31)}
                and beyond is not None
                and beyond[2][0].site == main.site,
            }
        )
    return {"series": labels, "days": result, "holidays": [day.isoformat() for day in sorted(holidays)]}
