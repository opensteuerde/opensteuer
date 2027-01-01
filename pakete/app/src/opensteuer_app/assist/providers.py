"""The language model: who may be called, how a request looks and how the answer streams back.

Two request formats: chat completions (OpenAI, IONOS, Ollama and other compatible servers) and the native
Anthropic Messages API; see the README for the documentation used. One request goes to exactly the chosen
provider; there is no switch to another one, because the user agreed to one recipient. Keys, messages and
error texts of a provider are never logged or returned, only codes. Nothing here sends: every function that
needs an answer yields its `Call` (network.py).
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit

from opensteuer_app.assist import included
from opensteuer_app.assist.network import Call, Steps

__all__ = [
    "OLLAMA_URL",
    "PRESETS",
    "ConfigError",
    "ModelError",
    "Outcome",
    "Preset",
    "Provider",
    "ToolCall",
    "Way",
    "answer_of",
    "endpoint",
    "is_local",
    "is_private_host",
    "list_models",
    "model_id",
    "stream_turn",
]

_log = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11434"
# Set by the browser edition (browser.py): the request then comes from a page, which a provider may refuse.
FROM_BROWSER = False
# API version of the native Anthropic format.
ANTHROPIC_VERSION = "2026-10-21"
TIMEOUT_SECONDS = 60
# A model on the own computer first has to be loaded and reads the question slowly.
LOCAL_TIMEOUT_SECONDS = 300
LIST_TIMEOUT_SECONDS = 15
LOOK_TIMEOUT_SECONDS = 5
# Reasoning models count their thinking against this limit, so it is far above the answer length.
MAX_OUTPUT_TOKENS = 6000
MAX_RESPONSE_BYTES = 4_000_000

ErrorCode = Literal[
    "invalid_key",
    "no_credit",
    "forbidden",
    "model_not_found",
    "limit",
    "overloaded",
    "rejected",
    "unreachable",
    "timeout",
    "no_model_server",
    "offline",
    "browser_refused",
    # Only of a service the host includes (included.py).
    "logged_out",
    "daily_limit",
    "unavailable",
]


class ConfigError(Exception):
    """The configuration cannot be used; `reason` is a code without any configured value."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ModelError(Exception):
    """A request to the provider failed; `code` says how, without any text of the provider."""

    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    # As sent by the model; not yet checked to be JSON.
    arguments: str


@dataclass(frozen=True)
class Outcome:
    """How one turn of the model ended."""

    stop: Literal["end", "tools", "length", "refused"]
    calls: tuple[ToolCall, ...] = ()
    # The turn in the format of the provider, to be sent back unchanged with the results of the tools.
    message: dict[str, Any] = field(default_factory=dict)


class Wire(Protocol):
    """What differs between the two request formats."""

    path: str

    def headers(self, key: str | None) -> dict[str, str]: ...

    def body(
        self, model: str, system: str, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> dict[str, Any]: ...

    def results(self, results: Sequence[tuple[ToolCall, str]]) -> list[dict[str, Any]]: ...

    def read(self, events: Iterator[Any]) -> Steps[str | Outcome, None]: ...


@dataclass(frozen=True)
class ChatCompletions:
    """OpenAI-style chat completions; the name of the token limit differs between providers."""

    token_parameter: str
    path: str = "/v1/chat/completions"

    def headers(self, key: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {key}"} if key else {}

    def body(
        self, model: str, system: str, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            self.token_parameter: MAX_OUTPUT_TOKENS,
            "stream": True,
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parameters": tool["input_schema"],
                    },
                }
                for tool in tools
            ]
        return body

    def results(self, results: Sequence[tuple[ToolCall, str]]) -> list[dict[str, Any]]:
        return [{"role": "tool", "tool_call_id": call.id, "content": text} for call, text in results]

    def read(self, events: Iterator[Any]) -> Steps[str | Outcome, None]:
        text: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        reason, refused = None, False
        for event in events:
            if isinstance(event, Call):
                yield event
                continue
            if event.get("error"):
                raise ModelError("overloaded")
            for choice in event.get("choices") or ():
                delta = choice.get("delta") or {}
                if delta.get("content"):
                    text.append(delta["content"])
                    yield delta["content"]
                refused = refused or bool(delta.get("refusal"))
                for number, part in enumerate(delta.get("tool_calls") or ()):
                    function = part.get("function") or {}
                    call = calls.setdefault(
                        part.get("index", number), {"id": "", "name": "", "arguments": ""}
                    )
                    call["id"] = part.get("id") or call["id"]
                    call["name"] = function.get("name") or call["name"]
                    call["arguments"] += function.get("arguments") or ""
                reason = choice.get("finish_reason") or reason
        found = tuple(
            ToolCall(call["id"] or f"call_{number}", call["name"], call["arguments"])
            for number, call in sorted(calls.items())
        )
        if refused or reason == "content_filter":
            yield Outcome("refused")
        elif reason == "length":
            yield Outcome("length")
        elif found:
            # Some compatible servers end a turn with tool calls as "stop".
            sent = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": c.arguments or "{}"},
                }
                for c in found
            ]
            message = {"role": "assistant", "content": "".join(text) or None, "tool_calls": sent}
            yield Outcome("tools", found, message)
        else:
            yield Outcome("end")


