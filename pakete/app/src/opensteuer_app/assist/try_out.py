"""Trying one number out: which questions it fits, how far the slider goes, and what comes out.

The field takes what the catalogue allows. The slider ends where a rule of the year ends the effect, else at
the limit of the catalogue, else at a round number above the stored answer. A model has no say in either.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from steuerkern.geld import geteilt_durch
from steuerkern.parameters import load_parameters

from opensteuer_app import service
from opensteuer_app.assist.blocks import TryBlock, balance_of, result_block
from opensteuer_app.assist.case import Case, Statute
from opensteuer_app.assist.settings import Access
from opensteuer_app.catalogue import Condition, Entry
from opensteuer_app.what_if import what_if

__all__ = ["NEEDS", "asked_to_try", "can_try", "create_router", "named", "slider", "try_block"]

_UNITS = (("Tage", re.compile(r"(^|_)days(_|$)")), ("km", re.compile(r"(^|_)km(_|$)")))
# More days than a rule counts change nothing.
_MOST_DAYS = {"home_office_days": "employment.home_office_max_days"}
# Costs that lower the tax by a share up to a cap: (cap, share in percent).
_CAPPED = {
    "craftsmen_labour": ("reductions.craftsmen_cap", "reductions.household_reduction_rate"),
    "household_services": ("reductions.household_services_cap", "reductions.household_reduction_rate"),
    "household_minijob": ("reductions.household_minijob_cap", "reductions.household_reduction_rate"),
}
# A year of days fits on the slider day by day.
_FINE = Decimal(400)
_LEAST_AMOUNT = Decimal(1000)
_LEAST_NUMBER = Decimal(100)

_ASKS = re.compile(
    r"was (?:wäre|ist|passiert|kommt raus),? (?:wenn|falls)|was (?:bringt|bringen|brächte)|"
    r"wie ?viel (?:bringt|bringen|macht)|lohnt sich"
)
# What people try, in their words. The search of the help is too generous here: a slider for the wrong
# question would show a wrong amount.
QUESTIONS = (
    (re.compile(r"home-?office|zu ?hause arbeit"), "src.{source}.home_office_days"),
    (re.compile(r"arbeitstage|tage[^.?!]*(?:zur arbeit|ins büro|pendel)"), "src.{source}.commuting_days"),
    (re.compile(r"kilometer|\bkm\b|arbeitsweg|weg zur arbeit"), "src.{source}.commuting_km"),
    (re.compile(r"handwerker"), "hh.craftsmen_labour"),
    (re.compile(r"putzhilfe|haushaltshilfe|gärtner"), "hh.household_services"),
    (re.compile(r"(?<!partei)spende"), "hh.donations"),
    (re.compile(r"\bkita\b|tagesmutter|\bhort\b|kinderbetreuung"), "child.{child}.childcare_costs"),
    (re.compile(r"fortbildung|weiterbildung|fachb[uü]ch"), "src.{source}.training_costs"),
    (re.compile(r"bewerbung"), "src.{source}.application_costs"),
    (re.compile(r"rürup"), "tp.{taxpayer}.basic_pension_contributions"),
)
# Without the other one an answer does not count at all.
NEEDS = {
    "src.{source}.commuting_km": "commuting_days",
    "src.{source}.commuting_days": "commuting_km",
}
_MORE = re.compile(r"\bmehr\b|weniger|zusätzlich|\bnoch\b|länger|kürzer|weiter|doppelt")
_NUMBER = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d.,]*\d)|(?<![\d.,])\d+(?![\d.,]*\d)")


def _name(entry: Entry) -> str:
    return entry.key.rpartition(".")[2]


def _unit(entry: Entry) -> str | None:
    if entry.type == "amount":
        return "€"
    if entry.type != "number":
        return None
    return next((unit for unit, pattern in _UNITS if pattern.search(_name(entry))), None)


def _beside(key: str, name: str) -> str:
    """Another question about the same person, employer or child."""
    return f"{key.rpartition('.')[0]}.{name}"


def can_try(case: Case, key: str, entry: Entry) -> bool:
    """Days, kilometres and amounts that somebody can change. What a certificate prints is as it is, and an
    entry of a list or a detail of something the person has not said yes to means nothing alone."""
    if _unit(entry) is None or entry.repeat is not None or entry.screen.startswith("cert_"):
        return False
    if (other := NEEDS.get(entry.key)) and not Decimal(str(case.stored(_beside(key, other)) or 0)):
        return False
    condition = entry.required
    if isinstance(condition, Condition) and condition.equals is not None:
        return case.stored(_beside(key, condition.when)) == condition.equals
    return True


def _round_up(value: Decimal) -> Decimal:
    """The next 1, 2 or 5 with zeros: 60 -> 100, 1300 -> 2000."""
    power = Decimal(1).scaleb(value.adjusted())
    return next(power * n for n in (1, 2, 5, 10) if power * n >= value)


def slider(entry: Entry, year: int, stored: Decimal) -> tuple[Decimal, Decimal]:
    """(end, step) of the slider; it starts at zero."""
    name, parameters = _name(entry), load_parameters(year)

    def value(key: str) -> Decimal:
        return Decimal(str(parameters.get(key).value))

    if name in _MOST_DAYS:
        end = value(_MOST_DAYS[name])
    elif name in _CAPPED:
        cap, share = _CAPPED[name]
        end = geteilt_durch(value(cap) * 100, value(share))
    elif entry.max is not None and Decimal(entry.max) <= _FINE:
        end = Decimal(entry.max)
    else:
        least = _LEAST_AMOUNT if entry.type == "amount" else _LEAST_NUMBER
        end = _round_up(max(2 * stored, least))
        end = min(end, Decimal(entry.max)) if entry.max is not None else end
    end = max(end, stored)
    if end <= _FINE:
        return end.to_integral_value(rounding="ROUND_CEILING"), Decimal(1)
    step = _round_up(geteilt_durch(end, 100))
    return geteilt_durch(end, step).to_integral_value(rounding="ROUND_CEILING") * step, step


def try_block(case: Case, key: str, entry: Entry, start: str | None = None) -> TryBlock | None:
    """None if there is no result yet that could change. `start`: a value the person named."""
    if case.assessment is None:
        return None
    now = balance_of(what_if(case.session, case.row, {}))
    if now is None:
        return None
    stored = case.stored(key)
    value = None if stored is None else str(stored)
    end, step = slider(entry, case.row.year, max(Decimal(value or 0), Decimal(start or 0)))
    return {
        "kind": "try",
        "key": key,
        "question": case.mask.show(case.label(key)),
        "type": "amount" if entry.type == "amount" else "number",
        "unit": _unit(entry) or "",
        "whole": entry.whole,
        "min": entry.min,
        "max": entry.max,
        "end": f"{end:f}",
        "step": f"{step:f}",
        "value": value,
        "start": start if start is not None else (value or "0"),
        "now": str(now.betrag),
    }


def asked_to_try(message: str) -> str | None:
    """The question of the catalogue that "Was wäre, wenn …" or "Was bringt mir …" is about."""
    text = message.lower()
    if not _ASKS.search(text):
        return None
    return next((key for pattern, key in QUESTIONS if pattern.search(text)), None)


def named(entry: Entry, message: str) -> str | None:
    """The one number of the message, if the question takes it."""
    numbers = _NUMBER.findall(message)
    # "10 Tage mehr" is no number of days.
    if len(numbers) != 1 or _MORE.search(message.lower()):
        return None
    try:
        return str(entry.check_value(numbers[0].replace(".", "")))
    except ValueError:
        return None


# -- while somebody tries --------------------------------------------------------------------------------

_OWN_PAGE = Access(case_data=True, sensitive=True, masked=False)


class TryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_id: int
    key: str = Field(max_length=120)
    value: str = Field(max_length=40)


def create_router(session_factory: Callable[[], Session], statute: Statute) -> APIRouter:
    """What the blocks ask while they are used. No model is involved and nothing is stored."""
    router = APIRouter()

    @router.post("/try")
    def try_value(body: TryIn) -> dict[str, str | None]:
        with session_factory() as session:
            row = service.get_assessment(session, body.assessment_id)
            now = balance_of(what_if(session, row, {}))
            then = balance_of(what_if(session, row, {body.key: body.value}))
        known = now is not None and then is not None
        return {
            "then": str(then.betrag) if then is not None else None,
            # Positive: better for the person.
            "difference": str((now - then).betrag) if known else None,
        }

    @router.get("/result")
    def result(assessment_id: int) -> dict[str, Any]:
        """The result block once the last open question was answered in the chat."""
        with session_factory() as session:
            case = Case(session, service.get_assessment(session, assessment_id), _OWN_PAGE, statute)
            return {"block": result_block(case)}

    return router
