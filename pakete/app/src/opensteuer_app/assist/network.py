"""Requests to a model server, apart from the sending.

The code that asks a model builds a `Call`, yields it whenever it has to wait, and finds the next part of the
answer in it when it goes on. Everything else it yields is its result. Who sends decides the edition: `result`
and `stream` below use httpx in a thread; the browser edition replaces both, because Python has no sockets
there and the page sends with `fetch` (browser.py). What is asked and how an answer is checked is the same.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Generator, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from typing import Any, Literal

import anyio.to_thread
import httpx

__all__ = ["Call", "Failure", "Steps", "finish", "result", "stream"]

_log = logging.getLogger(__name__)

# Only the browser edition can tell that the device is offline.
Failure = Literal["timeout", "unreachable", "offline"]


@dataclass(eq=False)
class Call:
    """One request. Each time it is yielded it gets one step further: first `status`, then piece by piece."""

    method: str
    url: str
    # May hold the key.
    headers: dict[str, str] = field(repr=False)
    content: bytes = field(default=b"", repr=False)
    # Seconds without a sign of life.
    timeout: float = 60
    connect: float = 10
    status: int | None = None
    failure: Failure | None = None
    piece: bytes = field(default=b"", repr=False)
    ended: bool = False


type Steps[T, R] = Generator[Call | T, None, R]


class _Direct:
    """Sends with httpx; the next call or `close` ends the one before."""

    def __init__(self) -> None:
        self._call: Call | None = None
        self._pieces: Iterator[bytes] = iter(())
        self._open = ExitStack()

    def advance(self, call: Call) -> None:
        try:
            if call is self._call:
                piece = next(self._pieces, None)
                call.piece, call.ended = piece or b"", piece is None
                return
            self.close()
            self._call = call
            client = self._open.enter_context(
                httpx.Client(
                    timeout=httpx.Timeout(call.timeout, connect=min(call.connect, call.timeout)),
                    # Plain http goes to the local network only and must not take a detour through a proxy.
                    trust_env=call.url.startswith("https:"),
                    follow_redirects=False,
                )
            )
            sent = client.stream(call.method, call.url, headers=call.headers, content=call.content)
            response = self._open.enter_context(sent)
            self._pieces = response.iter_bytes()
            call.status = response.status_code
        except Exception as error:
            # Only the type is logged: a message may repeat headers or the request.
            _log.warning("Assistant model request failed (%s)", type(error).__name__)
            call.failure = "timeout" if isinstance(error, httpx.TimeoutException) else "unreachable"

    def close(self) -> None:
        self._open.close()


def _direct[T](steps: Steps[T, Any]) -> Iterator[T]:
    direct = _Direct()
    try:
        for step in steps:
            if isinstance(step, Call):
                direct.advance(step)
            else:
                yield step
    finally:
        direct.close()


def finish[R](steps: Steps[Any, R]) -> R:
    """Runs to the end and returns what the steps return."""
    returned: list[R] = []

    def whole() -> Steps[Any, None]:
        returned.append((yield from steps))

    for _ in _direct(whole()):
        pass
    return returned[0]


async def result[R](steps: Steps[Any, R]) -> R:
    return await anyio.to_thread.run_sync(finish, steps)


def stream(steps: Steps[str, None]) -> Iterator[str] | AsyncIterator[str]:
    return _direct(steps)
