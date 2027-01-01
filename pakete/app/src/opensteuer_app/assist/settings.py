"""Where the model comes from: the environment, or what the user chose in the app.

The choice is one JSON file with mode 0600 beside the database, because it holds the key. The environment
wins (a hosted edition ships its own key), and `OPENSTEUER_ASSISTANT_USER_CONFIG=0` switches the choice in
the app off altogether, so that nobody can make a hosted server call addresses of their choice.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.engine import make_url

from opensteuer_app.assist import device, included
from opensteuer_app.assist.network import Steps
from opensteuer_app.assist.providers import (
    PRESETS,
    AnthropicMessages,
    ChatCompletions,
    ConfigError,
    Provider,
    endpoint,
    is_local,
)

__all__ = [
    "DEFAULT_DAILY_LIMIT",
    "Access",
    "Settings",
    "Speech",
    "Store",
    "Stored",
    "checked_key",
    "draft_provider",
    "settings_file",
]

_log = logging.getLogger(__name__)

DEFAULT_DAILY_LIMIT = 200
MAX_KEY_CHARS = 500


class Speech(BaseModel):
    """One service for the voice interview (speech.py), apart from the language model."""

    model_config = ConfigDict(extra="ignore")

    url: str = ""
    key: str | None = Field(default=None, repr=False)
    voice: str = ""
    # Names of the models; empty: it may not do this.
    listens: str = ""
    speaks: str = ""
    # The address the yes was given for.
    recipient: str = ""


class Stored(BaseModel):
    """The content of the file."""

    model_config = ConfigDict(extra="ignore")

    # Empty: nobody has chosen yet. Then the model of the device answers where there is one.
    provider: str = ""
    url: str = ""
    model: str = ""
    key: str | None = Field(default=None, repr=False)
    # The address the two consents were given for; another recipient needs a new yes.
    recipient: str = ""
    case_data: bool = False
    sensitive: bool = False
    # By the id of the service.
    speech: dict[str, Speech] = {}


@dataclass(frozen=True)
class Access:
    """What the model may see (ADR-0007)."""

    case_data: bool = False
    sensitive: bool = False
    # Names and numbers of people are replaced.
    masked: bool = True


def _env(name: str) -> str:
    return os.environ.get(f"OPENSTEUER_ASSISTANT_{name}", "").strip()


def checked_key(key: str) -> str:
    key = key.strip()
    if not key or len(key) > MAX_KEY_CHARS or not key.isascii() or not key.isprintable() or " " in key:
        raise ConfigError("invalid_key")
    return key


def _read_key(path: Path) -> str:
    try:
        if path.stat().st_mode & 0o077:
            _log.warning("Assistant key file %s is readable by others; run chmod 600 on it", path)
        return checked_key(path.read_text(encoding="ascii"))
    except UnicodeError:
        raise ConfigError("invalid_key") from None
    except OSError:
        raise ConfigError("unreadable_key_file") from None


def _daily_limit() -> int:
    limit = _env("DAILY_LIMIT") or str(DEFAULT_DAILY_LIMIT)
    if not re.fullmatch(r"[0-9]{1,9}", limit):
        raise ConfigError("invalid_daily_limit")
    return int(limit)


# The gateway of the host counts per person too and has the last word.
INCLUDED_PER_DAY = 400


def _included() -> Provider:
    """The model of the host. Its operator stands in for the host name, which is only the one of the page."""
    service = included.current().model
    if service is None:
        raise ConfigError("not_included")
    wire = AnthropicMessages() if service.messages_api else ChatCompletions("max_tokens")
    return Provider(
        included.NAME, wire, service.base, service.operator, service.name, daily_limit=INCLUDED_PER_DAY
    )


def _provider(name: str, url: str, model: str, key: str | None, region: str | None = None) -> Provider:
    preset = PRESETS.get(name)
    if preset is None:
        raise ConfigError("unknown_provider")
    address = url or preset.base_url
    if not address:
        raise ConfigError("missing_url")
    base, host = endpoint(address, local=preset.local)
    if preset.needs_key and key is None:
        raise ConfigError("missing_key")
    return Provider(name, preset.wire, base, host, model, region, _daily_limit(), key)


def draft_provider(name: str, url: str, key: str | None, model: str = "") -> Provider:
    """A provider somebody is about to choose in the app; only `compatible` and `local` take an address."""
    if name == included.NAME:
        if url or key is not None:
            raise ConfigError("fixed_url")
        return _included()
    preset = PRESETS.get(name)
    if url and preset is not None and preset.base_url and not preset.local:
        raise ConfigError("fixed_url")
    return _provider(name, url, model, checked_key(key) if key is not None else None)


def _env_provider() -> Provider:
    """The model from the environment; raises ConfigError if none is (correctly) configured."""
    name = _env("PROVIDER").lower()
    if not name:
        raise ConfigError("missing_provider")
    if name == "off":
        raise ConfigError("off")
    if name not in PRESETS:
        raise ConfigError("unknown_provider")
    if not _env("MODEL"):
        raise ConfigError("missing_model")
    key = None
    if _env("KEY_FILE"):
        key = _read_key(Path(_env("KEY_FILE")))
    elif PRESETS[name].needs_key:
        raise ConfigError("missing_key_file")
    return _provider(name, _env("URL"), _env("MODEL"), key, _env("REGION") or None)


def settings_file(database_url: str) -> Path | None:
    """The file beside a SQLite database, None if there is no such place."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    path = Path(url.database)
    return path.with_name(f"{path.stem}.assistant.json")


