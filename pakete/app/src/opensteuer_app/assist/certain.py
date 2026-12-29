"""Which answers read from a free sentence may count without asking back (voice interview).

told.py leaves out what was not clearly said. This is stricter, because here nobody looks at a card first: an
answer is sure only if every word of its part of the sentence is understood and none of them says that
somebody else, another time or something undecided is meant. One word too many costs a short question back;
one word overlooked would cost a wrong tax return.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from opensteuer_app.assist.knowledge import stem, words_of
from opensteuer_app.assist.naming import names, says, stems, stems_of_question
from opensteuer_app.assist.told import PER, UNITS, OpenQuestion, Said, numbers_in, read_number

__all__ = ["certainty", "unused"]

_CUT = re.compile(
    r"[,;:.!?](?=\s|$)|\s[\u2013-]\s|\b(?:und|aber(?!\s+nicht\b)|sondern|sowie|dann|danach)\b", re.IGNORECASE
)
_PEOPLE = re.compile(
    r"\b(?:frau|mann|partner\w*|freund\w*|kolleg\w*|chef\w*|bruder|schwester|geschwister|mutter|vater|"
    r"mama|papa|eltern|gro(?:ß|ss)eltern|oma|opa|onkel|tante|sohn|tochter|kind|kinder|nachbar\w*|schwager|"
    r"schwägerin|schwieger\w*|cousin\w*|mitbewohner\w*|vorgänger\w*|er|sie|wir|unser\w*|uns|ihr|ihre\w*|"
    r"sein|seine\w*|jemand|andere\w*|leute|die meisten|man)\b",
    re.IGNORECASE,
)
# The household of the person: the value may be meant for this case, but it is asked back.
_OURS = re.compile(r"\b(?:wir|uns|unser\w*)\b", re.IGNORECASE)
_OUR_CHILD = re.compile(r"\b(?:kind|kinder|sohn|tochter)\b", re.IGNORECASE)
_SELF = re.compile(r"\b(?:ich|mein|meine[mnrs]?|mir|mich)\b", re.IGNORECASE)
_OTHER_TIME = re.compile(
    r"\b(?:früher|damals|vorher|zuvor|einst|letzte[ns]? mal|vorletzte\w*|"
    r"vorjahr\w*|nächste[nsm]? jahr|künftig|zukünftig|demnächst|bald|inzwischen|mittlerweile|seit|anfangs|"
    r"zuerst|zunächst|später|jetzt|heute|gestern|morgen|ab|bis|erst|normalerweise|sonst|geplant|plan\w*|"
    r"wollte|will)\b",
    re.IGNORECASE,
)
_UNDECIDED = re.compile(
    r"\b(?:wenn|falls|ob|oder|vielleicht|eventuell|glaub\w*|denke|schätz\w*|vermut\w*|wahrscheinlich|"
    r"möglich\w*|angenommen|angeblich|theoretisch|eigentlich|würde\w*|hätte\w*|wäre\w*|könnte\w*|"
    r"sollte\w*|müsste\w*|dürfte\w*|keine ahnung|wei(?:ß|ss) (?:ich )?nicht|unsicher|nicht sicher|"
    r"irgend\w*|gefühlt|gerne?|beispiel\w*|zum teil|teilweise|manchmal|meistens?|oft|selten)\b",
    re.IGNORECASE,
)
_TAKEN_BACK = re.compile(
    r"\b(?:nein|nee|nö|quatsch|falsch|korrigier\w*|korrektur|moment|sorry|ich mein(?:e|te)|"
    r"beziehungsweise|bzw|vielmehr|besser gesagt|sondern|statt\w*|doch|stopp?|vergiss|streich\w*|"
    r"verzeihung|entschuldig\w*|halt mal|stimmt nicht|stimmt gar nicht|vertan|versprochen)\b",
    re.IGNORECASE,
)
_NOT_EXACT = re.compile(
    r"\b(?:fast|knapp|beinahe|über|unter|mehr|weniger|mindestens|höchstens|maximal|zwischen|jeweils|je|"
    r"pro|davon|plus|minus|zusätzlich|abzüglich|hälfte|halb\w*|doppelt\w*|viertel|drittel|dutzend|mal|"
    r"\w+mal|noch|rest\w*|insgesamt|zusammen|beide\w*|nur)\b",
    re.IGNORECASE,
)
_DENIED = re.compile(r"\b(?:nicht|nichts|kein\w*|nie|niemals|ohne|weder|noch nie|kaum)\b", re.IGNORECASE)
_BY = re.compile(
    r"\bmit(?: de[mr]|'m|m)?(?: (?:eigenen|meinem|meiner))?"
    r" (?:auto|wagen|pkw|bahn|zug|bus|rad|fahrrad|e-?bike|roller|motorrad)\b",
    re.IGNORECASE,
)
# "8.000 Kilometer im Jahr" is no way to work, "mit dem Rad 80 Tage" may be only some of the days.
_BY_THE_YEAR = re.compile(r"\b(?:im|pro|übers) (?:ganzen )?jahr\b|\bjährlich", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
# The year is told from the day on which it is said.
_LAST_YEAR = re.compile(r"\b(?:letzte|vorige|vergangene)[nsm]? jahr(?:es)?\b", re.IGNORECASE)
_THIS_YEAR = re.compile(r"\b(?:diese[nsm]? jahr(?:es)?|heuer)\b", re.IGNORECASE)
# "Der Zahnarzt wollte 900 Euro, die Kasse hat was dazugegeben": how much the person paid is open.
_PAID_BACK = re.compile(
    r"\b(?:zurück\w*|erstatt\w*|übernommen|übernimmt|übernahm|dazu\w*|zuschuss|zuschüsse|bezuschusst|"
    r"beteiligt|anteil\w*|teil|kasse|krankenkasse|gutschrift|rabatt|steuerfrei)\b",
    re.IGNORECASE,
)


# Words that change nothing about what a number means, with what people put between them.
_NEUTRAL = stems(
    "fahre fahr fahren gefahren bin komme gekommen sind waren gewesen hatte hatten hab habe da dort etwa "
    "ungefaehr circa ca rund so ganz genau exakt gut okay jahr jahres jahre tatsaechlich wirklich waer "
    "bezahlt gezahlt zahle ausgegeben gekostet kostet kosten euro eur kilometer km tag tage tagen "
    "arbeitstage monate monaten stunden wochen prozent halt eben naja tja aeh aehm oeh oehm hm hmm ne "
    "gell fei woll joa jo mei hob wa nu ach sag sage sagen mal also batzi hallo schon"
)


def _own_unit(question: OpenQuestion) -> str | None:
    """What a question counts: "An wie vielen Tagen im Jahr" asks for days."""
    if question.type == "amount":
        return "money"
    text = question.question.lower()
    found = [(at.start(), name) for name, _, asks in UNITS if asks and (at := re.search(asks, text))]
    return min(found)[1] if found else None


def _clause(sentence: str, at: int) -> tuple[int, int]:
    """The part of the sentence around a place."""
    cuts = [0, *(cut.end() for cut in _CUT.finditer(sentence)), len(sentence) + 1]
    begin = max(cut for cut in cuts if cut <= at)
    return begin, min(cut for cut in cuts if cut > at)


def _is_number(word: str) -> bool:
    return word.isdigit() or read_number(word.replace("ue", "ü").replace("oe", "ö")) is not None


def _left_over(clause: str, question: OpenQuestion) -> set[str]:
    """Words of the clause that neither belong to the question nor mean nothing."""
    known = stems_of_question(question.asks) | _NEUTRAL | question.everyday.known
    clause = _THIS_YEAR.sub(" ", _LAST_YEAR.sub(" ", clause))
    return {
        word
        for word in words_of(
            _BY.sub(" ", clause) if question.key.endswith(("commuting_km", "commuting_own_car")) else clause
        )
        if not _is_number(word) and not _is_number(word.replace("ss", "ß")) and stem(word) not in known
    }


def _another_year(sentence: str, year: int, spoken: int | None) -> bool:
    """Whether a year is named that is not the one of the return, or nobody knows which one it is."""
    if any(int(named) != year for named in _YEAR.findall(sentence)):
        return True
    if _LAST_YEAR.search(sentence) and (spoken is None or spoken - 1 != year):
        return True
    return _THIS_YEAR.search(sentence) is not None and spoken != year


def _undisturbed(sentence: str, clause: str) -> bool:
    """Nothing in the sentence makes it doubtful who, when or whether."""
    if _TAKEN_BACK.search(sentence) or _UNDECIDED.search(sentence) or _OTHER_TIME.search(sentence):
        return False
    if _PEOPLE.search(clause):
        return False
    # "Meine Frau fährt viel, 30 Kilometer": the second part is still about her.
    return _PEOPLE.search(sentence) is None or _SELF.search(clause) is not None


def certainty(
    said: Said,
    sentence: str,
    asked: str | None,
    screen: Sequence[OpenQuestion],
    offered: Sequence[OpenQuestion],
    year: int,
    spoken: int | None = None,
) -> bool | None:
    """Whether an answer counts at once (True), has to be asked about (False) or is dropped (None).

    `asked` is the key of the question that was read aloud, None after an open invitation; `screen` are the
    questions of the same step, `offered` all the model could choose from. `year` is the year of the return,
    `spoken` the one in which the sentence is said; without it "letztes Jahr" is asked back.
    """
    sure = _certainty(said, sentence, asked, screen, offered, year)
    if sure and (
        not said.named
        or _another_year(sentence, year, spoken)
        or says(said.question.everyday.doubtful, sentence)
    ):
        return False
    return sure


def _certainty(
    said: Said,
    sentence: str,
    asked: str | None,
    screen: Sequence[OpenQuestion],
    offered: Sequence[OpenQuestion],
    year: int,
) -> bool | None:
    question, value = said.question, said.value
    others = [q for q in offered if q.key != question.key]
    if question.type in ("amount", "number"):
        return _number_certainty(said, sentence, asked, screen, others, year)
    if question.type == "yes_no":
        return _yes_no_certainty(said, value is True, sentence, others)
    if question.type == "choice":
        named = [text for _, text in question.options if stems(text) & stems(sentence)]
        plain = _undisturbed(sentence, sentence) and not _DENIED.search(sentence)
        left = _left_over(sentence, question) - set(words_of(" ".join(named)))
        return question.key == asked and len(named) == 1 and plain and not left
    return False


def _number_certainty(
    said: Said,
    sentence: str,
    asked: str | None,
    screen: Sequence[OpenQuestion],
    others: Sequence[OpenQuestion],
    year: int,
) -> bool | None:
    question = said.question
    own = _own_unit(question)
    here = next(number for number in numbers_in(sentence) if number.start == said.place)
    if own is not None and here.unit is not None and here.unit != own:
        # "Seit 3 Jahren" for a number of days.
        return None
    begin, end = _clause(sentence, here.start)
    clause = sentence[begin:end]
    theirs = _OURS.sub(" ", clause)
    if question.key.startswith("child."):
        theirs = _OUR_CHILD.sub(" ", theirs)
    if _PEOPLE.search(theirs) and not _SELF.search(clause):
        return None
    if re.search(
        r"\b(?:nein|nee|nö|quatsch|falsch|vielmehr|sondern|ich mein(?:e|te))\b", sentence[here.end :], re.I
    ):
        # Taken back right after it was said.
        return None
    if any(_own_unit(q) == own and names(q, [question], clause) for q in others) and not names(
        question, others, clause
    ):
        # Another question is named, so the number belongs there.
        return None
    if not _undisturbed(sentence, clause) or _NOT_EXACT.search(clause) or _DENIED.search(clause):
        return False
    asks = question.asks.lower()
    if PER.search(sentence) or (_BY_THE_YEAR.search(sentence) and own != "money" and "jahr" not in asks):
        return False
    if own == "money" and _PAID_BACK.search(sentence) and not _PAID_BACK.search(asks):
        return False
    named = names(question, others, clause)
    if _left_over(clause if named else sentence, question):
        return False
    if here.unit is None:
        # A bare number answers the question that was just asked, and only if it is the only one.
        return question.key == asked and len(numbers_in(sentence)) == 1
    rivals = [n for n in numbers_in(sentence) if n.start != here.start and n.unit in (None, here.unit)]
    rivals = [n for n in rivals if n.unit is not None or n.value != Decimal(year)]
    if rivals and not named:
        return False
    if own == "money" and not all(_of_another(n.start, sentence, question, others) for n in rivals):
        # "Haftpflicht 90 Euro und Unfall 120 Euro": the question asks for both together.
        return False
    if named or question.key == asked:
        return True
    # Nobody named a question: it is the only one on the step that counts this. Money may be for anything.
    alike = [q for q in screen if _own_unit(q) == own != "money"]
    return [q.key for q in alike] == [question.key]


def _of_another(at: int, sentence: str, question: OpenQuestion, others: Sequence[OpenQuestion]) -> bool:
    """Whether the part of the sentence around a number names another question and not this one."""
    begin, end = _clause(sentence, at)
    clause = sentence[begin:end]
    return not names(question, others, clause) and any(
        names(other, [question, *(q for q in others if q is not other)], clause) for other in others
    )


def _yes_no_certainty(said: Said, yes: bool, sentence: str, others: Sequence[OpenQuestion]) -> bool | None:
    """Sure only if the sentence says all of the question. Whether it is a yes stands in the sentence."""
    question = said.question
    if not said.named or says(question.everyday.doubtful, sentence):
        # "Ich nehm aber den Bus" says no without a "nicht".
        return False
    wanted = stems(question.question) - _NEUTRAL
    best = None
    for found in re.finditer(r"\S+", sentence):
        begin, end = _clause(sentence, found.start())
        clause = sentence[begin:end]
        if best is None or len(wanted & stems(clause)) > len(wanted & stems(best)):
            best = clause
    if best is None or not names(question, others, best):
        return None
    denied = len(_DENIED.findall(best))
    if denied > 1:
        return False
    if (denied == 0) != yes:
        return None
    if _PEOPLE.search(best) and not _SELF.search(best):
        return None
    whole = wanted <= stems(best) and bool(wanted) and _SELF.search(sentence) is not None
    numbers = bool(numbers_in(best))
    return whole and not numbers and not _left_over(best, question) and _undisturbed(sentence, best)


def unused(sentence: str, answers: Sequence[Said]) -> list[str]:
    """The numbers nobody found a question for, as they were said."""
    places = {said.place for said in answers}
    found = []
    for number in numbers_in(sentence):
        if number.start in places:
            continue
        behind = re.match(r"\s*(?:€|%|[A-Za-zÄÖÜäöüß]+)", sentence[number.end :])
        text = sentence[number.start : number.end] + (behind[0] if behind and number.unit else "")
        found.append(text)
    return found
