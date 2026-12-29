# E4d: business trips one by one

The yearly questions about trips (travel days by kind, meals by day, kilometres, costs) are the figures of the form.
Hardly anybody has them. Here a person tells the trips as they were, and the program works out the figures.

## Two ways, one set of answers

The first screen of the step `travel` offers: **Tage antippen**, **Aus dem Kalender holen** (the same list, filled from a
calendar) or **Ich weiß die Zahlen schon** (the yearly questions as before). Both ways fill the same facts `src.{source}.travel_*` and `trip_abroad_*`, so the engine, the form lines and the
explanations know nothing about trips, and equal trips give equal figures.

A **book** per employer or business (`trip_book.py`, table `trip_book`) holds the way, the trips and the values it
wrote last (`written`).

- Every change of a trip works out all facts again and writes the ones that differ. Facts stay append-only.
- To the list: if there are answers the book did not write, the server refuses with `existing_needed` until the person
  agrees (`replace`). The old answers are kept in `before`; as long as the list is empty, going back restores them.
- To the totals: the figures stay as they are and can be changed by hand. The trips are kept, but no longer write.
- Answers changed elsewhere (calendar, form page) are noticed by comparing with `written`; the list then says so and
  offers to take the figures from the trips again. Nothing is overwritten silently.
- `travel_driver*` (nights in the vehicle) stays a question of its own, folded below the list.
- The book is part of the case file (`trips`), and so of the backup. It goes with its employer, person or case, and when
  the tile about trips is taken back.

With the way `trips` all yearly questions belong to the step of the list (`plan.ts`), so a link from the result or a
missing answer leads there.

## A trip

`{place, purpose, start, end, hours, night, countries, meals, km, car_needed, tickets, hotel, refund}`, times without a zone.

Three short screens (`TripForm.tsx`):

1. **When** (`TripCalendar.tsx`): tap the first and the last day. Nobody is asked for times, because with a night away the
   days count whatever the hours. For a single day one question is left: more than 8 hours, the way included? "Einzelne Tage"
   takes many days at once; each becomes a trip of its own. Who knows the times can still type them (`hours: exact`), which
   is needed for a night at work, New Year with exact hours, or two short appointments on one day that add up.
2. **Where**: the place, places used before as buttons (their country comes along), Germany or abroad.
3. **What was paid**: five pictures; a field opens below the one that is tapped. Nothing tapped is a finished trip.

`hours` is `exact`, `long` or `short`. Without exact times the server puts stand-ins into `start` and `end`; they are never
shown or printed, and a `short` day never adds up with others. Two trips without times overlap if they share more than a
border day, or a day at the same place.

"Noch einmal" copies everything but the dates and keeps the length, so the days alone finish the copy. `POST …/preview` says
what the trip brings beside the others and stores nothing; the amount stands above the button all the while.

Asked only where it matters: the night (two days below 24 hours), the country, the meals by day, and for employees only
kilometres, meals and money from the employer. A business enters its car with its other costs.

## Rules (`trip_rules.py`)

The amounts come from `regeln/`. Sources read on 22.12.2026: § 9 Abs. 4a EStG at gesetze-im-internet.de and the BMF letter
of 25.11.2020 (IV C 5 - S 2353/19/10011:006), whose margin numbers (Rz.) are given.

| Rule | Source |
|---|---|
| 24 hours away: full allowance. Arrival and departure of a trip with a night: the small one, whatever the hours | Satz 3 Nr. 1, 2; Rz. 48, 49 |
| Without a night: the small one above 8 hours. Over midnight the hours are added up and count for the day with more of them; several absences on a day add up | Satz 3 Nr. 3; Rz. 47 |
| Abroad: the place reached before midnight; on the day of return the last place of work abroad | Satz 5; Rz. 51, 52 |
| Meals the employer paid: 20 / 40 / 40 % of the full allowance of that place, down to zero, for each day | Satz 8; Rz. 75 |
| No allowance after three months at one place; a break of four weeks starts again; only counted from three days a week on | Satz 6, 7; Rz. 53 to 55 |
| A day counts once, for the trip with the higher allowance | Satz 3 ("Kalendertag") |
| Money paid back reduces the sum of all costs, not below zero | § 3 Nr. 16, § 3c EStG |
| Over New Year each day counts in its year, and costs in the year they were paid | § 11 EStG |

**Company car.** Asked once for each employer, early in the topic "Arbeit" (`src.{source}.company_car`,
`docs/engine/e4e-company-car.md`). The form asks only if nobody has answered it yet and the own car is chosen; changing it changes the same
answer; a changed answer recalculates the trips. If there is one, kilometres of the own car do not count, and the form says
so when somebody enters them: using the private car although a free company car was available is generally not reasonable
(BFH, 21.01.2026, VI R 30/24). The person can say that the car was not available for this trip; then they count.

**Three months** are judged by the place as it is written, so the form offers places used before. If somebody was at a
place in January already, the list asks for the trips of the year before; they are entered without costs.

## One sentence

"12. bis 14. März zur Messe in Kassel, 240 km" fills in the form (`web/src/trips/tell.ts`, fixed words, no model). Days, place,
purpose, times, kilometres, hotel and tickets are read; what is not clear stays empty and is asked as before: days that are not
next to each other, a day without a month, "about 120 km", one way only. A place abroad gets its entry of the official list; if
only the country was named and it has several, the form asks. Aloud the form begins with the question for this sentence. The person
sees the filled fields before anything is stored.

## API

Under `/assessments/{id}/trips/{source}`: `GET`, `PUT /way`, `PUT /company-car`, `POST /preview`, `POST`,
`PUT /{trip}`, `DELETE /{trip}`. Every change answers with the list and all facts. Refusals are codes; the words are in
`web/src/trips/texts.ts`. At most 500 trips and 30 places abroad.

## From the calendar

The dialog reads the file, or a calendar of the device in the app, as in [e4c](e4c-calendar-import.md) and lists the
journeys. What the rules take for a trip is chosen, open entries stand below as a proposal, and what is in the list already cannot be chosen again. A calendar
does not know the way there and back, so for days without a night the person says whether they were over 8 hours; appointments
that take longer alone answer it. Without a night away every day becomes a trip. Only the chosen trips are stored.

## The page for the tax office

`/fall/{id}/reisen/{source}` shows all trips with times, days, meals and costs on a sheet that prints in landscape.