@dataclass(frozen=True)
class AnthropicMessages:
    """The native Messages API: own system field, own headers, a list of content blocks."""

    path: str = "/v1/messages"

    def headers(self, key: str | None) -> dict[str, str]:
        headers = {"anthropic-version": ANTHROPIC_VERSION}
        if key is None:
            return headers
        headers["Authorization"] = f"Bearer {key}"
        if FROM_BROWSER:
            # Without it the API refuses a request that comes from a page.
            headers["anthropic-dangerous-direct-browser-access"] = "true"
        return headers

    def body(
        self, model: str, system: str, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        turns = list(messages)
        # The conversation has to start with a user turn.
        while turns and turns[0]["role"] != "user":
            del turns[0]
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system,
            "messages": turns,
            "stream": True,
        }
        if tools:
            body["tools"] = list(tools)
        return body

    def results(self, results: Sequence[tuple[ToolCall, str]]) -> list[dict[str, Any]]:
        blocks = [{"type": "tool_result", "tool_use_id": call.id, "content": text} for call, text in results]
        return [{"role": "user", "content": blocks}]

    def read(self, events: Iterator[Any]) -> Steps[str | Outcome, None]:
        blocks: dict[int, dict[str, Any]] = {}
        arguments: dict[int, str] = {}
        reason = None
        for event in events:
            if isinstance(event, Call):
                yield event
                continue
            kind = event.get("type")
            if kind == "error":
                raise ModelError("overloaded")
            if kind == "content_block_start":
                blocks[event["index"]] = dict(event["content_block"])
                if text := event["content_block"].get("text"):
                    yield text
            elif kind == "content_block_delta":
                block, delta = blocks[event["index"]], event["delta"]
                if delta["type"] == "text_delta":
                    block["text"] = block.get("text", "") + delta["text"]
                    yield delta["text"]
                elif delta["type"] == "input_json_delta":
                    arguments[event["index"]] = arguments.get(event["index"], "") + delta["partial_json"]
                elif delta["type"] == "thinking_delta":
                    block["thinking"] = block.get("thinking", "") + delta["thinking"]
                elif delta["type"] == "signature_delta":
                    block["signature"] = delta["signature"]
            elif kind == "message_delta":
                reason = event["delta"].get("stop_reason") or reason
        if reason in ("refusal", "schema_enforcement_failed"):
            yield Outcome("refused")
        elif reason in ("max_tokens", "model_context_window_exceeded"):
            yield Outcome("length")
        elif reason == "tool_use":
            calls = []
            for index, block in sorted(blocks.items()):
                if block["type"] != "tool_use":
                    continue
                raw = arguments.get(index, "")
                calls.append(ToolCall(block["id"], block["name"], raw))
                block["input"] = _object(raw)
            content = [block for _, block in sorted(blocks.items())]
            yield Outcome("tools", tuple(calls), {"role": "assistant", "content": content})
        else:
            yield Outcome("end")


