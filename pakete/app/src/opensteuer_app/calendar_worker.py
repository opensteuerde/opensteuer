"""Child process that opens an untrusted calendar: `python -I -m opensteuer_app.calendar_worker <year>`.

Reads an iCalendar file, or a zip archive of them as Google exports it, from stdin and writes one JSON object
to stdout: every event of the year with its repetitions worked out. It runs apart from the server with limits
on memory and processor time, because a short rule can repeat without end. Nothing is written to disk.
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from opensteuer_app.document_worker import Refused, _limit_resources

ZIP_MAGIC = b"PK\x03\x04"
MAX_TEXT_BYTES = 40 * 1024 * 1024
MAX_FILES = 50
MAX_EVENTS = 30_000
MAX_OCCURRENCES = 40_000
# Titles and places are only shown and searched for words.
MAX_TEXT = 120
# An event that crosses midnight but is no longer than this is one evening or night shift.
NIGHT = timedelta(hours=12)
ZONE = ZoneInfo("Europe/Berlin")
# Nobody repeats an appointment every hour; such a rule only costs time.
_FREQUENCIES = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
_MIDNIGHT = time()


def _texts(data: bytes) -> list[bytes]:
    """The calendars in the file, unpacked no further than the limit."""
    if not data.startswith(ZIP_MAGIC):
        if len(data) > MAX_TEXT_BYTES:
            raise Refused("too_large")
        return [data]
    texts, left = [], MAX_TEXT_BYTES
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [entry for entry in archive.infolist() if entry.filename.lower().endswith(".ics")]
            if len(names) > MAX_FILES:
                raise Refused("too_large")
            for name in names:
                with archive.open(name) as member:
                    text = member.read(left + 1)
                left -= len(text)
                if left < 0:
                    raise Refused("too_large")
                texts.append(text)
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError):
        raise Refused("unsupported_type") from None
    return texts


def _short(value: Any) -> str:
    """One printable line."""
    text = "".join(char if char.isprintable() else " " for char in str(value or "")[: 4 * MAX_TEXT])
    return " ".join(text.split())[:MAX_TEXT]


def _listed(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def _address(person: Any) -> str:
    return str(person).lower().removeprefix("mailto:").strip()


def _attendance(event: Any, owner: str) -> str:
    """`gone` if the owner declined, `open` if that cannot be told or nobody has decided yet."""
    status = str(event.get("STATUS", "")).upper()
    if status == "CANCELLED":
        return "gone"
    answers = {
        _address(person): str(getattr(person, "params", {}).get("PARTSTAT", "")).upper()
        for person in _listed(event.get("ATTENDEE"))
    }
    if answers.get(owner) == "DECLINED" or (answers and set(answers.values()) == {"DECLINED"}):
        return "gone"
    own_open = answers.get(owner) in {"TENTATIVE", "NEEDS-ACTION"}
    # Without the address of the owner nobody knows whose "no" it is.
    someone_declined = owner not in answers and "DECLINED" in answers.values()
    return "open" if status == "TENTATIVE" or own_open or someone_declined else "sure"


def _local(value: date) -> date:
    """Local time without a zone; a time without a zone is meant locally."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        value = value.astimezone(ZONE)
    return value.replace(tzinfo=None) if isinstance(value, datetime) else value


