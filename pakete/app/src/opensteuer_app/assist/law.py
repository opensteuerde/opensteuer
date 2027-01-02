"""The law behind an answer: the paragraph of a checked one with its words, and passages a model may use
(docs/app/e10-law-library.md). The plain answer stands on its own without them."""

from __future__ import annotations

from typing import TypedDict

from opensteuer_app import library
from opensteuer_app.assist.guides import source_url
from opensteuer_app.assist.knowledge import Passage

__all__ = ["LawView", "law_passages", "law_view"]

# The right section is among the first three for about four of five questions, the first one alone for two.
MAX_FOUND = 4
# A whole paragraph up to this length, otherwise the sentences that fit.
MAX_CHARS = 1100


class LawView(TypedDict):
    citation: str
    url: str | None
    # Heading and words of the paragraph; None where they are not on the device.
    title: str | None
    text: str | None
    # Why the words are missing, for example another wording in that year.
    note: str | None


def law_view(citation: str, year: int, url: str | None = None) -> LawView:
    section = library.cited(citation, year)
    if section is None:
        return {
            "citation": citation,
            "url": url or source_url(citation),
            "title": None,
            "text": None,
            "note": None,
        }
    return {
        "citation": section.excerpt_citation if section.excerpt else citation,
        "url": section.url,
        "title": section.title,
        "text": (section.excerpt or section.text) or None,
        "note": section.note or None,
    }


def law_passages(query: str, year: int) -> list[Passage]:
    """Official texts with words of the question. Whether one of them answers it, the model has to judge."""
    found = []
    for section in library.search(query, year, MAX_FOUND):
        whole = section.text and len(section.text) <= MAX_CHARS
        citation = section.citation if whole else section.excerpt_citation
        words = section.text if whole else section.excerpt
        title = f"Amtlicher Text, {section.citation}{f': {section.title}' if section.title else ''}"
        body = "\n".join(part for part in (words, section.note) if part)
        found.append(Passage("law", section.id, title, body, citation, section.url))
    return found