def _object(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}", parse_float=Decimal)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


@dataclass(frozen=True)
class Preset:
    wire: Wire
    base_url: str | None
    needs_key: bool = True
    # Only an address on this computer or in the own network.
    local: bool = False


PRESETS: dict[str, Preset] = {
    "local": Preset(ChatCompletions("max_tokens"), OLLAMA_URL, needs_key=False, local=True),
    "openai": Preset(ChatCompletions("max_completion_tokens"), "https://api.openai.com"),
    "anthropic": Preset(AnthropicMessages(), "https://api.anthropic.com"),
    "ionos": Preset(ChatCompletions("max_tokens"), "https://openai.inference.de-txl.ionos.com"),
    "compatible": Preset(ChatCompletions("max_tokens"), None, needs_key=False),
}


@dataclass(frozen=True)
class Provider:
    name: str
    wire: Wire
    # Address without the path of a call.
    base: str
    host: str
    model: str
    region: str | None = None
    daily_limit: int = 200
    key: str | None = field(default=None, repr=False)

    @property
    def url(self) -> str:
        return self.base + self.wire.path


def is_private_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    # Link-local addresses are where cloud hosts keep their metadata service.
    return (address.is_loopback or address.is_private) and not (
        address.is_unspecified or address.is_link_local
    )


def endpoint(address: str, *, local: bool = False) -> tuple[str, str]:
    """(base URL, host) for an address given with or without `/v1` or the path of a call."""
    try:
        parts = urlsplit(address)
        host = parts.hostname
        _ = parts.port
    except ValueError:
        raise ConfigError("invalid_url") from None
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password:
        raise ConfigError("invalid_url")
    if parts.query or parts.fragment:
        raise ConfigError("invalid_url")
    if parts.scheme == "http" and not is_private_host(host):
        raise ConfigError("https_required")
    if local and not is_private_host(host):
        raise ConfigError("not_local")
    return re.sub(r"(/v1)*(/chat/completions|/messages|/models)?/*$", "", address.rstrip("/")), host


def _code_of(status: int) -> ErrorCode:
    codes: dict[int, ErrorCode] = {
        401: "invalid_key",
        402: "no_credit",
        403: "forbidden",
        404: "model_not_found",
        429: "limit",
    }
    if status in codes:
        return codes[status]
    return "overloaded" if status >= 500 else "rejected"


def _code_of_included(status: int) -> ErrorCode:
    """No key or account of the person can be wrong here, only the login and the daily share."""
    codes: dict[int, ErrorCode] = {401: "logged_out", 402: "no_credit", 429: "daily_limit"}
    return codes.get(status, "unavailable")


def _failed(error: Exception) -> ModelError:
    """The code of an answer nobody understands. Only the type is logged, a message may repeat the request."""
    _log.warning("Assistant model answer not understood (%s)", type(error).__name__)
    return ModelError("no_model_server")


def _advance(call: Call) -> Steps[Any, None]:
    """Waits until the call is one step further."""
    yield call
    if call.failure is not None:
        # A server on this computer or in the own network needs no internet.
        inside = is_private_host(urlsplit(call.url).hostname or "")
        raise ModelError("unreachable" if inside and call.failure == "offline" else call.failure)


def _ok(call: Call) -> bool:
    return call.status is not None and 200 <= call.status < 300


def _pieces(call: Call) -> Iterator[Call | bytes]:
    size = 0
    while True:
        yield from _advance(call)
        if call.ended:
            return
        size += len(call.piece)
        if size > MAX_RESPONSE_BYTES:
            raise ValueError("The response is too long")
        yield call.piece


def _body(call: Call) -> Steps[Any, bytes]:
    raw = b""
    for piece in _pieces(call):
        if isinstance(piece, Call):
            yield piece
        else:
            raw += piece
    return raw


