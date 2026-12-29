"""Fish Audio (docs.fish.audio, read on 23 December 2026, the free model on 28 December)."""

from __future__ import annotations

from typing import Any, Literal

from opensteuer_app.assist import included
from opensteuer_app.assist.network import Call, Steps
from opensteuer_app.assist.providers import ConfigError, answer_of
from opensteuer_app.assist.speech_providers.base import (
    TIMEOUT_SECONDS,
    Target,
    form,
    post,
    post_json,
    text_of,
)

URL = "https://api.fish.audio"
HOST = "api.fish.audio"
# Unknown names are not refused but billed as another model, so they are never taken from input.
SPEAKS = "s3-pro"
# The same model without cost, under limits of fair use.
SPEAKS_FREE = "s3-pro-free"
LISTENS = "transcribe-2-pro"
# Without a voice the service takes another one for every sentence. This is "Amelie", made by Fish itself.
VOICE = "b5b77e8422b948efbf13be1e567a406c"


class Fish:
    needs: Literal["key", "address", "host"] = "key"
    free = SPEAKS_FREE

    def address(self, url: str) -> tuple[str, str]:
        if url:
            raise ConfigError("fixed_url")
        return URL, HOST

    def check(self, target: Target) -> Steps[Any, tuple[str, str]]:
        # Every valid key may ask about itself, whatever else it is allowed; it costs nothing.
        path = "/apikey/self"
        yield from answer_of(Call("GET", target.base + path, target.auth, b"", TIMEOUT_SECONDS))
        return LISTENS, SPEAKS

    def listen(self, target: Target, audio: bytes, kind: str) -> Call:
        fields = {"language": "de", "tag_audio_events": "false", "diarize": "false"}
        content_type, content = form(fields, audio, kind, "audio")
        return post(target, "/v1/asr", {"model": target.listens, "Content-Type": content_type}, content)

    def heard(self, answer: bytes) -> str:
        return text_of(answer)

    def speak(self, target: Target, text: str) -> Call:
        body = {
            "text": text,
            "format": "mp3",
            "language": "de",
            "latency": "balanced",
            "reference_id": target.voice or VOICE,
        }
        return post_json(target, "/v1/tts", body, {"model": target.speaks})


class IncludedFish(Fish):
    """The same service through the gateway of the host, which adds its own key (assist/included.py)."""

    needs: Literal["key", "address", "host"] = "host"

    def address(self, url: str) -> tuple[str, str]:
        if url:
            raise ConfigError("fixed_url")
        service = included.current().speech
        if service is None:
            raise ConfigError("not_included")
        # Not the host name: a gateway on this computer still sends everything on.
        return service.base, service.operator
