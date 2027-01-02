"""The law library: the right wording for the year, verbatim quotes, and a search for everyday words."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opensteuer_app import library

HERE = Path(__file__).resolve().parent
QUESTIONS = yaml.safe_load(HERE.joinpath("law_questions.yaml").read_text(encoding="utf-8"))
YEARS = (2023, 2024, 2025, 2026)
SOURCES = (
    "https://www.gesetze-im-internet.de/",
    "https://esth.bundesfinanzministerium.de/",
    "https://lsth.bundesfinanzministerium.de/",
    "https://ao.bundesfinanzministerium.de/",
    "https://usth.bundesfinanzministerium.de/",
    "https://www.bundesfinanzhof.de/",
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(library.create_router())
    with TestClient(app) as opened:
        yield opened


def _text(law: str, paragraph: str, year: int) -> str:
    found = library.section(law, paragraph, year)
    assert found is not None
    return found.text


@pytest.mark.parametrize(
    ("year", "amount"), [(2023, "10 908"), (2024, "11 784"), (2025, "12 096"), (2026, "12 348")]
)
def test_the_basic_allowance_stands_in_the_wording_of_its_own_year(year: int, amount: str) -> None:
    text = re.sub(r"(?<=\d)[. ](?=\d{3})", " ", _text("EStG", "§ 32a Abs. 1", year))
    assert amount in text
    for other in {"10 908", "11 784", "12 096", "12 348"} - {amount}:
        assert other not in text


def test_a_year_without_a_proven_wording_gets_the_link_and_no_word_of_another_year() -> None:
    found = library.section("UStG", "§ 19", 2025)
    assert found is not None
    assert not found.same_year
    assert (found.text, found.excerpt) == ("", "")
    assert "2025" in found.note
    assert found.url.startswith(SOURCES)
    assert library.section("EStG", "§ 9", 2031) is not None
    assert not library.section("EStG", "§ 9", 2031).same_year  # type: ignore[union-attr]


def test_a_sentence_that_changed_during_the_year_is_left_out_and_the_reader_is_told() -> None:
    found = library.section("EStG", "§ 23 Abs. 1", 2026)
    assert found is not None
    assert found.same_year
    assert library.CUT in found.text
    assert "2026" in found.note
    assert library.section("EStG", "§ 23 Abs. 1", 2025).note == ""  # type: ignore[union-attr]


@pytest.mark.parametrize("year", YEARS)
@pytest.mark.parametrize(
    ("citation", "words"),
    [
        ("§ 4 Abs. 5 Satz 1 Nr. 3 EStG", "Gästehäuser"),
        ("§ 4 Abs. 5 Satz 1 Nr. 6b EStG", "häusliches Arbeitszimmer"),
        ("§ 4 Abs. 5 Satz 1 Nr. 6c EStG", "Tagespauschale"),
        ("§ 4 Abs. 5 Satz 1 Nr. 8a EStG", "Zinsen auf hinterzogene Steuern"),
    ],
)
def test_a_number_with_a_letter_keeps_its_own_words(citation: str, words: str, year: int) -> None:
    """One handbook draws "6c." as "3.", and the words then stood under the wrong number."""
    found = library.cited(citation, year)
    assert found is not None
    assert found.citation == citation
    assert words in found.text


def test_a_decision_shows_no_amounts() -> None:
    loaded = library.loaded()
    assert loaded is not None
    decisions = [number for number, document in enumerate(loaded.documents) if document["kind"] == "decision"]
    assert decisions
    for number in decisions:
        for version in range(len(loaded.documents[number]["versions"])):
            assert not re.search(
                r"\d\s*(€|EUR\b|Euro\b|%|Prozent\b)", "\n".join(loaded.text(number, version))
            )


def test_every_text_names_its_official_source_and_day() -> None:
    loaded = library.loaded()
    assert loaded is not None
    for document in loaded.documents:
        for version in document["versions"]:
            for year, (url, as_of) in version["years"].items():
                assert int(year) in YEARS
                assert url.startswith(SOURCES)
                assert re.fullmatch(r"\d{4}-\d\d-\d\d", as_of)


@pytest.mark.parametrize("year", YEARS)
def test_excerpts_are_verbatim(year: int) -> None:
    for question in QUESTIONS["tuned"]:
        for hit in library.search(question["ask"], year):
            text = " ".join(hit.text.split())
            for piece in hit.excerpt.split(library.CUT):
                assert " ".join(piece.split()) in text
            assert hit.same_year == bool(hit.text)
            assert len(hit.excerpt) < 700


def _share(name: str, year: int, within: int) -> int:
    found = 0
    for question in QUESTIONS[name]:
        hits = library.search(question["ask"], year, within)
        found += any(library.covers(hit, citation) for hit in hits for citation in question["law"])
    return 100 * found // len(QUESTIONS[name])


@pytest.mark.parametrize("year", YEARS)
def test_everyday_questions_find_their_section(year: int) -> None:
    assert len(QUESTIONS["tuned"]) >= 60
    assert _share("tuned", year, 1) >= 95
    assert _share("tuned", year, 3) >= 98
    # Questions nobody prepared for. The bar is what was measured first, a little below.
    assert _share("unseen", year, 1) >= 60
    assert _share("unseen", year, 3) >= 75


def test_a_named_section_is_the_first_hit() -> None:
    first = library.search("Was steht in § 35a Abs. 3 EStG?", 2025)[0]
    assert (first.law, first.paragraph, first.kind) == ("EStG", "35a Abs. 3", "law")
    assert first.excerpt_citation.startswith("§ 35a Abs. 3")


@pytest.mark.parametrize("question", ["", "?", "und oder", "§", "§ 999 EStG", "xqzvw", "a" * 500, "🙂"])
def test_nothing_to_find_is_no_error(question: str) -> None:
    assert isinstance(library.search(question, 2025), list)
    assert library.cited("§ 999 EStG", 2025) is None


def test_without_the_file_nothing_is_found_until_it_arrives(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    arrived = library._FILE
    monkeypatch.setattr(library, "_kept", None)
    monkeypatch.setattr(library, "_FILE", tmp_path.joinpath("library.json.gz"))
    assert library.search("Pendlerpauschale", 2025) == []
    assert library.section("EStG", "§ 9", 2025) is None
    monkeypatch.setattr(library, "_FILE", arrived)
    assert library.search("Pendlerpauschale", 2025)


def test_the_page_can_ask_for_a_section_and_search(client: TestClient) -> None:
    found = client.get("/law/section", params={"citation": "§ 35a Abs. 2 EStG", "year": 2025})
    assert found.status_code == 200
    assert found.json()["same_year"] is True
    assert client.get("/law/section", params={"citation": "§ 999 EStG", "year": 2025}).status_code == 404
    hits = client.get("/law/search", params={"q": "Putzfrau", "year": 2025}).json()
    assert hits[0]["citation"].startswith("§ 35a")


def test_no_calculation_uses_the_library() -> None:
    app = HERE.parent.joinpath("src", "opensteuer_app")
    core = HERE.parents[1].joinpath("steuerkern", "src")
    users = set()
    for path in (*app.rglob("*.py"), *core.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = (
                [alias.name for alias in node.names] if isinstance(node, ast.Import | ast.ImportFrom) else []
            )
            module = (node.module or "") if isinstance(node, ast.ImportFrom) else ""
            if (
                "library" in names
                or module.endswith("opensteuer_app.library")
                or "opensteuer_app.library" in names
            ):
                users.add(path.relative_to(path.parents[1]).as_posix() if path.parent != app else path.name)
    # Only the routes, and the assistant, which quotes.
    assert {user for user in users if not user.startswith("assist/") and "/assist/" not in user} == {"api.py"}


def test_the_file_stays_small_enough_for_a_phone() -> None:
    assert library._FILE.stat().st_size < 3_000_000
