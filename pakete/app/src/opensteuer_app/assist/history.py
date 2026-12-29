"""Which earlier answers a model may read again.

An answer can contain what its writer saw: the built-in help sees the whole case with names, a local model as
well. The server signs every answer together with the case and the access of its writer, and gives a model
only answers whose writer saw nothing that this model may not see. The browser cannot change or invent that.
The key lives as long as the process; after a restart old answers are left out.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from itertools import product
from typing import Any, Protocol

from opensteuer_app.assist.network import Call, Steps
from opensteuer_app.assist.settings import Access

__all__ = ["MAX_TURN_CHARS", "AnswerMarks", "covers"]

MAX_TURN_CHARS = 4000


class _Turn(Protocol):
    @property
    def role(self) -> str: ...
    @property
    def content(self) -> str: ...
    @property
    def mark(self) -> str | None: ...


def covers(reader: Access, writer: Access) -> bool:
    """Whether the reader may see everything the writer saw, each kind of access on its own."""
    return (
        (reader.case_data or not writer.case_data)
        and (reader.sensitive or not writer.sensitive)
        and (writer.masked or not reader.masked)
    )


_EVERY_ACCESS = tuple(Access(*kinds) for kinds in product((False, True), repeat=3))


class AnswerMarks:
    """`case_id` is the random id of the case, which no later case ever gets, or None without a case."""

    def __init__(self) -> None:
        self.renew()

    def renew(self) -> None:
        """No answer signed before is accepted any more."""
        self._key = secrets.token_bytes(32)

    def _sign(self, case_id: str | None, writer: Access, content: str) -> str:
        signed = json.dumps([case_id, writer.case_data, writer.sensitive, writer.masked, content]).encode()
        return hmac.new(self._key, signed, hashlib.sha256).hexdigest()

    def signed(self, events: Steps[dict[str, Any], None], case_id: str | None) -> Steps[dict[str, Any], None]:
        """Adds the answer as a turn of the history to the last event.

        That event brings the access of the writer and how its words were masked. The turn holds the masked
        words: a name put back in for the screen could not be found again once somebody has changed it."""
        text, passages = "", ""
        for event in events:
            if isinstance(event, Call):
                yield event
                continue
            if event["type"] == "restart":
                text = ""
            elif event["type"] == "text":
                text += event["text"]
            elif event["type"] == "passages":
                passages = "\n\n".join(f"{item['title']}\n{item['body']}" for item in event["items"])
            elif event["type"] == "done":
                writer: Access = event["access"]
                content = "\n\n".join(part for part in (text.strip(), passages) if part)
                content = event["hide"](content)[:MAX_TURN_CHARS]
                turn = {
                    "content": content,
                    "case_data": writer.case_data,
                    "sensitive": writer.sensitive,
                    "masked": writer.masked,
                    "mark": self._sign(case_id, writer, content),
                }
                event = {"type": "done", "origin": event["origin"], "turn": turn if content else None}
            yield event

    def readable[T: _Turn](self, history: list[T], case_id: str | None, reader: Access) -> list[T]:
        """The history without answers of unknown origin or with more in them than the reader may see."""
        allowed = [writer for writer in _EVERY_ACCESS if covers(reader, writer)]
        kept: list[T] = []
        for turn in history:
            if turn.role == "user" or any(
                hmac.compare_digest(self._sign(case_id, writer, turn.content), turn.mark or "")
                for writer in allowed
            ):
                kept.append(turn)
            elif kept and kept[-1].role == "user":
                # A question without its answer would be answered again.
                kept.pop()
        return kept
