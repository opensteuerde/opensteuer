"""`POST /documents/calendar`: what a calendar says about the days of the year, as a proposal.

The file is opened in a child process (calendar_worker.py), sorted by the rules in calendar_days.py and then
forgotten. Neither the file nor a title, place or participant is stored or logged. Errors carry one stable
code as `detail`. See docs/app/e4c-calendar-import.md.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Request
from pydantic import Base64Bytes, BaseModel, ConfigDict, StringConstraints, ValidationError
from starlette.concurrency import run_in_threadpool

from opensteuer_app import documents, service
from opensteuer_app.calendar_days import sort_days
from opensteuer_app.calendar_worker import ZIP_MAGIC
from opensteuer_app.working_days import STATES

__all__ = ["create_router"]

# The file arrives as base64, which is a third longer; the rest of the request is short.
MAX_BODY_BYTES = documents.MAX_BYTES * 4 // 3 + 10_000
_HEAD_BYTES = 1024
_Address = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class _CalendarIn(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    year: int
    state: str
    # Only to recognise the own home and place of work among the places in the calendar.
    home: _Address = ""
    work: _Address = ""
    file: Base64Bytes


def _read(body: _CalendarIn) -> dict[str, Any]:
    head = body.file[:_HEAD_BYTES]
    if not head.startswith(ZIP_MAGIC) and b"BEGIN:VCALENDAR" not in head.upper():
        raise service.Problem(422, "unsupported_type")
    with documents.BUSY:
        output = documents.run_worker(str(body.year), body.file, "calendar_worker")
    if not output:
        # The limits on time and memory ended it.
        raise service.Problem(422, "too_large")
    found = json.loads(output, parse_float=Decimal)
    if found["code"]:
        raise service.Problem(422, found["code"])
    if not found["events"]:
        raise service.Problem(422, "empty_year")
    result = sort_days(found["events"], body.year, body.state, home=body.home, work=body.work)
    return {"unread": found["unread"], **result}


def create_router() -> APIRouter:
    router = APIRouter(prefix="/documents")

    @router.post("/calendar")
    async def calendar(request: Request) -> dict[str, Any]:
        """The days of the year with what the calendar says about them; the client asks for the rest."""
        data = await documents.read_body(request, MAX_BODY_BYTES)
        try:
            body = _CalendarIn.model_validate_json(data)
        except ValidationError:
            raise service.Problem(422, "unsupported_type") from None
        service.catalogue_of(body.year)
        if body.state not in STATES:
            raise service.Problem(422, "state_needed")
        return await run_in_threadpool(_read, body)

    return router
