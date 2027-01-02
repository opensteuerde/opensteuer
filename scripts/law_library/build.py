"""Makes the law library of the assistant from the loaded sources (docs/app/e10-law-library.md).

Usage: uv run python scripts/law_library/build.py [--check]

Writes pakete/app/src/opensteuer_app/law/library.json.gz and sources.tsv beside this file: address, day it was
read, checksum and tax years of every text. `--check` only says whether the sources still give the same file.

For every section and year the text comes from an edition made for that year. Where no source proves the
wording for a year, the year is left out, and the program then says so instead of showing another text.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any

from fetch import HERE, appendix_pages, decision_pages, handbook_pages, kept, read, sources
from opensteuer_app.library import index_of
from parse import (
    Block,
    Line,
    appendix_page,
    clean,
    dropped,
    handbook_page,
    headnotes,
    same,
    sections_of,
    statute,
)

TARGET = HERE.parent.parent.joinpath("pakete", "app", "src", "opensteuer_app", "law", "library.json.gz")
LEDGER = HERE.joinpath("sources.tsv")
FORMAT = 1

# In guidelines, notes and letters an amount or a rate can be out of date, and the editors then say so in a
# footnote, or the text tells several years apart. Such a passage is left out instead of being shown with a
# wrong value.
FIGURE = re.compile(
    r"\d[\d.,]*\s*(€|EUR\b|Euro\b|Cent\b|%|Prozent\b|v\. ?H\.)|\b(ein|zwei|drei) (Drittel|Viertel)\b"
)
DATE = re.compile(
    # Dates of decisions and letters and places in gazettes are no years a rule is for.
    r"\b\d{1,2}\. ?(\d{1,2}\.|[A-Z][a-zä]+) ?(19|20)\d\d\b"
    r"|(BStBl|BGBl\.?)( I+)?(,? ?(19|20)\d\d)?( I+)?( Nr\. ?\d+)?( S\. ?\d+)?"
    r"|(EStR|LStR|EStH|LStH|EStG|SolzG|EStDV|LStDV|AO|WoPG)( (19|20)\d\d)"
)
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
CUT = "[…]"
MONTHS = [
    *("Januar", "Februar", "März", "April", "Mai", "Juni"),
    *("Juli", "August", "September", "Oktober", "November", "Dezember"),
]


def written(lines: list[Line]) -> list[str]:
    """Tabs for the level, "# " before a heading."""
    return [("# " if line.level < 0 else "\t" * line.level) + str(line) for line in lines]


def ranges(places: list[int]) -> list[int]:
    """Start and end of each run: 3, 4, 5, 9 becomes 3, 6, 9, 10."""
    found: list[int] = []
    for place in places:
        if found and found[-1] == place:
            found[-1] += 1
        else:
            found += [place, place + 1]
    return found


def without_old_figures(lines: list[Line], year: int, *, written_before: bool = False) -> list[Line]:
    """Takes out paragraphs whose amounts may belong to another year, and marks the cut.

    The editors revise guidelines and notes for each year. A letter stays as it was written, so of one that is
    older than the year no amount is kept at all; the amounts stand in the law.
    """

    def doubtful(part: list[Line]) -> bool:
        text = "\n".join(str(line) for line in part)
        if not FIGURE.search(text):
            return False
        if written_before:
            return True
        others = {found for found in YEAR.findall(DATE.sub("", text)) if int(found) != year}
        return bool(others) or any(line.notes for line in part)

    # A paragraph and the list below it belong together.
    groups: list[list[Line]] = []
    for line in lines:
        if line.level > 0 and groups and groups[-1][0].level == 0:
            groups[-1].append(line)
        else:
            groups.append([line])
    kept_lines: list[Line] = []
    section: list[list[Line]] = []

    def close() -> None:
        # Below one heading the figures are used together, so one doubtful part takes the others with figures
        # along.
        doubt = any(doubtful(group) for group in section)
        for group in section:
            if doubt and FIGURE.search("\n".join(str(line) for line in group)):
                if not kept_lines or kept_lines[-1].text != CUT:
                    kept_lines.append(Line(0, "", CUT))
                continue
            for line in group:
                kept_lines.append(Line(line.level, line.label, line.text))
                kept_lines.extend(Line(line.level, "Fußnote:", note) for note in line.notes)
        section.clear()

    for group in groups:
        if group[0].level < 0:
            close()
            kept_lines.append(Line(-1, "", group[0].text))
            continue
        section.append(group)
    close()
    return kept_lines


SENTENCE = re.compile("(?<=.)(?=[⁰¹²³⁴⁵⁶⁷⁸⁹])(?<![⁰¹²³⁴⁵⁶⁷⁸⁹])")
SPELLINGS = {"abs": "absatz", "nr": "nummer", "buchst": "buchstabe", "prozent": "%", "euro": "€", "eur": "€"}


def tokens(text: str) -> list[str]:
    """The words without the differences of typesetting."""
    text = re.sub(r"(?<=\d)[. ](?=\d{3}\b)", "", re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹_]+", "", text.lower()))
    return [SPELLINGS.get(word, word) for word in re.findall(r"\w+|[%€§]", text)]


def agreed(old: list[Line], new: list[Line]) -> list[Line]:
    """The sentences both wordings have, with the sign of a cut wherever one of them says something else.

    The text in force at the end of a year already holds changes that count only from the next year on
    (§ 52 EStG), and the edition from the beginning of the year lacks those that count back. Which of the two
    a changed sentence is, no source says in a form a program could read, so it is left out.
    """
    old, new = ([line for line in lines if not dropped(line)] for lines in (old, new))

    # The handbook draws some numbers with its style sheet, and a page without the right class has "1." for
    # "6a." or "aaa)". Only these are put right: another printed number is a change of the law like any other.
    labels: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for line in new:
        labels[tuple(tokens(line.text))].add(line.label)

    def numbered(line: Line) -> Line:
        known = labels.get(tuple(tokens(line.text)), set())
        label = next(iter(known)) if len(known) == 1 else ""
        drawn = re.fullmatch(r"\d+\.", line.label) and re.fullmatch(r"\d+[a-z]+\.|[a-z]+\)", label)
        return replace(line, label=label) if drawn else line

    old = [numbered(line) for line in old]

    def words(lines: list[Line]) -> Counter[str]:
        return Counter(token for line in lines for token in tokens(str(line)))

    def tables(lines: list[Line]) -> list[Line]:
        return [line for line in lines if "|" in line.text]

    def figures(lines: list[Line]) -> set[str]:
        return {token for line in lines for token in tokens(str(line)) if token.isdigit()}

    # The same table can be set in one or in two columns, and with other hyphens.
    if words(old) == words(new):
        return old
    printed = ["".join(tokens(str(line))) for line in tables(new)]
    same_tables = figures(tables(old)) == figures(tables(new)) and all(
        any("".join(tokens(str(line))) in row for row in printed) for line in tables(old)
    )
    pieces: list[tuple[Line, str, int, int]] = []
    before: list[str] = []
    for line in old:
        for place, text in enumerate(SENTENCE.split(line.text)):
            start = len(before)
            if not (same_tables and "|" in line.text):
                before += tokens(f"{line.label} {text}" if place == 0 else text)
            pieces.append((line, text, start, len(before)))
    after = [token for line in new if not (same_tables and "|" in line.text) for token in tokens(str(line))]
    gone: set[int] = set()
    added: set[int] = set()
    for kind, a, b, c, d in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if kind != "equal" and sorted(before[a:b]) != sorted(after[c:d]):
            gone |= set(range(a, b))
            if kind != "delete":
                added.add(a)
    found: list[Line] = []
    origin: Line | None = None
    for line, text, start, end in pieces:
        changed = not gone.isdisjoint(range(start, end)) or not added.isdisjoint(range(start + 1, end))
        # What was put in between two sentences is marked in front of the second one.
        text = CUT if changed else f"{CUT} {text}" if start in added and start < end else text
        if line is not origin:
            found.append(Line(line.level, line.label, text))
        elif not (text.startswith(CUT) and found[-1].text.endswith(CUT)):
            found[-1].text = f"{found[-1].text.rstrip()} {text}"
        elif text != CUT:
            found[-1].text += text.removeprefix(CUT)
        origin = line
    if len(before) in added and not found[-1].text.endswith(CUT):
        found[-1].text += f" {CUT}"
    return found


def slug(text: str) -> str:
    text = text.lower()
    for letter, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(letter, plain)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


class Library:
    def __init__(self) -> None:
        # Document -> year -> text. A later source for the same year replaces an earlier one.
        self.heads: dict[str, dict[str, str]] = {}
        self.texts: dict[str, dict[int, tuple[list[Line], str, str]]] = defaultdict(dict)
        self.used: dict[str, set[int]] = defaultdict(set)
        # Sections of which the sources show two wordings within one year.
        self.changed: set[tuple[str, int]] = set()

    def add(
        self, head: dict[str, str], year: int, lines: list[Line], url: str, as_of: str, source: str = ""
    ) -> None:
        name = slug(f"{head['law']} {head['number']}")
        if head["kind"] in ("letter", "decision"):
            name = slug(f"{'bmf' if head['kind'] == 'letter' else 'bfh'} {head['number']}")
        # The newest heading stays.
        self.heads[name] = head
        self.texts[name][year] = (lines, url, as_of)
        self.used[source or url].add(year)

    def documents(self) -> Iterator[dict[str, Any]]:
        for name, head in self.heads.items():
            versions: list[dict[str, Any]] = []
            known: dict[str, dict[str, Any]] = {}
            # Most lines are the same in every version and are kept once.
            places: dict[str, int] = {}
            for year, (lines, url, as_of) in sorted(self.texts[name].items(), reverse=True):
                if not any(line.text != CUT and line.level >= 0 for line in lines):
                    continue
                # Same words in several years are kept once, with the newest spelling; each year keeps its own
                # page.
                key = f"{same(lines)}{'+' * ((name, year) in self.changed)}"
                version = known.get(key)
                if version is None:
                    version = {
                        "years": {},
                        "text": ranges([places.setdefault(line, len(places)) for line in written(lines)]),
                    }
                    if (name, year) in self.changed:
                        version["changed"] = 1
                    known[key] = version
                    versions.append(version)
                version["years"][str(year)] = [url, as_of]
            if versions:
                yield {"id": name, **head, "lines": list(places), "versions": versions}


def day_read(url: str) -> str:
    return datetime.fromtimestamp(kept(url).stat().st_mtime, UTC).date().isoformat()


def number_of(label: str) -> str:
    return re.sub(r"^§§? ?", "", clean(label))


def box_head(block: Block, book: dict[str, Any], section: str) -> dict[str, str] | None:
    if block.kind == "law":
        found = re.match(r"§ ?(\d+[a-z]*)\s*(.*)", block.title)
        if not found or block.label.split(" ")[0] not in ("EStDV", "LStDV"):
            return None
        return {"kind": "law", "law": block.label.split(" ")[0], "number": found[1], "title": found[2]}
    law = book["guideline"] if block.kind == "guideline" else book["hint"]
    number = re.sub(r"^(R|H|AEAO)\s*", "", block.label).strip()
    return {"kind": "guideline", "law": law, "number": number, "title": block.title, "of": section}


def add_handbooks(library: Library, listed: dict[str, Any]) -> None:
    for book in listed["handbooks"]:
        for year in book["years"]:
            for section, url in handbook_pages(book, year).items():
                number, title, blocks = handbook_page(read(url).decode())
                as_of = f"{year}-12-31"
                for block in blocks:
                    if book.get("only_guidance" if block.kind == "law" else "only_law") or not block.lines:
                        continue
                    if (
                        block.kind != "law"
                        and book["law"] == "EStG"
                        and section in listed["without_guidance"]
                    ):
                        continue
                    if block is blocks[0]:
                        head = {
                            "kind": "law",
                            "law": book["law"],
                            "number": number_of(number) or section,
                            "title": title,
                        }
                    else:
                        found = box_head(block, book, section)
                        if not found:
                            continue
                        head = found
                    lines = block.lines if head["kind"] == "law" else without_old_figures(block.lines, year)
                    library.add(head, year, lines, url, as_of)


def add_appendices(library: Library, listed: dict[str, Any]) -> None:
    for kind, name, year, url in appendix_pages(listed):
        page = appendix_page(read(url).decode())
        as_of = f"{year}-12-31"
        if kind == "laws":
            for number, title, lines in sections_of(page.lines):
                library.add(
                    {"kind": "law", "law": name, "number": number, "title": title}, year, lines, url, as_of
                )
            continue
        older = max(page.written, default=0) < year
        lines = without_old_figures(page.lines, year, written_before=older)
        # Two letters under one heading, such as the lump sums of a year in two steps, are two documents.
        number = f"{name} {page.origin.rsplit('.', 1)[-1]}" if name in ("umzug", "dienstrad") else name
        head = {
            "kind": "letter",
            "law": page.origin or "BMF-Schreiben",
            "number": number,
            "title": page.title,
        }
        library.add(head, year, lines, url, as_of)


def add_statutes(library: Library, listed: dict[str, Any]) -> None:
    """The text in force when it was read. It counts for the year of that day and confirms the handbook of
    that year."""
    base = listed["statutes"]["base"]
    for entry in listed["statutes"]["laws"]:
        url = f"{base}{entry['path']}/xml.zip"
        with zipfile.ZipFile(io.BytesIO(read(url))) as archive:
            name = next(name for name in archive.namelist() if name.endswith(".xml"))
            found = statute(archive.read(name))
        # A snapshot from New Year's Day, built the evening before, is the text of the old year.
        as_of = f"{found.built[:4]}-{found.built[4:6]}-{found.built[6:8]}"
        wanted = entry.get("sections")
        if wanted == "of the handbook":
            wanted = next(book["sections"] for book in listed["handbooks"] if book["law"] == entry["law"])
        year = listed["statutes"]["year"]
        changed = max(
            (int(y) for text in found.status for y in re.findall(r"v\. \d+\.\d+\.(\d{4})", text)), default=0
        )
        years = [y for y in range(listed["first_year"], year + 1) if y > changed or y == year]
        for norm in found.norms:
            number = number_of(norm.number)
            if not re.fullmatch(r"\d+[a-z]*", number) or not norm.lines:
                continue
            if wanted and number not in wanted:
                continue
            page = f"{base}{entry['path']}/__{number}.html"
            head = {"kind": "law", "law": entry["law"], "number": number, "title": norm.title}
            document = slug(f"{entry['law']} {number}")
            for y in years:
                if y not in library.texts[document]:
                    library.add(head, y, norm.lines, page, as_of if y == year else f"{y}-12-31", url)
            # The edition of this year, or of the last one if the law has changed since.
            edition = library.texts[document].get(year)
            if edition is None or edition[1] == page:
                edition = next(
                    (
                        library.texts[document][y]
                        for y in range(year - 1, 0, -1)
                        if y in library.texts[document]
                    ),
                    None,
                )
            if changed < year or edition is None or edition[1] == page:
                library.add(head, year, norm.lines, page, as_of, url)
                continue
            lines = agreed(edition[0], norm.lines)
            library.add(head, year, lines, page, as_of, url)
            if any(CUT in line.text for line in lines):
                library.changed.add((document, year))


def add_decisions(library: Library, listed: dict[str, Any]) -> None:
    for number, url in decision_pages(listed).items():
        head, subject, notes = headnotes(read(url).decode())
        if number not in head:
            raise ValueError(f"{url} is {head}, not {number}")
        address = url.removesuffix("index.html")
        found = re.match(r"(Urteil|Beschluss|Zwischenurteil) vom (\d+)\. ([A-Zä-ü][a-zä-ü]+) (\d{4})", head)
        if not found:
            raise ValueError(f"{url} has no date: {head}")
        day = f"{found[4]}-{MONTHS.index(found[3]) + 1:02d}-{int(found[2]):02d}"
        lines = [Line(0, "", note) for note in notes]
        for year in range(listed["first_year"], listed["statutes"]["year"] + 1):
            kept_lines = without_old_figures(lines, year, written_before=True)
            library.add(
                {"kind": "decision", "law": "BFH", "number": number, "title": subject, "head": head},
                year,
                kept_lines,
                address,
                day,
                url,
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="compare with the file in the repository, write nothing"
    )
    check = parser.parse_args().check
    listed = sources()
    library = Library()
    add_handbooks(library, listed)
    add_appendices(library, listed)
    add_statutes(library, listed)
    add_decisions(library, listed)
    documents = list(library.documents())
    content = {
        "format": FORMAT,
        "years": list(range(listed["first_year"], listed["statutes"]["year"] + 1)),
        "documents": documents,
        "index": index_of(documents),
    }
    packed = gzip.compress(
        json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0
    )
    ledger = "address\tread\tsha256\tyears\n" + "".join(
        "\t".join(
            (url, day_read(url), hashlib.sha256(read(url)).hexdigest(), ",".join(map(str, sorted(years))))
        )
        + "\n"
        for url, years in sorted(library.used.items())
    )
    for name, year in sorted(library.changed):
        print(f"{name}: changed in {year}, in part without text")
    print(f"{len(documents)} documents, {len(packed):,} bytes")
    if check:
        return 0 if TARGET.is_file() and TARGET.read_bytes() == packed else 1
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_bytes(packed)
    LEDGER.write_text(ledger, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
