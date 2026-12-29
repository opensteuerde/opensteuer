# E4c: days from a calendar

Days at work, at home and away are hard to remember, but most people have them in a calendar. The person
picks an export, answers what the calendar leaves open and confirms the numbers. Offered on the steps `commute` (below
the days helper of [e4b](e4b-commute-helper.md)) and `travel`; both open the same flow. No new questions, no new engine
rules. Who enters business trips one by one takes them from the calendar there ([e4d](e4d-trips.md)); this flow then
leaves the answers about trips alone.

## Reading the file

`POST /documents/calendar` takes `{year, state, home, work, file}`. `file` is an `.ics` file or the zip archive Google
exports, in base64; `home` and `work` only serve to recognise the own addresses among the places.

- `calendar_worker.py` opens the file in a child process with the limits of `document_worker.py` (1.5 GB, 60 s).
  At most 10 MB as sent, 40 MB unpacked, 50 files, 30,000 events, 40,000 dates within the year. Titles and places are cut
  to 120 printable characters. Rules that repeat hourly or faster are not expanded. An event that cannot be read is
  counted and the number is shown.
- `calendar_days.py` sorts the days, `calendar_import.py` is the route. Nothing is stored or logged. The answer holds
  titles and places for the person to recognise them, never participants; the browser forgets them with the dialog.
- Errors are 422 with one code: `unsupported_type`, `too_slow`, `too_large`, `empty_year`, `state_needed`.
- Times are converted to German time, times without a zone are taken as local. Midnight to midnight is a whole day.
- Cancelled events are left out, declined ones too. Whose answer counts is known if the calendar is named after its
  owner (Google) or if one address is in every invitation (from five on). Otherwise an event somebody declined is asked.

**Libraries:** `icalendar` (BSD-2-Clause) reads the format, `recurring-ical-events` (LGPL-3.0-or-later, may be combined
with AGPL-3.0) works out RRULE, RDATE, EXDATE and RECURRENCE-ID. Both are maintained (releases in December 2026) and
bring `python-dateutil`, `tzdata` and `x-wr-timezone`. Repetitions with exceptions, moved dates and changes of the clock
have too many special cases for own code.

## In the app

The native app ([e6](e6-native-app.md)) can read the calendars of the device, so nobody has to export a file. After a tap on
"Kalender auf diesem Gerät nehmen" the system asks for access, the person picks calendars (none is picked for them unless there
is only one), and the way with a file stays below. If access is refused or there is no calendar, one sentence says so.

`native/App/Features/Calendars.swift` writes the events of the year, with some days on both sides, as an iCalendar file that
goes through the same reading as a picked one: same rules, same questions, same confirmation, also for the list
of trips and the days with a company car. EventKit has worked out repetitions and moved dates by then. The file holds title, place, times, the status and the
answers to an invitation, with numbers in place of names and addresses. Notes are never read. Nothing of it is stored.

## Which day is what

Rules only, no language model. Words are matched as whole words, German and English.

| Proposal | When |
|---|---|
| Leave, ill, at home, at work | The title says only that ("Urlaub", "Krank", "Homeoffice", "Büro") and the entry takes at least 4 hours. At work also: the place is the known address of the employer. |
| Away | "Dienstreise", "Baustelle" and the like with a place or at least 4 hours; "Kunde", "Schulung", "Messe" and the like only with a place. |
| Asked | More words than that ("Urlaub Tom" may be a colleague), tentative or unanswered entries, contradictions (leave and a trip), whole days and appointments with a place that no rule knows, entries of 5 hours and more without a place. |
| Says nothing | Online meetings and calls, meeting rooms, birthdays, doctors, school holidays, evenings, short entries without a place, unknown entries on weekends and holidays. |

Several entries on one day: ill before leave before away before the rest. Leave and illness do not count on weekends
and holidays, nor does a repeated "Homeoffice".

## The flow

One question per screen; steps without anything to ask are left out.

