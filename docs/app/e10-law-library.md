# E10: The law library

The official texts behind the answers, on the device. The assistant searches them for a question in everyday words and quotes
them word for word with section and link. No server, no vector database, no question leaves the device for it.

The library only quotes. Results come from `steuerkern` and the rule files alone; a test makes sure that nothing but the
routes and the assistant imports `opensteuer_app/library.py`.

## Interface

`opensteuer_app/library.py`:

| Call | Gives |
|---|---|
| `search(query, year, limit=5)` | The passages that fit, best first |
| `section(law, paragraph, year)` | One section, narrowed by "Abs." and "Nr." |
| `cited(citation, year)` | The same for a citation such as "§ 35a Abs. 3 EStG" |
| `GET /law/search?q=&year=&limit=`, `GET /law/section?citation=&year=` | The same for the page (`/api` in front) |

None of them raises. A `Section` has the text, a short `excerpt` with its own `excerpt_citation`, the official address
(`url`), the day of the version (`as_of`) and a `note` for the reader. `text` and `excerpt` are verbatim; "[…]" marks every
cut. No model may change them.

`same_year` is false when no source proves the wording for the asked year. Then `text` and `excerpt` are empty, and only
heading, link and note may be shown.

## Sources

Only official works, which are free of copyright (§ 5 UrhG). No text of a publisher. The list with all addresses, days,
checksums and tax years is `scripts/law_library/sources.tsv`.

| Source | What | Terms, read on 01.01.2027 |
|---|---|---|
| gesetze-im-internet.de (Federal Ministry of Justice) | EStG, EStDV, AO, SolzG, LStDV, BKGG, BRKG, UStG, 5. VermBG, WoPG, SvEV as XML | The page offers the XML for further use |
| esth, lsth, ao, usth.bundesfinanzministerium.de | The official handbooks: the law of each tax year, guidelines, notes, letters of the ministry | Asks to name the ministry as the source and not to show the pages in frames |
| bundesfinanzhof.de | Headnotes of 19 decisions | Decisions are free as official works; `robots.txt` asks for a minute between two requests, which the import keeps |

Not used: rechtsprechung-im-internet.de, because its `robots.txt` shuts out all programs. The address list of that site was
loaded once before this was read, and was deleted. The UStG handbook for 2025 is not public yet.

## Which wording counts for a year

- **2023 to 2025:** the income tax handbook of the year. Its preface says that it holds the law for that tax year.
- **2026:** the wage tax handbook 2026 shows the law at the start of the year, gesetze-im-internet.de at the end. The second
  already contains changes that count only from 2027 on (§ 52 EStG). A sentence that is the same in both is shown. A sentence
  that differs is replaced by "[…]", and the note says that two official versions differ there. Where only the number differs,
  because the page of the handbook draws "6a." as "1.", the number of gesetze-im-internet.de counts.
- **A law without a yearly edition** counts for earlier years only if it has not been changed since.
- **Otherwise** the year has no text. Example: § 19 UStG for 2025.

Old amounts: in guidelines and notes, a passage with an amount is cut if it also names another year or has a footnote of the
editors. Letters older than the year and decisions show no amounts at all. So an amount never looks like that of another year.
This goes by patterns; an amount that a guideline carries on without naming its year is not recognised.

Left out for size: guidelines and notes on sections for companies, farms and balance sheets (`without_guidance` in
`sources.yaml`). The sections themselves are there.

## Search

The file holds a ready index: 12,838 passages with word stems and parts of compounds. At a question:

1. A table of everyday words (`law/everyday-words.yaml`) names sections: "Putzfrau" leads to § 35a EStG.
2. Every word is looked up as a stem, as parts of a compound, and with a similar spelling if it is unknown.
3. BM25 ranks the passages. The law comes before guidelines, letters and decisions.

SQLite with FTS5 is there in Pyodide as well (tested). The own index was taken because the table, the parts of compounds and the
typos have to be weighed against each other for each word, and because a server may have an SQLite without FTS5. The two were
not compared in size or quality. All numbers are integers, as floats are banned in this package.

### How good it is

`uv run python scripts/law_library/measure.py` (`--without-table`, `--misses`), questions in
`pakete/app/tests/law_questions.yaml`. Share of questions whose section is the first hit, or among the first three:

| Questions | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|
| 73 for which the table was written | 97, 100 % | 97, 100 % | 97, 100 % | 97, 100 % |
| 32 written before the first measurement, never used for tuning | 62, 78 % | 65, 78 % | 68, 78 % | 68, 78 % |
| The 73 without the table | 23, 42 % | 23, 41 % | 20, 39 % | 26, 38 % |
| The 32 without the table | 6, 15 % | 9, 18 % | 12, 21 % | 12, 25 % |

The second row is the honest one for new questions. The table does most of the work, so new everyday words belong there. A
section that is found without a text for the year counts as found. For a question about something else the search still
returns passages with a word in common; the assistant has to judge whether they fit.

## Size and loading

`library.json.gz` has 2.6 MB. It is read at the first question. In the browser edition it is `reading-<hash>/law.zip`: loaded
with the first question to the assistant or to `/law/`, kept on the device, and not loaded again when only the program
changes. Without a network and without the file the assistant answers without quotes, and `/law/` answers 503.

Measured in headless Chromium on the development machine, files from the same machine (`web/e2e-browser/law.spec.ts`): the
first request 482 ms with loading and unpacking, the next one 47 ms. Not measured on a phone.

## Making it again

```
uv run python scripts/law_library/fetch.py          # only what is missing; --again loads everything
uv run python scripts/law_library/build.py          # writes the file and sources.tsv
uv run python scripts/law_library/build.py --check  # does the repository have what the sources give?
```

The pages are kept in `~/.cache/opensteuer-law`, one request a second, one a minute for the court. Once a year: add the new
handbooks and the year to `sources.yaml`, and the year to the tests. A decision whose file number is not the listed one stops
the build.

## Not part of the signed rule updates

A rule package ([e5b](e5b-rule-updates.md)) takes only the rule files, and its content is stored with the data of the person.
The library would add 2.6 MB to each package and to every save in the browser. It therefore comes with a new version of the
program. To deliver it separately, it would need an entry of its own in the signed list, with hash and size, and a place of
its own on the device; `library.py` would only have to look there first.
