"""Search over everything opensteuer knows in words: questions, topics, explanations, form lines, values of
the rule files, refusal reasons and tips.

A dependency-free BM25: German words are folded and stemmed, compounds are split at words the texts use
themselves, and a word nobody uses falls back to the most similar one (typos). Texts are taken over as they
are; placeholders are removed, so no entity id can get in.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from steuerkern.engine import NotSupported, registry
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr
from steuerkern.yaml_loader import load_file

from opensteuer_app.catalogue import Catalogue, load_catalogue
from opensteuer_app.explanations import explanations_of
from opensteuer_app.forms import load_forms
from opensteuer_app.refusals import load_refusal_texts
from opensteuer_app.rule_data import current, per_data_set

__all__ = ["Index", "Passage", "german_number", "index_of", "tips_directory", "words_of"]

Kind = Literal["question", "section", "node", "form", "parameter", "refusal", "tip", "term", "guide", "law"]

CHECKED_TIP = "gegen_gesetz_geprueft"
WORTH_CHECKING = (
    "Lohnt sich zu prüfen. Dieser Tipp ist noch nicht am Gesetz geprüft, lies ihn in der Quelle nach."
)
UNCHECKED_VALUE = "Dieser Wert ist noch nicht am Gesetz geprüft."

_STOPWORD_TEXT = (
    "aber alle als also am an auch auf aus bedeutet bei beim bin bis bist bitte da damit dann das dass "
    "dazu dem den denn der des die dies diese dir doch du durch ein eine einem einen einer eines er "
    "erklaer erklaere es etwas finde finden fuer gemeint genau gibt habe haben hallo hast hat heisst "
    "hier ich ihr im in ist ja jetzt kann kannst mal man me mein meine meinem meinen meiner mich mir mit "
    "muss nach nein nicht noch nur ob oder ohne sein sich sie sind so soll steht trage ueber um und uns "
    "unter vom von vor wann war warum was weil welche welcher wenn wer werde wie wieso wieviel wir wird "
    "wo wofuer woher zu zum zur viel hoch gilt gelten eigentlich darf duerfen koennen wurde"
)
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())
_SUFFIXES = ("ungen", "ung", "en", "er", "es", "e", "n", "s")
_LINKS = ("", "s", "es", "n", "en")
# Scores are whole numbers in thousandths, as floats are banned in this package (scripts/pruefe-geld.py).
# BM25 with k1 = 1.2 and b = 0.6.
_ONE = 1000
_K1 = 1200
_B = 600
# How often a word counts: in the title, in the text; the part of a compound counts half.
_IN_TITLE = 6
_IN_TEXT = 2
_SIMILAR = 620
_PRIOR: Mapping[str, int] = {
    "question": 100,
    "section": 100,
    "node": 90,
    "parameter": 95,
    "tip": 80,
    "term": 95,
    "form": 60,
    "refusal": 60,
}


@dataclass(frozen=True)
class Passage:
    kind: Kind
    id: str
    title: str
    body: str
    citation: str | None = None
    url: str | None = None
    # Read in the law or part of the app; anything else may only be passed on as "worth checking".
    checked: bool = True
    # Other words the passage is found by; never shown.
    also: str = ""


def _plain_text(text: str) -> str:
    """Catalogue text without soft hyphens and placeholders."""
    return re.sub(r" ?\{[a-z_]+\}", "", text.replace("\u00ad", ""))


def german_number(value: Decimal | str) -> str:
    """ "1230" -> "1.230", "0.38" -> "0,38"; the decimals stay as written."""
    return f"{Decimal(value):,}".replace(",", " ").replace(".", ",").replace(" ", ".")


# -- words --------------------------------------------------------------------------------------------------


def words_of(text: str) -> list[str]:
    folded = text.lower()
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        folded = folded.replace(umlaut, plain)
    return [w for w in re.findall(r"[a-z0-9]+", folded) if len(w) > 1 and w not in _STOPWORDS]


def stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word.removesuffix(suffix)
    return word


def _trigrams(word: str) -> set[str]:
    padded = f"  {word} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


# -- index --------------------------------------------------------------------------------------------------


class Index:
    def __init__(self, passages: Iterable[Passage], synonyms: Iterable[Iterable[str]] = ()) -> None:
        self.passages = tuple(passages)
        self._by_id = {(p.kind, p.id): p for p in self.passages}
        texts = [
            (words_of(p.title), words_of(f"{p.body} {p.citation or ''} {p.also}")) for p in self.passages
        ]
        counted = Counter(stem(word) for title, body in texts for word in {*title, *body})
        # A word that only one passage uses is more often a compound itself than a part of others.
        self._parts_vocabulary = {word for word, n in counted.items() if n > 1 and len(word) >= 4}
        self._split: dict[str, tuple[str, ...]] = {}
        self._postings: dict[str, dict[int, int]] = defaultdict(dict)
        lengths = []
        for number, (title, body) in enumerate(texts):
            weights: Counter[str] = Counter()
            for words, weight in ((title, _IN_TITLE), (body, _IN_TEXT)):
                for word in words:
                    weights[stem(word)] += weight
                    for part in self._compound(word):
                        weights[part] += weight // 2
            for term, weight in weights.items():
                self._postings[term][number] = weight
            lengths.append(len(title) + len(body))
        # b * length / average length + 1 - b, times k1
        total = max(sum(lengths), 1)
        self._norms = [_K1 * (_ONE - _B + _B * length * len(lengths) // total) // _ONE for length in lengths]
        self._titles = [{stem(word) for word in title} for title, _ in texts]
        self._synonyms: dict[str, set[str]] = defaultdict(set)
        for line in synonyms:
            stems = {stem(word) for entry in line for word in words_of(entry)}
            for word in stems:
                self._synonyms[word] |= stems - {word}
        self._grams = {term: _trigrams(term) for term in self._postings if len(term) >= 5}

    def get(self, kind: str, name: str) -> Passage | None:
        return self._by_id.get((kind, name))  # type: ignore[arg-type]

    def _compound(self, word: str) -> tuple[str, ...]:
        """Stems of the parts of a compound, or nothing: "handwerkerkosten" -> handwerk, kost."""
        if word not in self._split:
            self._split[word] = self._parts(word)
        return self._split[word]

    def _parts(self, word: str) -> tuple[str, ...]:
        if len(word) < 9:
            return ()
        for cut in range(len(word) - 4, 3, -1):
            right = stem(word[cut:])
            if right not in self._parts_vocabulary:
                continue
            for link in _LINKS:
                left = word[:cut].removesuffix(link) if link else word[:cut]
                if len(left) < 4 or (link and not word[:cut].endswith(link)):
                    continue
                if stem(left) in self._parts_vocabulary:
                    return stem(left), right, *self._parts(left)
        return ()

    def _similar(self, term: str) -> list[str]:
        """Terms that differ by a typo or an ending; only asked for words no passage uses."""
        if len(term) < 5:
            return []
        grams = _trigrams(term)
        found = []
        for other, others in self._grams.items():
            shared = 2 * _ONE * len(grams & others) // (len(grams) + len(others))
            if shared >= _SIMILAR:
                found.append((shared, other))
        return [other for _, other in sorted(found, reverse=True)[:2]]

    def _query(self, text: str) -> list[dict[str, int]]:
        """One group of weighted terms per word; a passage gets the best term of each group."""
        groups = []
        for word in dict.fromkeys(words_of(text)):
            term = stem(word)
            group = {term: 10}
            for part in self._compound(word):
                group.setdefault(part, 5)
            for other in self._synonyms.get(term, ()):
                group.setdefault(other, 7)
            if not any(name in self._postings for name in group):
                group = {name: 7 for name in self._similar(term)}
            groups.append(group)
        return groups

    def _rarity(self, passages: int) -> int:
        """Logarithm of the inverse share of passages with a word."""
        share = Decimal(2 * len(self.passages) + 2).ln() - Decimal(2 * passages + 1).ln()
        return int(share * _ONE)

    def search(self, text: str, limit: int = 4, kinds: Iterable[str] | None = None) -> list[Passage]:
        """Best passages first; empty if the words of the text mean nothing here."""
        groups = self._query(text)
        if not groups:
            return []
        scores: dict[int, int] = defaultdict(int)
        named: Counter[int] = Counter()
        for group in groups:
            best: dict[int, int] = {}
            for term, weight in group.items():
                postings = self._postings.get(term, {})
                rarity = self._rarity(len(postings))
                for number, count in postings.items():
                    often = count * _ONE // _IN_TEXT
                    score = weight * rarity * often * (_K1 + _ONE) // (often + self._norms[number])
                    best[number] = max(best.get(number, 0), score)
            for number, score in best.items():
                scores[number] += score
                named[number] += bool(self._titles[number] & group.keys())
        about_form = re.search(r"zeile|formular|anlage|vordruck|kennzahl", text.lower()) is not None
        wanted = set(kinds) if kinds is not None else None
        ranked = []
        for number, score in scores.items():
            passage = self.passages[number]
            if wanted is not None and passage.kind not in wanted:
                continue
            prior = 140 if about_form and passage.kind == "form" else _PRIOR[passage.kind]
            if passage.kind == "section" and "\n" not in passage.body:
                # Only a heading, it explains nothing.
                prior = prior // 2
            # A short title about exactly this comes before a long one that mentions it.
            focus = 100 + 60 * named[number] // max(len(self._titles[number]), 1)
            ranked.append((score * prior * focus * (10 if passage.checked else 7), -number))
        ranked.sort(reverse=True)
        # Only passages close to the best one, so that a single common word does not drag in noise.
        return [self.passages[-number] for score, number in ranked[:limit] if 10 * score >= 4 * ranked[0][0]]


# -- passages ----------------------------------------------------------------------------------------------


@per_data_set
def _knowledge_texts() -> dict[str, Any]:
    return load_file(current().catalogue.joinpath("de", "knowledge.yaml"))


def _questions(catalogue: Catalogue) -> Iterable[Passage]:
    for entry in catalogue.entries:
        text = catalogue.texts[entry.key]
        parts = [text.help]
        if text.where_to_find:
            parts.append(f"Wo du das findest: {text.where_to_find}")
        if text.form:
            parts.append(f"Im Formular: {text.form}")
        topic = catalogue.topic_texts[entry.topic].label if entry.topic else ""
        tip = catalogue.tips.get(entry.key)
        if tip is not None:
            parts.insert(1, catalogue.tip_text(tip))
        yield Passage(
            "question",
            entry.key,
            _plain_text(text.question),
            _plain_text("\n".join(filter(None, parts))),
            citation=tip.citation if tip else None,
            also=_plain_text(f"{text.label} {text.hint or ''} {topic}"),
        )


def _topics(catalogue: Catalogue) -> Iterable[Passage]:
    for name, text in catalogue.topic_texts.items():
        tip = catalogue.tips.get(name)
        parts = [text.reason or text.hint, catalogue.tip_text(tip) if tip else ""]
        yield Passage(
            "section",
            name,
            _plain_text(text.label),
            _plain_text("\n".join(filter(None, parts))),
            citation=tip.citation if tip else None,
        )


def _nodes(catalogue: Catalogue) -> Iterable[Passage]:
    for name, text in catalogue.nodes.items():
        citation = text.citation
        if citation is None:
            try:
                raw = registry.resolve(name, catalogue.year).citation
            except (KeyError, NotSupported):
                raw = ""
            citation = "; ".join(p.strip() for p in raw.split(";") if p.strip().startswith("§"))
        yield Passage(
            "node",
            name,
            _plain_text(text.label),
            _plain_text(text.explanation),
            citation=re.sub(r"\bto\b", "bis", citation) or None,
        )


def _terms(year: int) -> Iterable[Passage]:
    for term in explanations_of(year)["terms"]:
        yield Passage(
            "term",
            term["id"],
            term["term"],
            "\n".join((term["what"], term["example"], term["you"])),
            citation=term["law"],
            also=f"{term['plain']} {term['also']}",
        )


OFFICIAL_HOSTS = ("bundesfinanzministerium.de", "elster.de", "formulare-bfinv.de")


def _form_lines(year: int) -> Iterable[Passage]:
    register = load_forms(year)
    if register is None:
        return
    for form in register.forms:
        # Some forms were read from a copy on another site; people are only sent to the authority itself.
        address = register.sources[form.source].url
        official = address if (urlsplit(address).hostname or "").endswith(OFFICIAL_HOSTS) else None
        for number, line in enumerate(form.lines):
            place = "/".join(line.line) if isinstance(line.line, tuple) else line.line
            where = f"{form.name}, Zeile {place}" if place else f"{form.name}, ohne Zeilennummer"
            parts = [where + ".", line.note or ""]
            yield Passage(
                "form",
                f"{form.id}:{number}",
                f"{line.label} ({where})",
                " ".join(filter(None, parts)),
                url=official,
            )


def _value_text(key: str, value: Any, unit: str, texts: dict[str, Any]) -> str | None:
    """The value of a parameter in words, None for a table without a text for its rows."""
    if isinstance(value, Mapping) and (row := texts["rows"].get(key)):
        return "; ".join(row.format(key=k, value=german_number(v)) for k, v in value.items())
    if not isinstance(value, Decimal):
        return None
    suffix = {"EUR": " €", "percent": " %", "days": " Tage", "years": " Jahre", "months": " Monate"}.get(unit)
    return german_number(value) + (suffix or f" {texts['units'].get(key, '')}").rstrip()


def _german_citation(text: str) -> str:
    for english, german in _knowledge_texts()["citations"].items():
        text = text.replace(english, german)
    return text


def _parameters(year: int) -> Iterable[Passage]:
    texts = _knowledge_texts()
    parameters = load_parameters(year)
    for key, label in texts["parameters"].items():
        if key not in parameters.items:
            continue
        parameter = parameters.get(key)
        value = _value_text(key, parameter.value, parameter.unit, texts)
        lines = [f"Wert für {year}: {value}." if value else "Die Werte stehen im Gesetz."]
        if not parameter.checked:
            lines.append(UNCHECKED_VALUE)
        yield Passage(
            "parameter",
            key,
            label,
            " ".join(lines),
            citation=_german_citation(parameter.citation),
            url=parameter.source if parameter.source.startswith("https://") else None,
            checked=parameter.checked,
        )
    tariff = lade_regeljahr(year)
    names = texts["tariff"]
    income, surcharge = tariff.einkommensteuer, tariff.solidaritaetszuschlag
    basic = income.zonen[0].bis
    assert basic is not None
    for key, body, rule in (
        (
            "basic_allowance",
            f"Wert für {year}: {german_number(basic)} €. {names['basic_allowance_joint']}",
            income,
        ),
        (
            "surcharge_limit",
            f"Wert für {year}: {german_number(surcharge.freigrenze)} € für eine Person, "
            f"{german_number(surcharge.freigrenze_zusammen)} € für Ehepaare zusammen.",
            surcharge,
        ),
        ("surcharge_rate", f"Wert für {year}: {german_number(surcharge.satz_prozent)} %.", surcharge),
    ):
        yield Passage(
            "parameter",
            f"tariff.{key}",
            names[key],
            body if rule.geprueft else f"{body} {UNCHECKED_VALUE}",
            citation=rule.fundstelle.split(" in der Fassung")[0],
            checked=rule.geprueft,
        )


def _refusals() -> Iterable[Passage]:
    for code, text in load_refusal_texts().refusals.items():
        yield Passage("refusal", code, text.title, f"{text.text} {text.action}")


def tips_directory() -> Path | None:
    """`tipps/` inside the installed package, or beside `pakete/` in the repository."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[1].joinpath("tipps"), here.parents[5].joinpath("tipps")):
        if candidate.is_dir():
            return candidate
    return None


