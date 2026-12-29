"""A server that speaks the format of OpenAI, at home or elsewhere: the person gives its address."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any, Literal

from opensteuer_app.assist import providers
from opensteuer_app.assist.network import Call, Steps
from opensteuer_app.assist.providers import ConfigError, ModelError
from opensteuer_app.assist.speech_providers.base import (
    TIMEOUT_SECONDS,
    Target,
    form,
    post,
    post_json,
    text_of,
)

_LISTENS = re.compile(r"whisper|transcribe|parakeet|voxtral", re.IGNORECASE)
_SPEAKS = re.compile(r"tts|kokoro|piper|speech", re.IGNORECASE)


class Compatible:
    needs: Literal["key", "address", "host"] = "address"
    free = ""

    def address(self, url: str) -> tuple[str, str]:
        if not url:
            raise ConfigError("missing_url")
        return providers.endpoint(url)

    def check(self, target: Target) -> Steps[Any, tuple[str, str]]:
        call = Call("GET", f"{target.base}/v1/models", target.auth, b"", TIMEOUT_SECONDS)
        answer = yield from providers.answer_of(call)
        try:
            names = [str(model["id"]) for model in json.loads(answer, parse_float=Decimal)["data"]]
        except (ValueError, KeyError, TypeError):
            raise ModelError("no_model_server") from None
        listens = next((name for name in names if _LISTENS.search(name)), "")
        speaks = next((name for name in names if _SPEAKS.search(name) and not _LISTENS.search(name)), "")
        return listens, speaks

    def listen(self, target: Target, audio: bytes, kind: str) -> Call:
        fields = {"model": target.listens, "language": "de", "response_format": "json"}
        content_type, content = form(fields, audio, kind, "file")
        return post(target, "/v1/audio/transcriptions", {"Content-Type": content_type}, content)

    def heard(self, answer: bytes) -> str:
        return text_of(answer)

    def speak(self, target: Target, text: str) -> Call:
        voice = target.voice or "alloy"
        body = {"model": target.speaks, "input": text, "voice": voice, "response_format": "mp3"}
        return post_json(target, "/v1/audio/speech", body)
