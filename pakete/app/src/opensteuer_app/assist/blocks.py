"""Blocks of an answer: a result, a sum, a comparison, a date or the open questions, to look at and to use.

Everything in a block comes from the engine, the catalogue and the rule files. A model only picks which tool
runs and for which key. A block goes to the page of the person, never to a model and not into the history;
what is hidden from the reader of the case is left out all the same. The page knows the same kinds
(web/src/assistant/blocks/types.ts) and ignores others.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any, Literal, NotRequired, TypedDict

from steuerkern import TaxResult
from steuerkern.engine import Engine, Status
from steuerkern.geld import Euro
from steuerkern.parameters import load_parameters

from opensteuer_app.assist.case import Case, euro
from opensteuer_app.assist.knowledge import german_number
from opensteuer_app.assist.law import LawView
from opensteuer_app.overview import filing_deadline
from opensteuer_app.what_if import changed

__all__ = [
    "MAX_BLOCKS",
    "Block",
    "TopicView",
    "TopicsBlock",
    "TryBlock",
    "balance_of",
    "block_event",
    "breakdown_block",
    "compare_block",
    "deadline_block",
    "questions_block",
    "result_block",
    "rule_value",
    "with_followups",
]

MAX_BLOCKS = 3
MAX_BARS = 4


class Bar(TypedDict):
    label: str
    amount: str


class ResultBlock(TypedDict):
    kind: Literal["result"]
    year: int
    # Negative: a refund, as everywhere.
    balance: str
    tax: str
    paid: str
    deductions: list[Bar]


class Part(TypedDict):
    label: str
    # None: it counts for the amount, but the parts do not add up to it.
    op: Literal["add", "subtract"] | None
    # None: an answer that is not an amount; `text` says it.
    amount: str | None
    text: str


class Rule(TypedDict):
    label: str
    text: str
    citation: str


class BreakdownBlock(TypedDict):
    kind: Literal["breakdown"]
    label: str
    amount: str
    # The amount is what comes back or has to be paid: a refund is negative.
    balance: bool
    parts: list[Part]
    # A part is left out because the person did not release it.
    hidden: bool
    explanation: str | None
    rules: list[Rule]
    citation: str | None


class Change(TypedDict):
    key: str
    value: bool | str
    question: str
    shown: str


class CompareBlock(TypedDict):
    kind: Literal["compare"]
    now: str | None
    then: str
    # Positive: better for the person.
    difference: str | None
    changes: list[Change]
    # Why nothing changes, if the engine knows it.
    reason: str | None


class TryBlock(TypedDict):
    kind: Literal["try"]
    key: str
    question: str
    type: Literal["amount", "number"]
    unit: str
    whole: bool
    # What the field takes, from the catalogue.
    min: str | None
    max: str | None
    # Where the slider ends and how far one step of it goes.
    end: str
    step: str
    # The stored answer, and the value to start with.
    value: str | None
    start: str
    now: str


class QuestionsBlock(TypedDict):
    kind: Literal["questions"]
    keys: list[str]


class Day(TypedDict):
    date: str
    # Until that day; negative once it is over.
    days: int
    citation: str


class DeadlineBlock(TypedDict):
    kind: Literal["deadline"]
    year: int
    # None: not known yet.
    must: bool | None
    last: Day
    voluntary: NotRequired[Day]


class FollowupsBlock(TypedDict):
    kind: Literal["followups"]
    questions: list[str]


class Line(TypedDict):
    label: str
    # How the amount came about: "12 mal 40 €".
    how: str
    amount: str


class StepsView(TypedDict):
    title: str
    ordered: bool
    items: list[str]


class TopicView(TypedDict):
    title: str
    # Empty where the words above the block already say it.
    text: str
    rows: list[Line]
    total: Line | None
    steps: StepsView | None
    form: str | None
    law: list[LawView]


class TopicsBlock(TypedDict):
    """The parts of a question, each with its sum and the law; known without a case."""

    kind: Literal["topics"]
    topics: list[TopicView]
    missing: str | None


Block = (
    ResultBlock
    | BreakdownBlock
    | CompareBlock
    | TryBlock
    | QuestionsBlock
    | DeadlineBlock
    | FollowupsBlock
    | TopicsBlock
)


def block_event(block: Block) -> dict[str, Any]:
    return {"type": "block", "block": block}


def balance_of(result: TaxResult) -> Euro | None:
    """What comes out, None while the case is incomplete or cannot be computed."""
    balance = result.values.get("balance")
    return None if balance is None or result.status > Status.PLACEHOLDER else balance.total


def result_block(case: Case) -> ResultBlock | None:
    settlement = case.overview["settlement"]
    if settlement is None:
        return None
    several = sum(entity.kind == "taxpayer" for entity in case.entities) > 1
    bars: list[Bar] = []
    for item in case.overview["deductions"]:
        # What lowers the tax itself is worth more per euro and would look too small beside the others.
        if item["effect"] != "income":
            continue
        if case.node_hidden(item["node"]) or case.origin_hidden(item["origin"]):
            continue
        owner = f" ({_name(case, item['entity'])})" if several and item["entity"] else ""
        bars.append({"label": f"{item['label']}{owner}", "amount": item["amount"]})
    return {
        "kind": "result",
        "year": case.row.year,
        "balance": settlement["balance"],
        "tax": settlement["tax"],
        "paid": settlement["paid"],
        "deductions": bars[:MAX_BARS],
    }


def breakdown_block(case: Case, name: str) -> BreakdownBlock | None:
    """`name`: an amount in `overview["origins"]`."""
    entry = case.overview["origins"][name]
    if case.origin_hidden(name):
        return None
    parts: list[Part] = []
    hidden = False
    for part in entry["parts"]:
        if case.part_hidden(part) or case.origin_hidden(part.get("ref")):
            hidden = True
            continue
        key = part.get("key")
        label = case.catalogue.question(key)["text"]["label"] if key else part["label"]
        owner = f" ({_name(case, part['entity'])})" if part["entity"] else ""
        money = part["kind"] == "money"
        if money:
            text = euro(part["value"])
        elif part["kind"] == "yes_no":
            text = "ja" if part["value"] == "true" else "nein"
        else:
            text = german_number(part["value"])
        parts.append(
            {
                "label": f"{label}{owner}",
                "op": part["op"],
                "amount": part["value"] if money else None,
                "text": text,
            }
        )
    owner = f" ({_name(case, entry['entity'])})" if entry["entity"] else ""
    return {
        "kind": "breakdown",
        "label": f"{entry['label']}{owner}",
        "amount": entry["value"],
        "balance": entry["node"] == "balance",
        "parts": parts,
        "hidden": hidden,
        # The one of the balance explains its minus, which the page says in words.
        "explanation": None if entry["node"] == "balance" else entry["explanation"],
        "rules": [
            {"label": rule["label"], "text": rule_value(rule), "citation": rule["citation"]}
            for rule in entry["rules"]
        ],
        "citation": entry["citation"] or None,
    }


def rule_value(rule: dict[str, str]) -> str:
    unit = {"EUR": " €", "percent": " %", "days": " Tage"}.get(rule["unit"], "")
    return german_number(rule["value"]) + unit


def compare_block(
    case: Case,
    stored: dict[str, bool | str],
    now: Euro | None,
    then: Euro | None,
    reason: str | None = None,
) -> CompareBlock | None:
    """`stored`: the assumed answers as they would be stored."""
    if then is None:
        return None
    return {
        "kind": "compare",
        "now": str(now.betrag) if now is not None else None,
        "then": str(then.betrag),
        "difference": str((now - then).betrag) if now is not None else None,
        "changes": [
            {
                "key": key,
                "value": value,
                "question": case.mask.show(case.label(key)),
                "shown": case.mask.show(case.value_text(key, value)),
            }
            for key, value in stored.items()
        ],
        "reason": reason,
    }


def still_lump_sum(case: Case, stored: dict[str, bool | str]) -> str | None:
    """Why other costs of a job change nothing: with them, too, the lump sum of § 9a EStG is what counts."""
    if case.assessment is None:
        return None
    parameters = load_parameters(case.row.year)
    lump_sum = Euro(str(parameters.get("employment.employee_lump_sum").value))
    beside = parameters.get("employment.union_fees_beside_lump_sum").value == 1
    engine = Engine(changed(case.session, case.row, case.assessment, dict(stored)), trace=False)
    for person in (entity.ref for entity in case.entities if entity.kind == "taxpayer"):
        jobs = case.assessment.sources_of(person, "employment")
        if not any(key.startswith(f"src.{job}.") for job in jobs for key in stored):
            continue
        counted, unions = engine.value("work_expenses", person), engine.value("union_fees", person)
        if max(counted.status, unions.status) > Status.PLACEHOLDER:
            continue
        if counted.value - (unions.value if beside else Euro("0")) == lump_sum:
            return (
                f"Für die Arbeit zählen immer mindestens {euro(lump_sum.betrag)}. "
                "Deine Ausgaben liegen auch damit nicht darüber."
            )
    return None


def questions_block(case: Case) -> QuestionsBlock | None:
    """What the result still needs. The page asks it with the fields of the questionnaire."""
    keys, _ = case.open
    keys = [key for key in keys if not case.hidden(key)]
    return {"kind": "questions", "keys": keys} if keys else None


def deadline_block(case: Case | None, year: int, today: date | None = None) -> DeadlineBlock | None:
    deadline = filing_deadline(year)
    if deadline is None:
        return None

    def day(which: str) -> Day:
        last = deadline[which]
        left = date.fromisoformat(last) - (today or date.today())
        return {"date": last, "days": left.days, "citation": deadline[f"{which}_citation"]}

    kind = case.overview["filing_kind"] if case is not None else None
    must = {"mandatory": True, "application": False}.get(kind) if kind else None
    block: DeadlineBlock = {
        "kind": "deadline",
        "year": year,
        "must": must,
        "last": day("voluntary" if must is False else "mandatory"),
    }
    if must is None:
        block["voluntary"] = day("voluntary")
    return block


def _name(case: Case, ref: str) -> str:
    return case.mask.show(case.name(ref))


# -- what to ask next ----------------------------------------------------------------------------------

MY_RESULT = "Was ist mein Ergebnis?"
MADE_OF = "Wie setzt sich mein Ergebnis zusammen?"
MISSING = "Was fehlt noch?"
UNTIL_WHEN = "Bis wann muss ich abgeben?"
HOME_OFFICE = "Was bringt mir mehr Homeoffice?"
CRAFTSMEN = "Was bringt mir eine Handwerkerrechnung?"
ABOUT_HOME_OFFICE = "Was kann ich beim Homeoffice absetzen?"

# The built-in help answers each of them, see test_assistant_blocks.py.
_NEXT_DONE = {
    "result": (MADE_OF, HOME_OFFICE, CRAFTSMEN, UNTIL_WHEN),
    "breakdown": (MY_RESULT, HOME_OFFICE, CRAFTSMEN, UNTIL_WHEN),
    "compare": (MY_RESULT, MADE_OF, UNTIL_WHEN),
    "try": (MY_RESULT, MADE_OF, UNTIL_WHEN),
    "deadline": (MY_RESULT, HOME_OFFICE, CRAFTSMEN),
}
_NEXT_OPEN = {
    "questions": (UNTIL_WHEN, ABOUT_HOME_OFFICE),
    "breakdown": (MISSING, UNTIL_WHEN),
    "deadline": (MISSING, ABOUT_HOME_OFFICE),
}
MAX_FOLLOWUPS = 3


def _followups(case: Case | None, last: Block) -> list[str]:
    if case is None:
        return (
            ["Muss ich eine Steuererklärung abgeben?", ABOUT_HOME_OFFICE]
            if last["kind"] == "deadline"
            else []
        )
    done = case.overview["settlement"] is not None
    questions = (_NEXT_DONE if done else _NEXT_OPEN).get(last["kind"], ())
    # Trying needs an employer or a business the days belong to.
    works = bool(case.keys_of("src.{source}.home_office_days"))
    return [q for q in questions if q != HOME_OFFICE or works][:MAX_FOLLOWUPS]


def with_followups(case: Case | None, blocks: list[Block], own: Sequence[str] = ()) -> list[Block]:
    """The blocks of one answer: at most one per kind, and as the last one what to ask next.

    `own`: what the answer itself suggests.
    """
    kept = list({block["kind"]: block for block in blocks}.values())[: MAX_BLOCKS - 1]
    questions = list(own) or (_followups(case, kept[-1]) if kept else [])
    return [*kept, {"kind": "followups", "questions": questions}] if questions else kept