class Store:
    def __init__(self, path: Path | None) -> None:
        self._path = path

    @property
    def available(self) -> bool:
        return self._path is not None

    def read(self) -> Stored:
        if self._path is None:
            return Stored()
        try:
            return Stored.model_validate_json(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Stored()
        except (OSError, UnicodeError, ValidationError):
            # Without the content: it may hold a key.
            _log.warning("The assistant settings file cannot be read; the assistant is off")
            return Stored()

    def write(self, stored: Stored) -> None:
        """Replaces the file in one step; it is never readable by others, not even for a moment."""
        assert self._path is not None
        temporary = self._path.with_name(f".{self._path.name}.{secrets.token_hex(4)}")
        handle = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(json.dumps(stored.model_dump()))
            os.replace(temporary, self._path)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise


class Settings:
    """The model in effect and what it may see."""

    def __init__(self, store: Store) -> None:
        self.store = store

    @property
    def from_environment(self) -> bool:
        return any(_env(name) for name in ("PROVIDER", "URL", "MODEL", "KEY_FILE"))

    @property
    def user_config(self) -> bool:
        """Whether people may change anything in the app."""
        return self.store.available and _env("USER_CONFIG").lower() not in ("0", "false", "no", "off")

    def provider(self) -> tuple[Provider | None, str | None]:
        """(model in effect, None) or (None, code why there is none)."""
        try:
            if self.from_environment:
                return _env_provider(), None
            stored = self.store.read()
            if self.user_config and device.possible() and stored.provider in ("", device.NAME):
                return device.PROVIDER, None
            if stored.provider in ("", "off", device.NAME) or not self.user_config:
                raise ConfigError("off")
            if stored.provider == included.NAME:
                provider = _included()
                if stored.recipient != included.recipient(provider.base):
                    raise ConfigError("new_receiver")
                return provider, None
            if not stored.model:
                raise ConfigError("missing_model")
            return _provider(stored.provider, stored.url, stored.model, stored.key), None
        except ConfigError as error:
            if error.reason != "off":
                _log.warning("Assistant model is not used, configuration error: %s", error.reason)
            return None, error.reason

    def access(self, provider: Provider) -> Steps[Any, Access]:
        if provider.name == device.NAME or (yield from is_local(provider)):
            return Access(case_data=True, sensitive=True, masked=False)
        stored = self.store.read()
        if not self.user_config or stored.recipient != included.recipient(provider.base):
            return Access()
        return Access(stored.case_data, stored.case_data and stored.sensitive)

    def choose(self, name: str, url: str, model: str, key: str | None) -> None:
        """Stores another model. A stored key stays only with the address it was entered for."""
        before = self.store.read()
        if name == "off":
            # The key is not needed any more, so it goes as well.
            self.store.write(Stored(provider="off", speech=before.speech))
            return
        if name == device.NAME and device.possible():
            self.store.write(Stored(provider=device.NAME, speech=before.speech))
            return
        key = self.stored_key(name, url) if key is None else key
        provider = draft_provider(name, url, key)
        provider = replace(provider, model=model or provider.model)
        recipient = included.recipient(provider.base)
        same = before.recipient == recipient
        self.store.write(
            Stored(
                provider=name,
                url=url and provider.base,
                model=provider.model,
                key=provider.key,
                recipient=recipient,
                case_data=same and before.case_data,
                sensitive=same and before.sensitive,
                speech=before.speech,
            )
        )

    def stored_key(self, name: str, url: str) -> str | None:
        """The key entered before, if it belongs to this provider and address."""
        before = self.store.read()
        if before.key is None or before.provider != name:
            return None
        try:
            same = _provider(name, url, "", "x").base == _provider(name, before.url, "", "x").base
        except ConfigError:
            return None
        return before.key if same else None

    def consent(self, provider: Provider, *, case_data: bool, sensitive: bool) -> None:
        before = self.store.read()
        self.store.write(
            before.model_copy(
                update={
                    "recipient": included.recipient(provider.base),
                    "case_data": case_data,
                    "sensitive": case_data and sensitive,
                }
            )
        )

    def remove_key(self) -> None:
        self.store.write(self.store.read().model_copy(update={"key": None}))

    def view(self) -> Steps[Any, dict[str, Any]]:
        """What the settings page shows; never the key itself, only whether there is one."""
        provider, reason = self.provider()
        stored = self.store.read()
        look = yield from device.look()
        if provider is not None and provider.name == device.NAME and not look.available:
            provider, reason, stored = None, "off", Stored()
        access = (yield from self.access(provider)) if provider else Access()
        chosen = not self.from_environment and self.user_config
        offered = included.current().model if chosen else None
        return {
            "source": "environment" if self.from_environment else "user",
            "editable": chosen,
            "consent_editable": self.user_config,
            "provider": provider.name if provider else (stored.provider if chosen else "") or "off",
            "model": provider.model if provider else (stored.model if chosen else ""),
            "url": stored.url if chosen else "",
            "host": (provider.host or None) if provider else None,
            "region": provider.region if provider else None,
            "has_key": chosen and stored.key is not None,
            "local": provider is not None and not access.masked,
            "case_data": access.case_data,
            "sensitive": access.sensitive,
            "configured": provider is not None,
            "reason": reason,
            # The model of the device, whatever is chosen: None without one, else why it cannot answer now.
            "device": {"available": look.available, "reason": look.reason}
            if look.available or look.reason
            else None,
            # The model of the host, whatever is chosen; `new` until somebody chose anything.
            "included": {"name": offered.name, "operator": offered.operator, "new": stored.provider == ""}
            if offered
            else None,
        }
