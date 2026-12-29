"""Whether an answer of a small model says only what its sources say.

A model on a phone writes fluent German and still mixes things up: it gives one allowance the amount of
another, drops a "nicht" or turns "je Tag" into "im Monat". `problem` compares a sentence with the sources
and names the first thing that is not there. It cannot prove a sentence right, so it is strict: a good
sentence that fails only costs the wording, because the built-in help is shown instead.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

from opensteuer_app.assist.amounts import _FOUND, _date, _values
from opensteuer_app.assist.knowledge import stem, words_of

__all__ = ["CONDITION", "Grounding", "Source", "sentences"]

_NEGATION = re.compile(
    r"\b(?:nicht|kein(?:e|en|em|er|es)?|nie|niemals|ohne|weder|nichts|niemand|statt|anstatt)\b", re.IGNORECASE
)
# What a rule can do. A word that no source uses is a rule the model made up.
_RULES = {
    "pflicht": r"\bpflicht|verpflicht|\bmuss(?:t)?\b|\bmüss",
    "permission": r"\bdarf(?:st)?\b|\bdürf|erlaubt",
    "deduct": r"absetz|abzieh|abzug|abgezogen|geltend|ansetz",
    "tax free": r"steuerfrei|keine steuer|steuern? nicht|frei von",
    "taxable": r"steuerpflichtig|versteuer",
    "only": r"\bnur\b|ausschließlich|lediglich",
    "at most": r"höchst|maximal|\bbis zu\b|obergrenze|\bmax\b|deckel",
    "at least": r"mindest|\bab\b|wenigstens",
    "always": (
        r"\bimmer\b|\bjede[rmns]?\b|\bjährlich|automatisch|unbegrenzt|\bvoll(?:e|en|er|ständig)?\b|"
        r"\balle[rsn]?\b"
    ),
    "half": r"hälfte|halb|doppelt|zweifach|dreifach|viertel|drittel|fünftel",
    "retroactive": r"rückwirkend|nachträglich|im voraus|frist",
    "refund": r"erstatt|\bzurück\b|zurück(?:bekomm|hol|zahl)|auszahl",
    # The model likes to give a reason: "Du zahlst keine Steuer, da der Pauschbetrag 102 € beträgt".
    "because": r"\b(?:da|weil|deshalb|daher|deswegen|denn|somit)\b",
}
_RULE_WORDS = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in _RULES.items()}
# Something the person gets, and what it depends on.
_RIGHT = re.compile(
    r"absetz|abzieh|abgezogen|\bsetzt\b|\bziehst\b|steuerfrei|kannst|darfst|bekommst|zurück", re.IGNORECASE
)
CONDITION = re.compile(
    r"\b(?:wenn|falls|sofern|nur|solange|außer|wegen|wer)\b|"
    r"^[A-ZÄÖÜ][a-zäöüß]+(?:st|t|en) (?:du|ihr|dein\w*|etwas|jemand)\b[^,]*,"
)
_LETTING = re.compile(r"vermiet", re.IGNORECASE)
_BUSINESS = re.compile(r"selbst?ständig|\bfirma\b|\bbetrieb|geschäft|kunden", re.IGNORECASE)
_POINTS_BACK = re.compile(r"(?:erst dann|dann|sonst|auch dies\w*|dafür|deshalb)\b", re.IGNORECASE)
# A number means something else per day than per year.
_PER = {
    "day": re.compile(r"\btag(?:e|en|es)?\b|täglich|arbeitstag", re.IGNORECASE),
    "week": re.compile(r"\bwoche|wöchentlich", re.IGNORECASE),
    "month": re.compile(r"\bmonat|monatlich", re.IGNORECASE),
    "year": re.compile(r"\bjahr|jährlich", re.IGNORECASE),
    "kilometre": re.compile(r"kilometer|\bkm\b", re.IGNORECASE),
    "child": re.compile(r"\bkind\b|\bkinder\b|\bkindes\b", re.IGNORECASE),
    "couple": re.compile(r"\behe|\bpaar|verheiratet|zusammen|gemeinsam", re.IGNORECASE),
}
_NUMBER_WORD = re.compile(
    r"\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|[a-zäöüß]*(?:zehn|zwanzig|ßig|zig|hundert|"
    r"tausend|million(?:en)?))\b",
    re.IGNORECASE,
)
_PARAGRAPH = re.compile(r"§+\s*(\d+[a-z]?)", re.IGNORECASE)
_LAW = re.compile(
    r"\b[A-ZÄÖÜ][A-Za-zÄÖÜäöü]*(?:StG|AO|StDV|BGB|SGB|BFH|BMF|EStR|LStR)\b|\b(?:AO|BGB|SGB|BFH|BMF)\b"
)
# Words every explanation needs; they claim nothing.
_PLAIN = frozenset(
    stem(word)
    for word in words_of(
        "antwort beispiel beispielsweise betrag betragen beträgt wert liegt liegen gehört gehören dazu "
        "dafür davon außerdem dabei zählen zählt rechnen bekommst bekommen gibt geben nennt nennen "
        "bedeutet heißt heißen also deshalb dadurch damit danach daher dies dieser dieses diesem diesen "
        "etwa rund genau zusätzlich steuererklärung steuer finanzamt programm angabe angeben eintragen "
        "trag trägst tragen schau schauen findest finden steht stehen siehst sehen brauchst brauchen "
        "möchtest wichtig hängt eigene deiner deinen deinem deines sondern falls sobald während sowie "
        "jeweils insgesamt weitere andere anderen person personen machen macht machst werden wird worden "
        "sein waren hast hatte "
    )
)
_COVERED_PERCENT = 72
_SAME_THING_PERCENT = 40


@dataclass(frozen=True)
class Source:
    """What the model reads under one number."""

    title: str
    body: str
    citation: str | None = None
    # A tip is about one case; next to a sentence of another text it would seem to hold for that one too.
    alone: bool = False
    # The hint of a question that is not on screen: written for somebody whom it already concerns.
    hint: bool = False

    @property
    def text(self) -> str:
        return "\n".join(part for part in (self.title, self.body, self.citation) if part)


def sentences(text: str) -> list[str]:
    """Sentences and lines; a point inside "1.230", "z. B." or a date ends none."""
    parts = re.split(
        r"(?<=[.!?])(?<!\bz\.)(?<!\bB\.)(?<!\bAbs\.)(?<!\bNr\.)(?<!\d\.)\s+(?=[A-ZÄÖÜ„\"])|\n+", text
    )
    return [part.strip() for part in parts if part and part.strip()]


def _numbers(text: str) -> list[tuple[str, frozenset[Decimal], str]]:
    """(as written, what it can mean, unit) of every number that is no date."""
    found = []
    for match in _FOUND.finditer(text):
        if written := match["number"] or match["glued"]:
            unit = (match["unit"] or "").strip().lower()
            kind = (
                "percent"
                if unit in ("%", "prozent")
                else "cent"
                if unit == "cent"
                else "money"
                if unit
                else ""
            )
            found.append((written, frozenset(_values(written)), kind))
    return found


class _Piece:
    """One sentence of a source; the title belongs to each."""

    def __init__(self, title: str, sentence: str) -> None:
        self.text = f"{title}. {sentence}"
        self.own = sentence
        self.stems = {stem(word) for word in words_of(self.text)}
        self.numbers = _numbers(self.text)


class Grounding:
    def __init__(self, sources: Sequence[Source], question: str) -> None:
        self._sources = sources
        self._pieces = [_Piece(s.title, part) for s in sources for part in sentences(s.body) or [""]]
        self._all = "\n".join(source.text for source in sources)
        self._stems = {stem(word) for word in words_of(self._all)}
        self._question = {stem(word) for word in words_of(question)}
        self._dates = [
            _date(m["date"] or m["iso"]) for m in _FOUND.finditer(self._all) if m["date"] or m["iso"]
        ]
        self._paragraphs = {number.lower() for number in _PARAGRAPH.findall(self._all)}

    def problem(self, sentence: str, answer: str = "") -> str | None:
        """What the sources do not cover, as a word for the log of a test run; None if nothing. `answer` is
        all that is said, because the condition of a rule may stand in another sentence."""
        return (
            self._law(sentence)
            or self._numbers_problem(sentence)
            or self._rules(sentence)
            or self._echo(sentence)
            or self._words(sentence)
            or self._opposite(sentence, answer or sentence)
        )

    def whole(self, sentence: str) -> str:
        """The sentence of the source if this is its end: "Einspruch bittest du" lost its "Mit einem"."""
        for piece in self._pieces:
            before = piece.own[: -len(sentence)]
            if piece.own.lower().endswith(sentence.lower()) and re.search(r"\w\s$", before):
                return piece.own
        return sentence

    def follows(self, sentence: str, before: str) -> bool:
        """Whether "Erst dann …" stands after the sentence it stands after in the source, too."""
        if not (points := _POINTS_BACK.match(sentence)):
            return True
        said = {stem(word) for word in words_of(before)} - _PLAIN
        return any(
            2 * len(said & earlier.stems) >= len(said) > 0
            for earlier, piece in pairwise(self._pieces)
            if piece.own.lower().startswith(points[0].lower())
        )

    # -- the parts of a check --------------------------------------------------------------------------

    def _law(self, sentence: str) -> str | None:
        if any(number.lower() not in self._paragraphs for number in _PARAGRAPH.findall(sentence)):
            return "paragraph"
        if any(name not in self._all for name in _LAW.findall(sentence)):
            return "law"
        return None

    def _numbers_problem(self, sentence: str) -> str | None:
        for match in _FOUND.finditer(sentence):
            if day := match["date"] or match["iso"]:
                read = _date(day)
                if read not in self._dates and read not in [(*d[:2], None) for d in self._dates]:
                    return "date"
        for written in _NUMBER_WORD.findall(sentence):
            if not re.search(rf"\b{re.escape(written)}\b", self._all, re.IGNORECASE):
                return "number word"
        words = {stem(word) for word in words_of(sentence) if not word[0].isdigit()} - _PLAIN
        for _, values, kind in _numbers(_PARAGRAPH.sub("", sentence)):
            same = [
                piece
                for piece in self._pieces
                if any(values & other and (kind == unit or not kind) for _, other, unit in piece.numbers)
            ]
            if not same and values == {Decimal(1)} and self._one(sentence):
                continue
            if not same:
                return "number"
            # The number has to belong to what the sentence is about, with the same "per".
            if not any(words & piece.stems for piece in same):
                return "number of something else"
            for pattern in _PER.values():
                if pattern.search(sentence) and not any(pattern.search(piece.text) for piece in same):
                    return "number per something else"
        return None

    def _one(self, sentence: str) -> bool:
        """ "1 Monat" where the source says "innerhalb eines Monats"."""
        counted = re.findall(r"\b1 ([a-zäöüß]{3,})", sentence, re.IGNORECASE)
        said = {stem(word) for word in re.findall(r"\bein(?:e[nmrs]?)? ([a-zäöüß]{3,})", self._all.lower())}
        return bool(counted) and all(stem(word.lower()) in said for word in counted)

    def _rules(self, sentence: str) -> str | None:
        for name, pattern in _RULE_WORDS.items():
            if pattern.search(sentence) and not pattern.search(self._all):
                return f"rule: {name}"
        return None

    def _echo(self, sentence: str) -> str | None:
        """A right to something that only the question names: "Du kannst den neuen Boden absetzen"."""
        if not _RIGHT.search(sentence):
            return None
        words = ({stem(word) for word in words_of(sentence)} & self._question) - _PLAIN
        # "Hauskredit" is not named by a text on "Kredite, mit denen du die vermietete Wohnung bezahlst".
        named = tuple(word for word in self._stems if len(word) >= 4)
        if any(word not in self._stems and not word.startswith(named) for word in words):
            return "question"
        return None

    def _named(self, word: str) -> bool:
        return word in self._stems or (
            len(word) >= 5
            and any(word in other or (len(other) >= 5 and other in word) for other in self._stems)
        )

    def _known(self, word: str) -> bool:
        return word in self._question or word in _PLAIN or self._named(word)

    def _words(self, sentence: str) -> str | None:
        words = [stem(word) for word in words_of(sentence) if not word[0].isdigit()]
        if not words:
            return None
        known = sum(self._known(word) for word in words)
        return "words" if 100 * known < _COVERED_PERCENT * len(words) else None

    def _opposite(self, sentence: str, answer: str) -> str | None:
        """A "nicht" that the closest sentences of the source do not have, or the other way round; and a right
        without the condition or the limit that stands beside it."""
        words = {stem(word) for word in words_of(sentence)} - _PLAIN
        if not words:
            return None
        shared = [(len(words & piece.stems), piece) for piece in self._pieces]
        best = max((count for count, _ in shared), default=0)
        if 100 * best < _SAME_THING_PERCENT * len(words):
            return "source"
        closest = [piece for count, piece in shared if count == best]
        if not any(_same_way(sentence, piece.own) for piece in closest):
            return "opposite"
        if _RIGHT.search(sentence):
            # "Gehen deine Kinder auf eine Privatschule" is not "Gehst du auf eine Privatschule".
            for name, pattern in (
                ("condition", CONDITION),
                ("limit", _RULE_WORDS["at most"]),
                ("child", _PER["child"]),
                ("letting", _LETTING),
                ("business", _BUSINESS),
            ):
                if not (pattern.search(sentence) or pattern.search(answer)) and all(
                    pattern.search(piece.own) for piece in closest
                ):
                    return name
        return None


def _parts(text: str) -> list[tuple[frozenset[str], bool]]:
    """The words of each part of a sentence, and whether it says "nicht"."""
    return [
        (frozenset(stem(word) for word in words_of(part)) - _PLAIN, _NEGATION.search(part) is not None)
        for part in re.split(r"[,;:]", text)
    ]


def _same_way(sentence: str, source: str) -> bool:
    """Whether each part of the sentence says "nicht" exactly where the closest part of the source does. As a
    whole "Passt etwas nicht, hast du 1 Monat Zeit" would allow "du hast keine Zeit"."""
    there = _parts(source)
    for words, negated in _parts(sentence):
        most = max((len(words & others) for others, _ in there), default=0)
        if negated and not most:
            return False
        if most and all(other != negated for others, other in there if len(words & others) == most):
            return False
    return True
