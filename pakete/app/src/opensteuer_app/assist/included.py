"""What the host of the browser edition offers without a key: a language model and a speech service.

The page reads the entry `included` of `/host.json` and hands it over (docs/app/e5e-browser-edition.md,
"Included services"). Both are paths of a gateway on the origin of the page, guarded by the cookie of its
login. Nobody can enter one, and neither the server edition nor the native app calls `offer`, so nothing is
offered there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

__all__ = ["NAME", "Offer", "Service", "covers", "current", "offer", "recipient"]

# The provider and the speech service have the same id.
NAME = "included"
_PATH = re.compile(r"(?:/[A-Za-z0-9_-]+)+")
_MAX_TEXT = 80


@dataclass(frozen=True)
class Service:
    base: str
    # Who gets what is sent, as the person is told.
    operator: str
    name: str = ""
    # The model speaks the Messages API of Anthropic instead of chat completions.
    messages_api: bool = False


@dataclass(frozen=True)
class Offer:
    model: Service | None = None
    speech: Service | None = None


_offer = Offer()


def current() -> Offer:
    return _offer


def _service(origin: str, entry: Any) -> Service | None:
    """None for anything but a path on the own origin with a named operator."""
    if not isinstance(entry, dict):
        return None
    path, operator, name = (entry.get(field, "") for field in ("path", "operator", "name"))
    if not all(isinstance(text, str) and len(text) <= _MAX_TEXT for text in (path, operator, name)):
        return None
    if not _PATH.fullmatch(path) or not operator.strip():
        return None
    return Service(origin + path, operator.strip(), name.strip(), entry.get("format") == "anthropic")


def offer(origin: str, entry: Any) -> None:
    """Replaces what is offered; `entry` is the content of `included`, None without one."""
    global _offer
    found = entry if isinstance(entry, dict) else {}
    _offer = Offer(_service(origin, found.get("model")), _service(origin, found.get("speech")))


def covers(url: str) -> bool:
    services = (_offer.model, _offer.speech)
    return any(service is not None and url.startswith(f"{service.base}/") for service in services)


def recipient(base: str) -> str:
    """What a yes belongs to: the address, and here also who is behind it, which the address does not say."""
    for service in (_offer.model, _offer.speech):
        if service is not None and service.base == base:
            return f"{base} {service.operator}"
    return base
