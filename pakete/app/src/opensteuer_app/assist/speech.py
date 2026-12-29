"""Speech for the voice interview (docs/app/e5h-voice.md): sound to text, text to sound at a chosen service.

The services are the adapters of `speech_providers`; nothing here knows one of them. Everything is off until
somebody chooses it, each service has a key of its own, and one outside the own network only works after a
yes that belongs to its address (ADR-0007). Sound and texts pass through; nothing is stored or logged. The
page has better ways of its own (the device, the browser), so nothing here is needed for the interview.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from opensteuer_app import service
from opensteuer_app.assist import included, network, providers
from opensteuer_app.assist.network import Steps
from opensteuer_app.assist.privacy import is_sensitive, sensitive_patterns
from opensteuer_app.assist.providers import ConfigError, ModelError
from opensteuer_app.assist.settings import Settings, Speech, checked_key
from opensteuer_app.assist.speech_providers import ADAPTERS, Adapter, Target

__all__ = ["create_router"]

MAX_AUDIO_BYTES = 5_000_000
MAX_TEXT_CHARS = 1000
_AUDIO = re.compile(r"audio/(webm|ogg|mp4|mpeg|wav)\b")


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpeechIn(_Body):
    # None: the key stored before.
    key: str | None = Field(default=None, max_length=1000, repr=False)
    # Only for a service that needs an address.
    url: str = Field(default="", max_length=500)
    # Id of a voice at the service; empty: its usual voice.
    voice: str = Field(default="", max_length=64, pattern="^[0-9A-Za-z_-]*$")
    listen: bool
    speak: bool
    # What is said or read aloud may go to the service; not asked for one in the own network.
    agreed: bool = False


class SayIn(_Body):
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


def _adapter(provider: str) -> Adapter:
    try:
        return ADAPTERS[provider]
    except KeyError:
        raise service.Problem(404, "Unknown service for speech") from None


def _target(provider: str, stored: Speech) -> Target | None:
    """The service as it was agreed to; None if it was not chosen or the yes was for another address."""
    if not (stored.listens or stored.speaks):
        return None
    adapter = ADAPTERS[provider]
    try:
        base, host = adapter.address(stored.url)
    except ConfigError:
        return None
    if adapter.needs == "key" and stored.key is None:
        return None
    target = Target(base, host, stored.key, stored.voice, stored.listens, stored.speaks)
    return target if target.local or stored.recipient == included.recipient(base) else None


def _spoken(adapter: Adapter, target: Target, text: str) -> Steps[Any, bytes]:
    """A sentence as sound, without credit with the free model of the same service."""
    try:
        return (yield from providers.answer_of(adapter.speak(target, text)))
    except ModelError as error:
        if error.code != "no_credit" or not adapter.free:
            raise
    return (yield from providers.answer_of(adapter.speak(replace(target, speaks=adapter.free), text)))


def _view(settings: Settings) -> dict[str, Any]:
    offered = settings.user_config
    known = settings.store.read().speech if offered else {}
    found: dict[str, Any] = {}
    host = included.current().speech
    for provider in ADAPTERS if offered else ():
        if provider == included.NAME and host is None:
            continue
        stored = known.get(provider, Speech())
        target = _target(provider, stored)
        found[provider] = {
            "host": target.host if target else None,
            "local": target is not None and target.local,
            "listens": target is not None and bool(target.listens),
            "speaks": target is not None and bool(target.speaks),
            "has_key": stored.key is not None,
            "url": stored.url,
            "voice": stored.voice,
        }
        if provider == included.NAME and host is not None:
            found[provider]["operator"] = host.operator
    return {"offered": offered, "providers": found}


def create_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/speech")

    def keep(provider: str, chosen: Speech | None) -> None:
        stored = settings.store.read()
        others = {name: speech for name, speech in stored.speech.items() if name != provider}
        speech = others if chosen is None else {**others, provider: chosen}
        settings.store.write(stored.model_copy(update={"speech": speech}))

    def ready(provider: str) -> Target:
        _adapter(provider)
        stored = settings.store.read().speech.get(provider)
        target = _target(provider, stored) if stored is not None and settings.user_config else None
        if target is None:
            raise service.Problem(403, "This service for speech is not chosen")
        return target

    @router.get("")
    def status() -> dict[str, Any]:
        return _view(settings)

    @router.put("/{provider}")
    async def choose(provider: str, body: SpeechIn) -> dict[str, Any]:
        """Stores a key and a yes, after a request without cost has shown that the service answers."""
        adapter = _adapter(provider)
        if not settings.user_config:
            raise service.Problem(403, "Speech is set up by the operator")
        before = settings.store.read().speech.get(provider, Speech())
        url = body.url.strip()
        try:
            base, host = adapter.address(url)
            # A key goes nowhere but to the address it was given for.
            kept = before.key if before.url == url else None
            key = checked_key(body.key) if body.key is not None else kept
            if adapter.needs == "host" and key is not None:
                raise ConfigError("fixed_url")
            if adapter.needs == "key" and key is None:
                raise ConfigError("missing_key")
            target = Target(base, host, key)
            if not target.local and not body.agreed:
                raise ConfigError("not_agreed")
            listens, speaks = await network.result(adapter.check(target))
        except (ConfigError, ModelError) as error:
            raise service.Problem(422, error.args[0]) from None
        if body.listen and not listens:
            raise service.Problem(422, "cannot_listen")
        if body.speak and not speaks:
            raise service.Problem(422, "cannot_speak")
        chosen = Speech(
            url=url,
            key=key,
            voice=body.voice,
            listens=listens if body.listen else "",
            speaks=speaks if body.speak else "",
            recipient=included.recipient(base),
        )
        keep(provider, chosen)
        return _view(settings)

    @router.delete("/{provider}")
    def forget(provider: str) -> dict[str, Any]:
        """Takes back the yes and removes the key."""
        _adapter(provider)
        if settings.user_config:
            keep(provider, None)
        return _view(settings)

    @router.get("/private/{year}")
    def private(year: int) -> dict[str, list[str]]:
        """Questions and topics that need the second yes before anything about them leaves the device."""
        catalogue = service.catalogue_of(year)
        topics = [
            topic.id
            for topic in catalogue.topics
            if topic.group == "health"
            or is_sensitive(
                topic.id, catalogue.topic_texts[topic.id].label, catalogue.topic_texts[topic.id].hint
            )
        ]
        return {"questions": sorted(sensitive_patterns(year)), "topics": topics}

    @router.post("/{provider}/listen")
    async def listen(provider: str, request: Request) -> dict[str, str]:
        """The words in a recording of one answer; the body is the sound itself."""
        target = ready(provider)
        if not target.listens:
            raise service.Problem(403, "This service may not listen")
        kind = _AUDIO.match(request.headers.get("content-type", ""))
        if kind is None:
            raise service.Problem(415, "Not a sound format")
        audio = b""
        async for piece in request.stream():
            audio += piece
            if len(audio) > MAX_AUDIO_BYTES:
                raise service.Problem(413, "The recording is too long")
        if not audio:
            raise service.Problem(422, "The recording is empty")
        adapter = ADAPTERS[provider]
        answer = await _asked(providers.answer_of(adapter.listen(target, audio, kind.group(0))))
        try:
            return {"text": adapter.heard(answer)[:MAX_TEXT_CHARS]}
        except ModelError as error:
            raise service.Problem(502, error.code) from None

    @router.post("/{provider}/speak")
    async def speak(provider: str, body: SayIn) -> Response:
        target = ready(provider)
        if not target.speaks:
            raise service.Problem(403, "This service may not speak")
        sound = await _asked(_spoken(ADAPTERS[provider], target, body.text))
        return Response(sound, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    async def _asked(steps: Steps[Any, bytes]) -> bytes:
        try:
            return await network.result(steps)
        except ModelError as error:
            raise service.Problem(502, error.code) from None
        except ValueError:
            raise service.Problem(502, "no_model_server") from None

    return router
