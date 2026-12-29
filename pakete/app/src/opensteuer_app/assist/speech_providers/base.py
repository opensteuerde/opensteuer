"""What the voice interview needs from a service that listens or speaks. Each is one file beside this."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from secrets import token_hex
from typing import Any, Literal, Protocol

from opensteuer_app.assist.network import Call, Steps
from opensteuer_app.assist.providers import ModelError, is_private_host

TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Target:
    """Where a request goes. An adapter gets nothing else to know about the settings."""

    base: str
    host: str
    key: str | None = field(default=None, repr=False)
    # Id of a voice at the service; empty: its usual voice.
    voice: str = ""
    # Names of the models, as `check` found them.
    listens: str = ""
    speaks: str = ""

    @property
    def local(self) -> bool:
        return is_private_host(self.host)

    @property
    def auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}


class Adapter(Protocol):
    @property
    def needs(self) -> Literal["key", "address", "host"]:
        """What nobody can use it without. A key for an address is optional; `host`: only where the host
        of the page offers it, and then nothing is entered (assist/included.py)."""

    @property
    def free(self) -> str:
        """Model that still reads aloud when the credit is used up; empty: there is none."""

    def address(self, url: str) -> tuple[str, str]:
        """(base URL, host); ConfigError if the address is wrong or not to be chosen."""

    def check(self, target: Target) -> Steps[Any, tuple[str, str]]:
        """Whether the key works, without cost: the models for listening and speaking, or empty."""

    def listen(self, target: Target, audio: bytes, kind: str) -> Call:
        """The request for the words in a recording."""

    def heard(self, answer: bytes) -> str: ...

    def speak(self, target: Target, text: str) -> Call:
        """The request for a sentence as mp3."""


def form(fields: dict[str, str], audio: bytes, kind: str, name: str) -> tuple[str, bytes]:
    """(content type, body) of a form with one sound file."""
    boundary = token_hex(16)
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    ]
    extension = kind.removeprefix("audio/")
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="answer.{extension}"\r\n'
    parts += [f"{head}Content-Type: {kind}\r\n\r\n".encode(), audio, f"\r\n--{boundary}--\r\n".encode()]
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


def text_of(answer: bytes) -> str:
    """The words of an answer like `{"text": "..."}`."""
    try:
        content = json.loads(answer, parse_float=Decimal)
    except ValueError:
        content = None
    text = content.get("text") if isinstance(content, dict) else None
    if not isinstance(text, str):
        raise ModelError("no_model_server")
    # Marks such as <|speaker:0|> are no words.
    return re.sub(r"<\|[^|]*\|>", " ", text).strip()


def post(target: Target, path: str, headers: dict[str, str], content: bytes) -> Call:
    return Call("POST", target.base + path, {**target.auth, **headers}, content, TIMEOUT_SECONDS)


def post_json(target: Target, path: str, body: dict[str, Any], headers: dict[str, str] | None = None) -> Call:
    content = json.dumps(body, ensure_ascii=False).encode()
    return post(target, path, {**(headers or {}), "Content-Type": "application/json"}, content)
