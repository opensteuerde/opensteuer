"""The calendar import (docs/app/e4c-calendar-import.md) with synthetic calendars, counted by hand."""

from __future__ import annotations

import base64
import io
import json
import logging
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opensteuer_app import calendar_import, calendar_worker, documents
from opensteuer_app.calendar_days import sort_days
from opensteuer_app.calendar_worker import read_calendar

CALENDAR = Path(__file__).with_name("calendar-2025.ics").read_bytes()
HOME = "Beispielstraße 2, 72072 Tübingen"
WORK = "Beispielweg 1, 70173 Stuttgart"


def calendar(*events: str, head: str = "") -> bytes:
    """One calendar; an event is given by its lines, separated by `|`."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:test", *filter(None, [head])]
    for number, event in enumerate(events):
        uid = [] if "UID:" in event else [f"UID:{number}"]
        lines += ["BEGIN:VEVENT", *uid, *event.split("|"), "END:VEVENT"]
    return "\r\n".join([*lines, "END:VCALENDAR", ""]).encode()


def whole(first: str, after: str, title: str, *more: str) -> str:
    return "|".join([f"DTSTART;VALUE=DATE:{first}", f"DTEND;VALUE=DATE:{after}", f"SUMMARY:{title}", *more])


def timed(day: str, start: str, end: str, title: str, place: str = "", *more: str) -> str:
    zone = "TZID=Europe/Berlin"
    return "|".join(
        [f"DTSTART;{zone}:{day}T{start}00", f"DTEND;{zone}:{day}T{end}00", f"SUMMARY:{title}", *more]
        + ([f"LOCATION:{place}"] if place else [])
    )


def days_of(data: bytes, year: int = 2025, state: str = "BW", **addresses: str) -> dict[str, dict[str, Any]]:
    unread, events = read_calendar(data, year)
    assert unread == 0
    return {day["date"]: day for day in sort_days(events, year, state, **addresses)["days"]}


def kinds(*events: str, **addresses: str) -> dict[str, str | None]:
    return {day: found["kind"] for day, found in days_of(calendar(*events), **addresses).items()}


def test_the_synthetic_year() -> None:
    days = days_of(CALENDAR)
    # Homeoffice: 52 Fridays in 2025, less 3 holidays (18 April, 3 October, 26 December), less the exception
    # of 14 February, less 8 and 15 August on leave = 46; 14 March was moved to the 13th and still counts.
    # Leave: 4 to 15 August without the weekend = 10. Ill: 5 and 6 February = 2.
    # Trips: 4 of 5 Tuesdays with the customer (18 March cancelled), 3 days Hamburg, 4 days fair, 1 workshop,
    # 30 and 31 December = 14. Asked: "Projekt Nord" = 1.
    assert Counter(day["kind"] for day in days.values()) == {
        "home": 46,
        "leave": 10,
        "sick": 2,
        "trip": 14,
        None: 1,
    }
    assert days["2025-03-13"]["kind"] == "home"
    for free in (
        "2025-02-14",
        "2025-03-14",
        "2025-03-18",
        "2025-06-10",
        "2025-06-16",
        "2025-07-16",
        "2025-08-09",
    ):
        assert free not in days, free
    trips = [day for day, found in days.items() if found["kind"] == "trip"]
    assert trips == [
        "2025-03-04", "2025-03-11", "2025-03-25", "2025-04-01", "2025-05-12", "2025-05-13", "2025-05-14",
        "2025-09-15", "2025-09-16", "2025-09-17", "2025-09-18", "2025-10-08", "2025-12-30", "2025-12-31",
    ]  # fmt: skip
    # 9:00 to 18:30 is longer than 8 hours, 10:00 to 12:00 is not.
    assert [days[day]["long"] for day in ("2025-03-04", "2025-04-01", "2025-10-08")] == [True, True, False]
    # In minutes of the day, for the list of trips.
    assert days["2025-10-08"]["hours"] == [10 * 60, 12 * 60]
    assert days["2025-05-13"]["hours"] is None
    assert [day for day, found in days.items() if found["runs_on"]] == ["2025-12-31"]
    # The same trip seen from the next year: 1 January is the full day, 2 January the way home.
    following = days_of(CALENDAR, 2026)
    assert {day: (found["kind"], found["runs_on"]) for day, found in following.items()} == {
        "2026-01-01": ("trip", True),
        "2026-01-02": ("trip", False),
    }


@pytest.mark.parametrize("year", [2025, 2026])
def test_the_calendar_of_a_device_gives_the_same_days(year: int) -> None:
    # What the native app writes for the same invented year (native/Tests/CalendarTests.swift).
    device = Path(__file__).with_name("calendar-2025-device.ics").read_bytes()
    assert days_of(device, year) == days_of(CALENDAR, year)


def test_the_app_marks_whose_answer_counts() -> None:
    # The address stands for the person, everybody else has a number (Calendars.swift of the native app).
    head = "X-WR-CALNAME:ich@opensteuer.invalid"

    def answered(own: str) -> dict[str, dict[str, Any]]:
        event = timed(
            "20250310", "0900", "1800", "Kundentermin", PLACE,
            f"ATTENDEE;PARTSTAT={own}:mailto:ich@opensteuer.invalid",
            "ATTENDEE;PARTSTAT=DECLINED:mailto:0@opensteuer.invalid",
        )  # fmt: skip
        return days_of(calendar(event, head=head))

    assert answered("ACCEPTED")["2025-03-10"]["kind"] == "trip"
    assert answered("TENTATIVE")["2025-03-10"]["kind"] is None
    assert answered("DECLINED") == {}


PLACE = "Industriestraße 5\\, 70565 Stuttgart"


@pytest.mark.parametrize(
    ("event", "kind"),
    [
        (whole("20250310", "20250311", "Mobiles Arbeiten"), "home"),
        (whole("20250310", "20250311", "Büro"), "office"),
        (whole("20250310", "20250311", "Resturlaub"), "leave"),
        (whole("20250310", "20250311", "Krankgemeldet"), "sick"),
        (timed("20250310", "0800", "1700", "Homeoffice"), "home"),
        # Somebody else's leave, a question, a tentative entry or half a day: asked.
        (whole("20250310", "20250311", "Urlaub Tom"), None),
        (whole("20250310", "20250311", "Urlaub?"), None),
        (whole("20250310", "20250311", "Urlaub", "STATUS:TENTATIVE"), None),
        (timed("20250310", "0800", "1100", "Homeoffice"), None),
        (whole("20250310", "20250311", "Projekt Nord"), None),
        (timed("20250310", "0900", "1000", "Müller", PLACE), None),
        (timed("20250310", "0900", "1500", "Einarbeitung"), None),
        (timed("20250310", "0900", "1000", "Kundentermin"), None),
        # Trips need a place, or a word that leaves no doubt.
        (timed("20250310", "0900", "1000", "Kundentermin", PLACE), "trip"),
        (whole("20250310", "20250311", "Dienstreise"), "trip"),
        # At the own place of work, whatever the title says.
        (timed("20250310", "0900", "1000", "Kundentermin", "Beispielweg 1\\, Stuttgart"), "office"),
    ],
)
def test_the_rules(event: str, kind: str | None) -> None:
    assert kinds(event, home=HOME, work=WORK) == {"2025-03-10": kind}


@pytest.mark.parametrize(
    "event",
    [
        whole("20250310", "20250311", "Geburtstag Oma"),
        whole("20250310", "20250311", "Abgesagt: Dienstreise"),
        timed("20250310", "0900", "0930", "Dienstreise buchen"),
        timed("20250310", "0900", "1000", "Urlaub planen"),
        timed("20250310", "0900", "1000", "Kunde Muster anrufen"),
        timed("20250310", "0900", "1000", "Kundentermin", "Microsoft Teams"),
        timed("20250310", "0900", "1000", "Workshop", "Besprechungsraum 2"),
        timed("20250310", "0900", "1000", "Jour fixe"),
        timed("20250310", "0900", "1000", "Paket", "Beispielstr. 2\\, Tübingen"),
        timed("20250310", "1930", "2200", "Kino", "Marktplatz 1"),
        # A Saturday and a holiday (Epiphany).
        whole("20250308", "20250309", "Flohmarkt"),
        whole("20250106", "20250107", "Homeoffice"),
    ],
)
def test_entries_that_say_nothing_about_the_day(event: str) -> None:
    assert kinds(event, home=HOME, work=WORK) == {}


def test_entries_that_contradict_each_other_are_asked() -> None:
    leave, trip = whole("20250310", "20250311", "Urlaub"), whole("20250310", "20250311", "Dienstreise")
    home, office = whole("20250310", "20250311", "Homeoffice"), whole("20250310", "20250311", "Büro")
    unknown = timed("20250310", "0900", "1000", "Müller", PLACE)
    assert kinds(leave, trip) == kinds(home, office) == {"2025-03-10": None}
    assert kinds(leave, home, unknown) == {"2025-03-10": "leave"}
    assert kinds(home, trip) == {"2025-03-10": "trip"}
    # If the open entry turns out not to matter, the day is one at home.
    day = days_of(calendar(home, unknown))["2025-03-10"]
    assert (day["kind"], day["otherwise"]) == (None, "home")


def test_time_zones_and_midnight() -> None:
    data = calendar(
        # 23:30 UTC is half past midnight of the next day in Germany.
        "DTSTART:20250310T233000Z|DTEND:20250311T093000Z|SUMMARY:Montage",
        # 5 pm in New York is 11 pm here in winter; no place in the calendar has to be known for that.
        "DTSTART;TZID=America/New_York:20250120T170000|DURATION:PT5H|SUMMARY:Dienstreise",
        # Outlook writes a whole day as midnight to midnight, and names zones its own way.
        "DTSTART;TZID=W. Europe Standard Time:20250602T000000|"
        "DTEND;TZID=W. Europe Standard Time:20250604T000000|SUMMARY:Urlaub",
        # A night shift outside counts once, on the day with the larger part.
        "DTSTART:20250703T200000|DTEND:20250704T060000|SUMMARY:Baustelle",
        "DTSTART:20250710T150000|DTEND:20250711T010000|SUMMARY:Baustelle",
    )
    days = days_of(data)
    assert {day: (found["kind"], found["long"]) for day, found in days.items()} == {
        "2025-01-21": ("trip", False),
        "2025-03-11": ("trip", True),
        "2025-06-02": ("leave", False),
        "2025-06-03": ("leave", False),
        "2025-07-04": ("trip", True),
        "2025-07-10": ("trip", True),
    }


def test_declined_invitations() -> None:
    def invited(owner: str, other: str) -> str:
        people = (
            f"ATTENDEE;PARTSTAT={owner}:mailto:a@example.org|ATTENDEE;PARTSTAT={other}:mailto:b@example.org"
        )
        return timed("20250310", "0900", "1000", "Kundentermin", PLACE, people)

    def kind(event: str, head: str = "") -> list[str | None]:
        return [day["kind"] for day in days_of(calendar(event, head=head)).values()]

    named = "X-WR-CALNAME:a@example.org"
    assert kind(invited("DECLINED", "ACCEPTED"), named) == []
    assert kind(invited("ACCEPTED", "DECLINED"), named) == ["trip"]
    assert kind(invited("NEEDS-ACTION", "ACCEPTED"), named) == [None]
    # Nobody knows whose answer it is.
    assert kind(invited("DECLINED", "ACCEPTED")) == [None]
    assert kind(invited("DECLINED", "DECLINED")) == []


def archive(files: dict[str, bytes]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as target:
        for name, content in files.items():
            target.writestr(name, content)
    return data.getvalue()


def test_the_archive_of_google() -> None:
    leave, home = (
        calendar(whole(f"202503{n}", f"202503{n + 1}", t)) for n, t in ((10, "Urlaub"), (11, "Homeoffice"))
    )
    days = days_of(archive({"a@example.org.ics": leave, "b.ics": home, "note.txt": b"x"}))
    assert {day: found["kind"] for day, found in days.items()} == {
        "2025-03-10": "leave",
        "2025-03-11": "home",
    }


def ask(client: TestClient, data: bytes, **more: Any) -> Any:
    body = {"year": 2025, "state": "BW", "file": base64.b64encode(data).decode(), **more}
    return client.post("/documents/calendar", json=body)


def test_the_answer_and_the_log(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    answer = ask(client, CALENDAR)
    assert answer.status_code == 200, answer.text
    found = answer.json()
    assert found["unread"] == 0
    assert len(found["days"]) == 73
    assert {"title": "Kundentermin Muster AG", "place": "Industriestraße 5, 70565 Stuttgart"} in found[
        "series"
    ]
    assert "2025-01-06" in found["holidays"]
    # Participants are never part of the answer, and nothing of the calendar is logged.
    assert "bernd" not in answer.text
    for private in ("Kundentermin", "Industriestraße", "bernd"):
        assert private not in caplog.text


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "unsupported_type"),
        (b"%PDF-1.7", "unsupported_type"),
        (b"PK\x03\x04broken", "unsupported_type"),
        (b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\n", "unsupported_type"),
        (archive({"note.txt": b"x"}), "unsupported_type"),
        (calendar(whole("20200310", "20200311", "Urlaub")), "empty_year"),
        # 41 MB of blanks take a few kilobytes when packed.
        (archive({"a.ics": b" " * (41 * 1024 * 1024)}), "too_large"),
        (
            b"BEGIN:VCALENDAR\r\n" + b"BEGIN:VEVENT\r\nEND:VEVENT\r\n" * 30_001 + b"END:VCALENDAR\r\n",
            "too_large",
        ),
    ],
)
def test_files_that_are_refused(client: TestClient, data: bytes, code: str) -> None:
    answer = ask(client, data)
    assert (answer.status_code, answer.json()["detail"]) == (422, code)


def test_requests_that_are_refused(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ask(client, CALENDAR, state="").json()["detail"] == "state_needed"
    assert "1999" in ask(client, CALENDAR, year=1999).text
    assert client.post("/documents/calendar", content=b"no json").json()["detail"] == "unsupported_type"
    monkeypatch.setattr(calendar_import, "MAX_BODY_BYTES", 1000)
    assert ask(client, CALENDAR).json()["detail"] == "too_large"
    monkeypatch.undo()
    # The child process was ended by its limits.
    monkeypatch.setattr(documents, "run_worker", lambda *_: b"")
    assert ask(client, CALENDAR).json()["detail"] == "too_large"


def test_rules_that_repeat_without_end(monkeypatch: pytest.MonkeyPatch) -> None:
    leave = whole("20250310", "20250311", "Urlaub")
    secondly = timed("20250310", "0900", "1000", "Kundentermin", PLACE, "RRULE:FREQ=SECONDLY")
    broken = "DTSTART:nonsense|SUMMARY:Kundentermin"
    unread, events = read_calendar(calendar(leave, secondly, broken), 2025)
    assert (unread, [event["title"] for event in events]) == (2, ["Urlaub"])
    monkeypatch.setattr(calendar_worker, "MAX_OCCURRENCES", 100)
    with pytest.raises(calendar_worker.Refused, match="too_large"):
        read_calendar(calendar(whole("20200101", "20200102", "x", "RRULE:FREQ=DAILY")), 2025)


def test_the_child_process_prints_one_json_object() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "-m", "opensteuer_app.calendar_worker", "2025"],
        input=CALENDAR, capture_output=True, check=True,
    )  # fmt: skip
    assert json.loads(done.stdout)["code"] is None
    assert done.stderr == b""


def test_long_and_strange_texts() -> None:
    _, events = read_calendar(
        calendar(whole("20250310", "20250311", "Urlaub\u202e\u0007" + "x" * 5000)), 2025
    )
    assert len(events[0]["title"]) == calendar_worker.MAX_TEXT
    assert events[0]["title"].isprintable()
