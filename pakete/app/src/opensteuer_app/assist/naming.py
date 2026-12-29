"""Whether a sentence names a question, by the words of the catalogue or by those people use every day
(catalogue/de/everyday-words.yaml)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from steuerkern.yaml_loader import load_file

from opensteuer_app.assist.knowledge import stem, words_of
from opensteuer_app.rule_data import bundled, current, per_data_set

if TYPE_CHECKING:
    from opensteuer_app.assist.told import OpenQuestion

__all__ = [
    "NO_WORDS",
    "Everyday",
    "about",
    "everyday_of",
    "names",
    "says",
    "something_else",
    "stems",
    "stems_of_question",
]

# One way to name a question: the words that have to be said together.
Entry = frozenset[str]


@dataclass(frozen=True)
class Everyday:
    plain: frozenset[Entry] = frozenset()
    doubtful: frozenset[Entry] = frozenset()
    beside: frozenset[str] = frozenset()

    @property
    def naming(self) -> frozenset[Entry]:
        return self.plain | self.doubtful

    @property
    def known(self) -> frozenset[str]:
        """The words that leave no doubt when they stand next to a value."""
        return self.beside.union(*self.plain)


NO_WORDS = Everyday()
_MONTHS = (
    *("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober"),
    *("November", "Dezember"),
)


def stems(text: str) -> frozenset[str]:
    return frozenset(stem(word) for word in words_of(text))


@lru_cache(maxsize=1024)
def stems_of_question(asks: str) -> frozenset[str]:
    """Remembered, because every question is compared with every other one. Never for a sentence."""
    return stems(asks)


@per_data_set
def _words() -> tuple[frozenset[str], dict[str, Everyday]]:
    """(words that name nothing on their own, the words of each catalogue entry)."""
    # A data set published before this file existed uses the words of the program.
    paths = [data.catalogue.joinpath("de", "everyday-words.yaml") for data in (current(), bundled())]
    texts = load_file(next(path for path in paths if path.is_file()))
    return stems(" ".join(texts["vague"])), {
        key: Everyday(
            frozenset(stems(entry) for entry in words.get("plain", ())),
            frozenset(stems(entry) for entry in words.get("doubtful", ())),
            stems(" ".join(words.get("beside", ()))),
        )
        for key, words in texts["questions"].items()
    }


def everyday_of(entry: str) -> Everyday:
    """What people call the question of this catalogue entry."""
    return _words()[1].get(entry, NO_WORDS)


def says(entries: frozenset[Entry], text: str) -> bool:
    """Whether the text has all words of an entry, each alone or at the end of a longer word."""
    here = stems(text) | frozenset(words_of(text))
    return any(
        all(any(said == word or (len(word) >= 4 and said.endswith(word)) for said in here) for word in entry)
        for entry in entries
    )


def names(question: OpenQuestion, others: Sequence[OpenQuestion], sentence: str) -> bool:
    """Whether the sentence has a word that belongs to this question and to no other one on the screen. "Zu
    Hause gearbeitet" says nothing about a room of its own."""
    own = stems_of_question(question.asks).difference(
        _words()[0], *(stems_of_question(other.asks) for other in others)
    )
    here = stems(sentence)
    if any(word == said or (len(word) >= 4 and word in said) for word in own for said in here):
        return True
    return says(question.everyday.naming.difference(*(other.everyday.naming for other in others)), sentence)


def about(words: str, sentence: str) -> bool:
    """Whether the sentence shares a word with the question; long words also in a compound."""
    here, there = stems(sentence), stems(words)
    return any(a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)) for a in here for b in there)


def something_else(sentence: str) -> bool:
    """Whether money is said of a thing that the question does not name: "Die Farbe hat 310 Euro gekostet"."""
    nouns = re.findall(r"(?<=\s)[A-ZÄÖÜ][a-zäöüß]{2,}", sentence)
    return any(noun not in ("Euro", *_MONTHS) for noun in nouns)
