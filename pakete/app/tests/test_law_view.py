"""The law behind an answer: its words with the exact place, and only the address where the year has none."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from opensteuer_app.assist import law
from opensteuer_app.assist.amounts import Evidence
from opensteuer_app.assist.knowledge import index_of
from opensteuer_app.assist.providers import ToolCall
from opensteuer_app.assist.settings import Access
from opensteuer_app.assist.tools import FITS, NO_LAW, Toolbox


def _tell(monkeypatch: pytest.MonkeyPatch, found: Any) -> None:
    monkeypatch.setattr(law, "library", SimpleNamespace(cited=lambda _citation, _year: found))


def test_without_the_file_the_official_page_remains(monkeypatch: pytest.MonkeyPatch) -> None:
    _tell(monkeypatch, None)
    view = law.law_view("§ 35a Abs. 2 EStG", 2025)
    assert view["text"] is None
    assert view["url"] == "https://www.gesetze-im-internet.de/estg/__35a.html"


def test_a_quote_names_its_exact_place() -> None:
    view = law.law_view("§ 35a Abs. 2 EStG", 2025)
    assert view["citation"].startswith("§ 35a Abs. 2")
    assert view["text"] and "haushaltsnahe" in view["text"]


def test_wording_that_is_not_proven_for_the_year_is_not_shown() -> None:
    view = law.law_view("§ 19 UStG", 2025)
    assert view["text"] is None
    assert view["note"]


def _search(query: str, year: int = 2025) -> tuple[str, Toolbox]:
    toolbox = Toolbox(index_of(year), None, Access(), Evidence(), year)
    text, _ = toolbox.run(ToolCall("1", "search_law", f'{{"query": "{query}"}}'))
    return text, toolbox


def test_the_model_gets_several_passages_with_their_place_and_is_told_to_check_them() -> None:
    text, toolbox = _search("Wie lange muss ich Belege aufbewahren?")
    assert text.startswith(FITS)
    assert len(toolbox.passages) > 1
    assert {"law"} == {passage.kind for passage in toolbox.passages}
    assert toolbox.passages[0].citation.startswith("§ 147 Abs. 3")  # type: ignore[union-attr]
    assert all(p.url and p.url.startswith("https://") for p in toolbox.passages)


def test_a_question_without_any_match_says_so() -> None:
    assert _search("Xylophon")[0] == NO_LAW