1. File, with short instructions for Google, Apple and Outlook. The state is asked if nobody knows it.
2. A normal day: at work, at home, by weekday, or "Ganz verschieden". This is the answer for the days without an entry.
   With the last choice they count for nothing and their number is shown. Also: which months.
3. The open entries, one answer per title; single days can differ, and one answer can cover all that are left.
4. All months with their numbers. A change applies to all days with this title. Leave and illness missing in the
   calendar are asked here and taken off the days without an entry, in proportion as in `working_days.py`.
5. Several days in a row at one place: nights away or not.
6. Days away without a night: more than 8 hours, or shorter and otherwise at work, at home or neither. More than
   8 hours between the entries are proposed; less proves nothing because the way there is not in the calendar.
7. Abroad or not. 8. Own car and kilometres for one way (not for a business). 9. The numbers.

The map services are asked only after a tap on "Wege ausrechnen lassen", for the places without kilometres and with a
note who receives them. Places that are not found clearly stay empty.

## What is counted (`web/src/flow/calendar.ts`)

Every day has one kind, so no day counts for both the way to work and the home office.

| Fact | Days |
|---|---|
| `commuting_days` | At work, and shorter trips with the rest of the day at work |
| `home_office_days` | At home, and shorter trips with most of the work done at home |
| `travel_days_full` | With nights away: the days between departure and return |
| `travel_days_partial` | With nights away: departure and return. Without: more than 8 hours |
| `travel_car_km` | Kilometres of one way times the ways driven; one journey has two |
| `business_travel`, `travel_abroad` | Yes if there is a trip, or one abroad |

- § 9 Abs. 4a Satz 3 EStG: 24 hours away; arrival and departure with a night away; more than 8 hours without one. A
  single absence over midnight of up to 12 hours is one day, the one with the larger part (Nr. 3). A longer one without a
  night away is asked for each of its days.
- § 4 Abs. 5 Satz 1 Nr. 6c EStG: a day counts as home office if most of the work was done at home and the first place of
  work was not visited; a customer on the same day does no harm. The exception for people without another workplace
  (Satz 2) is not applied; they correct the number in the field. Both provisions read 22.12.2026 at
  gesetze-im-internet.de.
- § 9 Abs. 4a Satz 6 and 7 EStG: more than three months at one place without a break of four weeks gives a warning. The
  time starts with the first week with three days there (BMF 25.11.2020, IV C 5 - S 2353/19/10011:006, Rz. 55). The existing question `travel_three_month_limit_ok` stays to be answered.
- Trips over the turn of the year have no day of departure or return on 1 January or 31 December.
- Days abroad are not part of the numbers for Germany. The person sees them and enters them per country on the step
  `trip_abroad`, because the calendar does not name the country reliably.
- Meals paid by the employer and reimbursements are asked by the existing steps afterwards.
- For a business only the days away and at home are stored. The way to the business and the car have their own questions;
  the number of days is shown.

Everything is stored with the last tap, in one change, with the origin `user`, because the person has seen and confirmed
it. It chooses the tiles for the way to work, home office and trips.

The days with a company car use the same dialog (`onDates`): it asks only what decides whether somebody was at the office
and marks these dates in the calendar of `docs/engine/e4e-company-car.md`.

## Known limits

- Days without an entry are Monday to Saturday; who regularly works on Sundays needs entries for them.
- Two jobs at the same time: the import fills in one of them, and the numbers have to be divided by hand.
- An unknown entry on a weekend or holiday is not asked and counts for nothing.

## Tests

`pakete/app/tests/calendar-2025.ics` is a synthetic year, counted by hand in `test_calendar_import.py` (days) and in
`web/e2e/calendar.spec.ts` (all numbers and 258.00 EUR of travel expenses). `native/Tests/CalendarTests.swift` puts the same
year into the calendar of a simulator and compares what the app writes with `calendar-2025-device.ics`; pytest shows that this file
gives the same days. `web/src/flow/calendar.test.ts` has the
counting rules, `CalendarHelper.test.tsx` the questions and what is sent when.
