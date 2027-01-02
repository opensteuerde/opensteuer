"""The checked answer to a question: what was worked out from its numbers, then the guides that fit, each with
the paragraph it rests on."""

from __future__ import annotations

from dataclasses import dataclass

from opensteuer_app.assist.blocks import TopicsBlock, TopicView
from opensteuer_app.assist.guides import Guide, matching
from opensteuer_app.assist.knowledge import Passage
from opensteuer_app.assist.law import law_view
from opensteuer_app.assist.said import Said
from opensteuer_app.assist.worked import Row, Topic, work_out
from opensteuer_app.explanations import amount_text

__all__ = ["Checked", "checked_answer", "passages_of"]

STILL_MISSING = "Das fehlt mir noch: "
MAX_NEXT = 3


@dataclass(frozen=True)
class Checked:
    # The sentence that answers.
    lead: str
    # Everything in words, for the voice, the history and clients without blocks.
    text: str
    # None: the sentence is all there is to say.
    block: TopicsBlock | None
    open: tuple[str, ...]
    next: tuple[str, ...]
    guides: tuple[Guide, ...]
    worked: bool


def _signed(row: Row) -> str:
    amount = amount_text(abs(row.amount))
    return f"\u2212\u00a0{amount}" if row.amount < 0 else amount


def _view(topic: Topic, year: int) -> TopicView:
    steps = topic.steps
    return {
        "title": topic.title,
        "text": topic.text,
        "rows": [{"label": r.label, "how": r.how, "amount": _signed(r)} for r in topic.rows],
        "total": {"label": topic.total.label, "how": topic.total.how, "amount": _signed(topic.total)}
        if topic.total
        else None,
        "steps": {"title": steps.title, "ordered": steps.ordered, "items": list(steps.items)}
        if steps
        else None,
        "form": topic.form,
        "law": [law_view(citation, year, topic.source) for citation in topic.law],
    }


def _in_words(topic: Topic) -> str:
    lines = [topic.title, topic.text] if topic.text else []
    for row in (*topic.rows, *((topic.total,) if topic.total else ())):
        lines.append(f"- {row.label}: {_signed(row)}{f' ({row.how})' if row.how else ''}")
    if topic.steps:
        lines.append(f"{topic.steps.title}:")
        lines += [f"- {item}" for item in topic.steps.items]
    if topic.form:
        lines.append(f"Eintragen: {topic.form}")
    if topic.law:
        lines.append(f"Rechtsgrundlage: {', '.join(topic.law)}")
    return "\n".join(line for line in lines if line)


def _left_out(message: str, answer: str) -> str:
    amounts = [amount_text(n.value) for n in Said(message).numbers if n.unit == "eur"]
    return " und ".join(dict.fromkeys(a for a in amounts if a not in answer))


def checked_answer(message: str, year: int) -> Checked | None:
    only = next((guide for guide in matching(message, year) if guide.alone), None)
    worked = [] if only else work_out(message, year)
    covered = {name for answer in worked for name in answer.covers}
    guides = [g for g in matching(message, year, near=bool(worked)) if g.id not in covered]
    if not worked and not guides:
        return None
    topics = [topic for answer in worked for topic in answer.topics]
    leads = [answer.lead for answer in worked]
    for guide in guides:
        # The first one is the answer itself.
        text = guide.text if leads else ""
        if not leads:
            leads.append(guide.text)
        if text or guide.law or guide.steps:
            law = (guide.law,) if guide.law else ()
            topics.append(Topic(guide.title, text, law, steps=guide.steps, source=guide.source))
    lead = " ".join(leads)
    missing = " ".join(answer.missing for answer in worked if answer.missing) or None
    if worked and (left := _left_out(message, " ".join([lead, *map(_in_words, topics)]))):
        # A number nobody used is said, so that the sum does not look complete.
        missing = f"{missing or ''} Nicht eingerechnet habe ich {left}.".strip()
    parts = [lead, *map(_in_words, topics), *([STILL_MISSING + missing] if missing else [])]
    following = [q for answer in worked for q in answer.next] + [q for guide in guides for q in guide.next]
    return Checked(
        lead=lead,
        text="\n\n".join(parts),
        block={"kind": "topics", "topics": [_view(topic, year) for topic in topics], "missing": missing}
        if topics
        else None,
        open=tuple(
            dict.fromkeys(
                [key for answer in worked for key in answer.open]
                + [g.open for g in guides if g.open is not None]
            )
        ),
        next=tuple(dict.fromkeys(following))[:MAX_NEXT],
        guides=tuple(guides),
        worked=bool(worked),
    )


def passages_of(message: str, year: int) -> list[Passage]:
    """The same as evidence for a model, which then only has to put it into words."""
    answer = checked_answer(message, year)
    if answer is None or answer.block is None or not answer.block["topics"][0]["law"]:
        return []
    first = answer.block["topics"][0]
    law, title = first["law"][0], f"Geprüfte Antwort: {first['title']}"
    return [Passage("guide", "checked", title, answer.text, law["citation"], law["url"])]
