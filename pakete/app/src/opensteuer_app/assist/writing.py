"""One small JSON object from the chosen model, whoever it is: the device, a server at home or a provider.

For answers somebody waits for while talking: the time for the whole answer is short, and a model that thinks
is asked to think little. The form is asked for in the way each provider documents; a server that refuses it
is asked in plain words, and what worked is remembered (providers.py).
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from opensteuer_app.assist.network import Call, Steps
from opensteuer_app.assist.providers import (
    AnthropicMessages,
    ChatCompletions,
    ModelError,
    Outcome,
    Provider,
    Way,
    stream_turn,
)

__all__ = ["write_object"]

# The page waits six seconds and then goes on by itself.
TIMEOUT_SECONDS = 6
# The object has some hundred tokens; the rest is for models that count their thinking.
MAX_TOKENS = 1500
ONLY_JSON = "Antworte nur mit einem JSON-Objekt nach diesem Schema, ohne weiteren Text:\n"


def _ways(provider: Provider, schema: dict[str, Any]) -> Sequence[Way]:
    if isinstance(provider.wire, AnthropicMessages):
        form = {"type": "json_schema", "schema": schema}
        limit: dict[str, Any] = {"max_tokens": MAX_TOKENS}
        return [
            ("json_quick", {**limit, "output_config": {"effort": "low", "format": form}}, False),
            ("json", {**limit, "output_config": {"format": form}}, False),
            ("json_in_words", limit, False),
        ]
    assert isinstance(provider.wire, ChatCompletions)
    limit = {provider.wire.token_parameter: MAX_TOKENS}
    asked = {
        **limit,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        },
    }
    quick: list[Way] = [("json_quick", {**asked, "reasoning_effort": "low"}, False)]
    return [
        *(quick if provider.name == "openai" else []),
        ("json", asked, False),
        ("json_in_words", limit, False),
    ]


def write_object(
    provider: Provider, instructions: str, prompt: str, schema: dict[str, Any]
) -> Steps[Any, dict[str, Any]]:
    """The object the model wrote, not yet checked against anything. ModelError if there is none in time."""
    end = time.monotonic() + TIMEOUT_SECONDS
    system = f"{instructions}{ONLY_JSON}{json.dumps(schema, ensure_ascii=False)}\n"
    text: list[str] = []
    done = False
    messages = [{"role": "user", "content": prompt}]
    ways = _ways(provider, schema)
    for piece in stream_turn(provider, lambda _: system, messages, (), ways, TIMEOUT_SECONDS):
        if time.monotonic() > end:
            raise ModelError("timeout")
        if isinstance(piece, Call):
            yield piece
        elif isinstance(piece, Outcome):
            done = piece.stop == "end"
        else:
            text.append(piece)
    written = "".join(text)
    try:
        found = json.loads(written[written.find("{") : written.rfind("}") + 1], parse_float=Decimal)
    except ValueError:
        found = None
    if not done or not isinstance(found, dict):
        raise ModelError("rejected")
    return found