@cache
def _tips() -> tuple[dict[str, Any], ...]:
    directory = tips_directory()
    if directory is None:
        return ()
    return tuple(tip for file in sorted(directory.glob("*.yaml")) for tip in load_file(file)["tipps"])


def _tip_passages(year: int) -> Iterable[Passage]:
    for tip in _tips():
        if not (tip.get("gueltig_ab") or 0) <= year <= (tip.get("gueltig_bis") or 9999):
            continue
        checked = tip["status"] == CHECKED_TIP
        law = [s for s in tip["quellen"] if "gesetze-im-internet.de" in s["url"]]
        source = (law or tip["quellen"])[0]
        text = " ".join(tip["laientext"].split())
        if checked:
            body = f"{text}\nWann: {' '.join(tip['wann'].split())}"
        else:
            # No number of an unchecked tip may look like a fact.
            body = WORTH_CHECKING if re.search(r"\d", text) else f"{WORTH_CHECKING}\n{text}"
        yield Passage(
            "tip",
            tip["id"],
            tip["titel"],
            body,
            citation=tip["rechtsgrundlage"] if checked else None,
            url=source["url"] if source["url"].startswith("https://") else None,
            checked=checked,
            also=text,
        )


@per_data_set
def index_of(year: int) -> Index:
    """The index of a year; raises LookupError for a year without a catalogue."""
    catalogue = load_catalogue(year)
    return Index(
        [
            *_questions(catalogue),
            *_topics(catalogue),
            *_nodes(catalogue),
            *_terms(year),
            *_parameters(year),
            *_tip_passages(year),
            *_form_lines(year),
            *_refusals(),
        ],
        _knowledge_texts()["synonyms"],
    )
