# E4b: working out the way to work

The step `commute` asks for the kilometres and the days of the way to work. Two blocks work both out. The
one for the kilometres is open until there is an answer, the one for the days is one line until opened. Every value lands in the normal field; the person confirms it by going on.

## Addresses

- One free text line (at most 200 characters) per person (home) and per source (place of work): column `entity.address`.
  They are no engine facts. `POST /assessments/{id}/changes` takes `addresses: {entity_id: text | null}`, entities return
  `address`.
- Export writes them to `labels.addresses`; import reads them if present. A case for another year takes them over.
- A database of an older version gets the column at the start of the server (`database._add_missing_columns`).
- Sources: typed in here, or printed on the wage tax certificate ([e4a](e4a-certificate-import.md)) and confirmed there. An
  address the case knows is neither offered nor asked again, only shown with "Ändern". In a joint return the home
  of the other person is suggested.
- On the step `route` (several ways to work) the addresses serve the calculation only and are not stored, because the
  other way starts or ends somewhere else.

## Distance

`GET /commute/status` answers `{"distance": true}` if both services are configured. Otherwise the block is not shown.

`POST /commute/distance` takes `{"home", "work", "home_choice"?, "work_choice"?}`:

```json
{"km": 12, "state": "BW",
 "home": {"places": ["Beispielstraße 2, 12345 Musterstadt"], "chosen": 0},
 "work": {"places": ["Beispielweg 1, 12345 Musterstadt"], "chosen": 0}}
```

- Search: Nominatim, Germany only, at most five places. If a postcode was given, only places with it count; the real
  service also returns the same street of a neighbouring district, sometimes first. Entries of the same address within
  about 500 m are one place. A town without a street is not an address.
- `chosen` is null, and so is `km`, if several places remain or none has the given postcode. The person then picks one,
  sent as its index. With `state` (state of the place of work) the days helper knows the public holidays.
- Road: Valhalla, `costing: auto`, `shortest: true`. Kilometres are cut to full ones: the allowance counts "jeden
  vollen Kilometer" (§ 9 Abs. 1 Satz 3 Nr. 4 Satz 3 EStG) of the shortest road.
- Errors have one code as `detail`: `home_not_found`, `work_not_found`, `no_route` (422), `unavailable` (503), `off`
  (404). The manual field stays usable in every case.
- "© OpenStreetMap-Mitwirkende" stands where a result or the places are shown.

### Privacy and use of the services

- Nothing is sent before the tap on "Ausrechnen". The text above it says that both addresses go to OpenStreetMap.
  Picking a place continues the same request. The routing service gets coordinates only.
- The base URLs come from `OPENSTEUER_GEOCODER_URL` and `OPENSTEUER_ROUTER_URL`, never from a request. Redirects are not
  followed. 10 s per network step, 20 s per answer, 1 MB.
- User-Agent `opensteuer`, at most one request a second and service, no autocomplete, up to 200 answers of each service
  kept in memory ([policy](https://operations.osmfoundation.org/policies/nominatim/)).
- Addresses appear neither in logs nor in errors. The loggers of the HTTP client, which write URLs, are limited to
  warnings.

## Days

`POST /commute/days` takes `year`, `state`, `days_per_week` (1 to 6), `home_per_week`, `first_month`, `last_month`,
`vacation`, `sick` and answers `{"workdays": 250, "commuting_days": 129, "home_office_days": 86}`.

- Counted are the days from Monday to Friday (six days a week: to Saturday) without public holidays. With fewer than five
  days a week their share counts, because the weekdays are not asked. Leave and illness are subtracted, the rest is split
  by the days at home per week. A half day is rounded to the home office.
- Leave is pre-filled with six weeks for the chosen week and months (30 days for a full year with five days), marked as a
  suggestion.
- The state is that of the place of work if the distance was worked out, else that of the person, else it is asked.
- "Übernehmen" fills in the days and keeps the days at home. Going on stores `commuting_days` and
  `home_office_days` and chooses the tile "Homeoffice" if there are any. What a day is worth stays in the engine.
- Origin of all these facts is `user`, because the person has seen and confirmed them. `estimate` would mark the whole
  result as provisional ("vorläufig").

### Public holidays

All 16 states as in force since 2023, movable ones from the Easter formula. Deliberately simple:

- Assumption Day (15 August) counts in all of Bavaria, although it is a holiday only in municipalities with more
  Catholics than Protestants (Art. 1 Abs. 1 Nr. 2 FTG); that is most of them, and the error is one day too few.
- Corpus Christi in some municipalities of Saxony and Thuringia and the peace festival in Augsburg do not count.
- 8 May 2025 counts in Berlin (one-off). Easter Sunday and Whit Sunday are never working days here.

## Tests

No test reaches the network: `test_commute.py` replaces the HTTP transport, `web/e2e/commute.spec.ts` uses
`web/e2e/fake-map.mjs`. `test_working_days.py` has the holidays of 2025 and 2026 checked by hand.
