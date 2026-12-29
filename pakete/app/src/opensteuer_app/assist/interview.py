"""One spoken sentence for several open questions of the voice interview (docs/app/e5h-voice.md).

The model of the assistant says which part of the sentence answers which question (told.py); the values are
read here from the person's own words, and certain.py decides which of them may count without asking back.
What somebody says about themselves is data of the case: a model outside the own network gets it only after
the yes for that, with names masked, and nothing private without the second yes (ADR-0007). Sentences are
neither stored nor logged.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from opensteuer_app import service
from opensteuer_app.assist import device, network
from opensteuer_app.assist.case import Case, Statute
from opensteuer_app.assist.certain import certainty, unused
from opensteuer_app.assist.network import Steps
from opensteuer_app.assist.privacy import is_sensitive
from opensteuer_app.assist.providers import ModelError, Provider
from opensteuer_app.assist.selection import open_question
from opensteuer_app.assist.settings import Access, Settings
from opensteuer_app.assist.told import MAX_QUESTIONS, OpenQuestion, Said, understand

__all__ = ["create_router"]

MAX_SENTENCE_CHARS = 1000
# Names and addresses are typed; a list of countries is too long to be read out to a model.
_NOT_FROM_A_SENTENCE = ("text", "checks", "days")
MAX_OPTIONS = 20

_FULL_ACCESS = Access(case_data=True, sensitive=True, masked=False)
# `understood` is false if no model was asked or none answered.
_NOTHING: dict[str, Any] = {"understood": False, "answers": [], "unused": []}


class SentenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_id: int
    sentence: str = Field(min_length=1, max_length=MAX_SENTENCE_CHARS)
    # The open questions of the step, and of the other steps of the same area.
    screen: list[str] = Field(max_length=60)
    area: list[str] = Field(default=[], max_length=60)
    # The question that was read aloud; None after an open invitation.
    asked: str | None = Field(default=None, max_length=120)


def create_router(
    session_factory: Callable[[], Session],
    statute: Statute,
    settings: Settings,
    check_rate: Callable[[], None],
    allow_today: Callable[[int], bool],
) -> APIRouter:
    router = APIRouter(prefix="/sentence")

    def questions_of(case: Case, body: SentenceIn, access: Access) -> list[OpenQuestion]:
        """The questions the model may see, the one that was asked first."""
        found = []
        for key in dict.fromkeys([*([body.asked] if body.asked else []), *body.screen, *body.area]):
            service.check_key(case.session, case.row, key)
            question = open_question(case, key)
            if (
                question is None
                or question.type in _NOT_FROM_A_SENTENCE
                or len(question.options) > MAX_OPTIONS
            ):
                continue
            if access.sensitive or not case.hidden(key):
                found.append(question)
        return found[:MAX_QUESTIONS]

    def usable(provider: Provider) -> Steps[Any, Access | None]:
        """What the model may see, None if it may not be asked."""
        if provider.name == device.NAME:
            return _FULL_ACCESS if (yield from device.look()).available else None
        access = yield from settings.access(provider)
        return access if access.case_data else None

    def answer(body: SentenceIn, provider: Provider) -> Steps[Any, dict[str, Any]]:
        access = yield from usable(provider)
        if access is None or (not access.sensitive and is_sensitive("", body.sentence)):
            return _NOTHING
        with session_factory() as session:
            row = service.get_assessment(session, body.assessment_id)
            case = Case(session, row, access, statute)
            year, shown = row.year, case.mask.hide(body.sentence) if access.masked else body.sentence
            questions = questions_of(case, body, access)
        if not questions or (provider.name != device.NAME and not allow_today(provider.daily_limit)):
            return _NOTHING
        try:
            found = yield from understand(body.sentence, questions, provider, shown)
        except ModelError:
            return _NOTHING
        spoken = date.today().year
        screen = [question for question in questions if question.key in body.screen]
        answers: list[dict[str, Any]] = []
        kept: list[Said] = []
        with session_factory() as session:
            row = service.get_assessment(session, body.assessment_id)
            for said in found:
                sure = certainty(said, body.sentence, body.asked, screen, questions, year, spoken)
                if sure is None:
                    continue
                try:
                    entry, _ = service.check_key(session, row, said.question.key)
                    value = entry.check_value(said.value)
                except (service.Problem, ValueError):
                    continue
                answers.append({"key": said.question.key, "value": value, "sure": sure})
                kept.append(said)
        return {"understood": True, "answers": answers, "unused": unused(body.sentence, kept)}

    @router.post("")
    async def sentence(body: SentenceIn) -> dict[str, Any]:
        provider, _ = settings.provider()
        if provider is None:
            return _NOTHING
        if provider.name != device.NAME:
            check_rate()
        return await network.result(answer(body, provider))

    return router