def answer_of(call: Call) -> Steps[Any, bytes]:
    """The whole answer to one request; ModelError if it failed."""
    yield from _advance(call)
    if not _ok(call):
        raise (yield from _refused(call))
    return (yield from _body(call))


def _refused(call: Call) -> Steps[Any, ModelError]:
    """The error of an answer that is no success."""
    assert call.status is not None
    _log.warning("Assistant model request failed with status %d", call.status)
    if included.covers(call.url):
        return ModelError(_code_of_included(call.status))
    if FROM_BROWSER and call.status == 401 and b"CORS requests are not allowed" in (yield from _body(call)):
        # Anthropic answers like this when a setting of the account forbids requests from pages.
        return ModelError("browser_refused")
    return ModelError(_code_of(call.status))


def _events(call: Call) -> Iterator[Any]:
    """The JSON objects of a server-sent event stream."""
    data: list[bytes] = []
    rest = b""
    for piece in _pieces(call):
        if isinstance(piece, Call):
            yield piece
            continue
        *lines, rest = (rest + piece).split(b"\n")
        for line in map(bytes.strip, lines):
            if line.startswith(b"data:"):
                data.append(line.removeprefix(b"data:").strip())
            elif not line and data:
                text, data = b"\n".join(data), []
                if text == b"[DONE]":
                    return
                yield json.loads(text, parse_float=Decimal)
    if rest.startswith(b"data:"):
        data.append(rest.removeprefix(b"data:").strip())
    if data and data != [b"[DONE]"]:
        yield json.loads(b"\n".join(data), parse_float=Decimal)


# (name, additions to the body, with tools)
type Way = tuple[str, dict[str, Any], bool]


def _attempts(provider: Provider, tools: Sequence[dict[str, Any]]) -> Sequence[Way]:
    """Ways to ask, the best first."""
    if not tools:
        return [("plain", {}, False)]
    ways: list[Way] = [("tools", {}, True)]
    if provider.name == "openai":
        # Newer reasoning models take tools in chat completions only without reasoning.
        ways.append(("tools_without_reasoning", {"reasoning_effort": "none"}, True))
    return [*ways, ("plain", {}, False)]


# What worked for an address, model and best way, so that a model without tools is not asked in vain again.
_known_way: dict[tuple[str, str, str], str] = {}


def stream_turn(
    provider: Provider,
    system: Callable[[bool], str],
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]],
    ways: Sequence[Way] = (),
    timeout: float | None = None,
) -> Steps[str | Outcome, None]:
    """One turn of the model: pieces of text, then the outcome. ModelError if it failed.

    `system` gives the system prompt with or without tools; a model that refuses tools is asked without.
    `ways` are other ways to ask, `timeout` the seconds without a sign of life."""
    ways = ways or _attempts(provider, tools)
    best = provider.base, provider.model, ways[0][0]
    known = _known_way.get(best)
    if any(name == known for name, _, _ in ways):
        ways = [way for way in ways if way[0] == known]
    if timeout is None:
        timeout = LOCAL_TIMEOUT_SECONDS if is_private_host(provider.host) else TIMEOUT_SECONDS
    try:
        model = yield from model_id(provider)
        for number, (name, extra, with_tools) in enumerate(ways, start=1):
            body = provider.wire.body(model, system(with_tools), messages, tools if with_tools else ())
            # A decimal number in the arguments of a tool goes back as text.
            content = json.dumps({**body, **extra}, ensure_ascii=False, default=str).encode()
            headers = {**provider.wire.headers(provider.key), "Content-Type": "application/json"}
            call = Call("POST", provider.url, headers, content, timeout=timeout)
            yield from _advance(call)
            if call.status in (400, 404, 422, 500, 501) and number < len(ways):
                continue
            if not _ok(call):
                raise (yield from _refused(call))
            _known_way[best] = name
            yield from provider.wire.read(_events(call))
            return
    except ModelError:
        raise
    except Exception as error:
        raise _failed(error) from None


def supports_tools(provider: Provider) -> bool:
    return _known_way.get((provider.base, provider.model, "tools")) != "plain"