def _occurrence(event: Any, owner: str, year: int) -> dict[str, Any] | None:
    """What is left of one event, or None if it did not happen or lies outside the year."""
    attendance = _attendance(event, owner)
    if attendance == "gone":
        return None
    start = _local(event.decoded("DTSTART"))
    if "DTEND" in event:
        end = _local(event.decoded("DTEND"))
    elif "DURATION" in event:
        end = _local(event.decoded("DTSTART") + event.decoded("DURATION"))
    else:
        end = start if isinstance(start, datetime) else start + timedelta(days=1)
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        all_day, hours = True, None
    else:
        end = max(start, end)
        # Outlook writes whole days as midnight to midnight.
        all_day = end > start and start.time() == end.time() == _MIDNIGHT
        hours = end - start
    # The first and the last day of the event.
    first = start.date() if isinstance(start, datetime) else start
    last = end.date() if isinstance(end, datetime) else end
    if last > first and (all_day or (isinstance(end, datetime) and end.time() == _MIDNIGHT)):
        last -= timedelta(days=1)
    if not all_day and hours is not None and last > first and hours <= NIGHT:
        # § 9 Abs. 4a Satz 3 Nr. 3 EStG: one absence over midnight counts on the day with the larger part.
        midnight = datetime.combine(last, _MIDNIGHT)
        first = last = first if midnight - start >= end - midnight else last
    # One day more on both sides shows whether a trip goes on over the turn of the year.
    if last < date(year - 1, 12, 31) or first > date(year + 1, 1, 1):
        return None
    return {
        "title": _short(event.get("SUMMARY")),
        "place": _short(event.get("LOCATION")),
        "first": max(first, date(year - 1, 12, 31)).isoformat(),
        "last": min(last, date(year + 1, 1, 1)).isoformat(),
        "all_day": all_day,
        "start_minute": 0 if all_day else start.hour * 60 + start.minute,
        "minutes": None if all_day or hours is None else int(hours.total_seconds()) // 60,
        "open": attendance == "open",
    }


def _expanded(events: list[Any], year: int) -> Iterable[Any]:
    """The events of one series in the year, with exceptions and moved dates."""
    if len(events) == 1 and not any(name in events[0] for name in ("RRULE", "RDATE", "RECURRENCE-ID")):
        return events
    import recurring_ical_events
    from icalendar import Calendar

    for event in events:
        for rule in _listed(event.get("RRULE")):
            if not set(rule.get("FREQ", [])) <= _FREQUENCIES:
                raise ValueError("rule repeats too often")
    series = Calendar()
    for event in events:
        series.add_component(event)
    return recurring_ical_events.of(series).between(date(year - 1, 12, 31), date(year + 1, 1, 2))


def _owner(calendars: list[Any], events: list[Any]) -> str:
    """Google names the main calendar after its owner; else the one address in every invitation."""
    for calendar in calendars:
        name = str(calendar.get("X-WR-CALNAME", "")).strip().lower()
        if "@" in name and " " not in name and "calendar.google.com" not in name:
            return name
    seen: Counter[str] = Counter()
    invitations = 0
    for event in events:
        people = {_address(person) for person in _listed(event.get("ATTENDEE"))}
        invitations += bool(people)
        seen.update(people)
    everywhere = [address for address, count in seen.items() if count == invitations]
    return everywhere[0] if invitations >= 5 and len(everywhere) == 1 else ""


def read_calendar(data: bytes, year: int) -> tuple[int, list[dict[str, Any]]]:
    """The number of events that could not be read, and the events of the year."""
    from icalendar import Calendar

    texts = _texts(data)
    if sum(text.upper().count(b"BEGIN:VEVENT") for text in texts) > MAX_EVENTS:
        raise Refused("too_large")
    calendars = []
    for text in texts:
        try:
            calendars += [
                part for part in Calendar.from_ical(text, multiple=True) if part.name == "VCALENDAR"
            ]
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise Refused("unsupported_type") from None
    if not calendars:
        raise Refused("unsupported_type")
    series: dict[Any, list[Any]] = defaultdict(list)
    everything = []
    for number, calendar in enumerate(calendars):
        for index, event in enumerate(calendar.walk("VEVENT")):
            everything.append(event)
            # Without an identifier an event stands alone.
            series[number, str(event.get("UID") or index)].append(event)
    owner = _owner(calendars, everything)
    unread, found = 0, []
    for events in series.values():
        try:
            for event in _expanded(events, year):
                occurrence = _occurrence(event, owner, year)
                if occurrence is not None:
                    found.append(occurrence)
                    if len(found) > MAX_OCCURRENCES:
                        raise Refused("too_large")
        except Refused:
            raise
        except (
            Exception
        ):  # a hostile or broken event can fail anywhere in the library; it is counted and shown
            unread += 1
    return unread, found


def main() -> None:
    _limit_resources()
    code, unread, found = None, 0, []
    try:
        unread, found = read_calendar(sys.stdin.buffer.read(), int(sys.argv[1]))
    except Refused as refusal:
        code = str(refusal)
    print(json.dumps({"code": code, "unread": unread, "events": found}))


if __name__ == "__main__":
    main()
