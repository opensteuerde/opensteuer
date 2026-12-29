"""A made-up model server on this computer: speaks both request formats and records what arrives."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

KEY = "test-key-0123456789"
VARIABLES = ("PROVIDER", "URL", "MODEL", "KEY_FILE", "REGION", "DAILY_LIMIT", "USER_CONFIG")


def chat(
    content: str | None = None, reason: str = "stop", refusal: str | None = None, calls: Any = ()
) -> Any:
    """The events of one chat completion; text arrives in small pieces like from a real model."""
    deltas: list[dict[str, Any]] = [{"content": piece} for piece in pieces(content)]
    if refusal:
        deltas.append({"refusal": refusal})
    for index, (name, arguments) in enumerate(calls):
        raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
        half = len(raw) // 2
        head = {"name": name, "arguments": raw[:half]}
        deltas.append(
            {"tool_calls": [{"index": index, "id": f"c{index}", "type": "function", "function": head}]}
        )
        deltas.append({"tool_calls": [{"index": index, "function": {"arguments": raw[half:]}}]})
    reason = "tool_calls" if calls else reason
    return [
        *({"choices": [{"index": 0, "delta": delta, "finish_reason": None}]} for delta in deltas),
        {"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]},
        "[DONE]",
    ]


def messages(content: str | None = None, reason: str = "end_turn", calls: Any = ()) -> Any:
    """The events of one message in the Anthropic format, with a thinking block in front."""
    events: list[Any] = [
        {"type": "message_start", "message": {"content": []}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "sig"}},
        {"type": "content_block_stop", "index": 0},
        {"type": "ping"},
        {"type": "something_new"},
    ]
    index = 1
    if content is not None:
        events.append(
            {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}}
        )
        for piece in pieces(content):
            delta = {"type": "text_delta", "text": piece}
            events.append({"type": "content_block_delta", "index": index, "delta": delta})
        index += 1
    for name, arguments in calls:
        block = {"type": "tool_use", "id": f"toolu_{index}", "name": name, "input": {}}
        raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
        events.append({"type": "content_block_start", "index": index, "content_block": block})
        for part in (raw[:5], raw[5:]):
            delta = {"type": "input_json_delta", "partial_json": part}
            events.append({"type": "content_block_delta", "index": index, "delta": delta})
        index += 1
    events.append({"type": "message_delta", "delta": {"stop_reason": "tool_use" if calls else reason}})
    return [*events, {"type": "message_stop"}]


def decided(local: Callable[[Any], bool]) -> Any:
    """Stands in for `is_local` without a look at the server."""

    def is_local(provider: Any) -> Any:
        yield from ()
        return local(provider)

    return is_local


def pieces(content: str | None) -> list[str]:
    return [content[i : i + 3] for i in range(0, len(content), 3)] if content else []


class FakeProvider:
    def __init__(self, wire: str) -> None:
        self.wire = wire
        self.requests: list[dict[str, Any]] = []
        self.looks: list[dict[str, Any]] = []
        self.status = 200
        self.delay = 0.0
        self.url = ""
        self.refuses_tools = False
        # Answers in turn; the last one repeats.
        self.replies: list[Any] = [self.answer("  Das ist dein Bruttolohn.  ")]
        # Answers to GET by path.
        self.pages: dict[str, Any] = {}

    def answer(self, content: str | None, *, cut: bool = False) -> Any:
        if self.wire == "anthropic":
            return messages(content, "max_tokens" if cut else "end_turn")
        return chat(content, "length" if cut else "stop")

    def calls(self, *calls: tuple[str, Any], text: str | None = None) -> Any:
        return messages(text, calls=calls) if self.wire == "anthropic" else chat(text, calls=calls)

    def system_of(self, number: int = -1) -> str:
        body = self.requests[number]["body"]
        return body["system"] if self.wire == "anthropic" else body["messages"][0]["content"]

    def results(self, number: int = -1) -> list[str]:
        """What the tools answered, in the request `number`."""
        last = []
        for message in self.requests[number]["body"]["messages"]:
            if message["role"] == "tool":
                last.append(message["content"])
            elif message["role"] == "user" and isinstance(message["content"], list):
                last += [block["content"] for block in message["content"]]
        return last


@contextmanager
def running(wire: str) -> Iterator[FakeProvider]:
    fake = FakeProvider(wire)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.looks.append({"path": self.path, "auth": self.headers.get("Authorization")})
            found = self.path in fake.pages
            self._send(
                fake.status if found else 404, json.dumps(fake.pages.get(self.path, {})), "application/json"
            )

        def do_HEAD(self) -> None:
            self._send(200, "", "text/plain")

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.requests.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "version": self.headers.get("anthropic-version"),
                    "body": body,
                }
            )
            time.sleep(fake.delay)
            if fake.refuses_tools and "tools" in body:
                self._send(400, '{"error": "this model does not support tools"}', "application/json")
                return
            reply = fake.replies.pop(0) if len(fake.replies) > 1 else fake.replies[0]
            if fake.status != 200 or not isinstance(reply, list):
                self._send(fake.status, json.dumps(reply), "application/json")
                return
            lines = [e if isinstance(e, str) else json.dumps(e) for e in reply]
            self._send(200, "".join(f"data: {line}\n\n" for line in lines), "text/event-stream")

        def _send(self, status: int, text: str, kind: str) -> None:
            payload = text.encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except OSError:
                pass  # The client gave up (timeout test).

        def log_message(self, *args: Any) -> None:
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