# -- models -------------------------------------------------------------------------------------------------

# Models of the same list that cannot hold a conversation, by the words in their names.
_NO_CHAT = re.compile(
    r"embed|whisper|tts|audio|realtime|transcribe|image|dall-e|sora|moderation|rerank|bge-|stable-diffusion|"
    r"flux|speech|babbage|davinci|-instruct-0914",
    re.IGNORECASE,
)


def _get(provider: Provider, path: str, timeout: float, connect: float = 10) -> Steps[Any, Any]:
    headers = provider.wire.headers(provider.key)
    call = Call("GET", provider.base + path, headers, timeout=timeout, connect=connect)
    yield from _advance(call)
    if not _ok(call):
        error = yield from _refused(call)
        raise ModelError("no_model_server") if error.code == "model_not_found" else error
    return json.loads((yield from _body(call)), parse_float=Decimal)


def list_models(provider: Provider) -> Steps[Any, list[dict[str, str]]]:
    """The models the provider offers for this key: `id` and `name`, newest first where it says so."""
    try:
        if provider.name == "local":
            tags = yield from _ollama_tags(provider, LIST_TIMEOUT_SECONDS)
            if tags is not None:
                return [{"id": m["name"], "name": _with_size(m)} for m in tags if not _is_remote(m)]
        query = "?limit=1000" if provider.name == "anthropic" else ""
        found = (yield from _get(provider, f"/v1/models{query}", LIST_TIMEOUT_SECONDS))["data"]
        models = [m for m in found if not _NO_CHAT.search(m["id"])]
        models.sort(key=lambda m: m["created"] if isinstance(m.get("created"), int) else 0, reverse=True)
        return [{"id": m["id"], "name": str(m.get("display_name") or m["id"])} for m in models]
    except ModelError:
        raise
    except Exception as error:
        raise _failed(error) from None


_included_model: dict[str, str] = {}


def model_id(provider: Provider) -> Steps[Any, str]:
    """The name to ask for. An included model is looked up once per start, because the host may change it."""
    if provider.name != included.NAME:
        return provider.model
    if provider.base not in _included_model:
        models = yield from list_models(provider)
        if not models:
            raise ModelError("unavailable")
        _included_model[provider.base] = models[0]["id"]
    return _included_model[provider.base]


def _with_size(model: dict[str, Any]) -> str:
    size = (model.get("details") or {}).get("parameter_size")
    return f"{model['name']} ({size})" if size else str(model["name"])


def _is_remote(model: dict[str, Any]) -> bool:
    """Ollama lists models that run on its own servers beside the installed ones."""
    return bool(model.get("remote_model") or model.get("remote_host"))


def _ollama_tags(
    provider: Provider, timeout: float, connect: float = 10
) -> Steps[Any, list[dict[str, Any]] | None]:
    """The models of an Ollama server, None if another kind of server answers."""
    try:
        return list((yield from _get(provider, "/api/tags", timeout, connect))["models"])
    except ModelError as error:
        if error.code in ("unreachable", "timeout"):
            raise
        return None
    except (ValueError, KeyError, TypeError):
        return None


_known_local: dict[tuple[str, str], bool] = {}


def is_local(provider: Provider) -> Steps[Any, bool]:
    """Whether the model runs on this computer or in the own network, so that no data leaves it.

    A local address is not enough: Ollama passes its cloud models on. If the server cannot be asked, the
    or does not list the model, the answer is no."""
    if not is_private_host(provider.host):
        return False
    known = _known_local.get((provider.base, provider.model))
    if known is not None:
        return known
    if re.search(r"[:-]cloud$", provider.model):
        return False
    try:
        tags = yield from _ollama_tags(provider, LOOK_TIMEOUT_SECONDS, connect=2)
    except ModelError:
        return False
    names = {provider.model, f"{provider.model}:latest"}
    installed = [m for m in tags or () if m.get("name") in names]
    local = tags is None or (bool(installed) and not any(_is_remote(m) for m in installed))
    _known_local[provider.base, provider.model] = local
    return local
