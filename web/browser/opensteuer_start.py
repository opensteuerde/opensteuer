"""First Python code of the browser edition: what only Pyodide needs.

It runs up to `settle` when the edition is built. A start goes on from the picture of the memory at that point
(snapshot.mjs) and begins with `awake`.
"""

from __future__ import annotations

import json
import random
import sys
from types import ModuleType
from typing import Any

# anyio imports the sub-interpreters of Python 3.14, which Pyodide does not have. Nothing here uses them.
_missing = ModuleType("concurrent.interpreters")
_missing.ExecutionFailed = type("ExecutionFailed", (Exception,), {})  # type: ignore[attr-defined]
_missing.create = None  # type: ignore[attr-defined]
sys.modules["concurrent.interpreters"] = _missing

from opensteuer_app import browser  # noqa: E402
from opensteuer_app.assist import included, network  # noqa: E402
from opensteuer_app.catalogue import available_years  # noqa: E402
from pyodide.ffi import to_js  # noqa: E402

browser.prepare()


class Sender:
    """The page as the sender of a request to a model (src/browser/send.ts)."""

    def __init__(self, link: Any) -> None:
        self._link = link

    async def open(self, call: network.Call) -> int | str:
        headers = json.dumps(call.headers)
        return await self._link.open(call.method, call.url, headers, to_js(call.content), call.timeout)

    async def next(self) -> bytes | str | None:
        piece = await self._link.next()
        return piece if piece is None or isinstance(piece, str) else piece.to_bytes()

    def close(self) -> None:
        self._link.close()


class Device(browser.Device):
    """The same with bytes that arrive as objects of JavaScript."""

    def load(self, database: Any, rules: Any) -> None:
        self.open(*(part and part.to_bytes() for part in (database, rules)))

    def load_backup(self, packed: Any) -> None:
        self.restore(packed.to_bytes())

    def offer(self, origin: str, entry: str) -> None:
        """What the host includes, as the page read it in host.json; JSON."""
        included.offer(origin, json.loads(entry, parse_float=str))

    async def ask(self, method: str, target: str, kind: str, body: Any, opened: Any, link: Any) -> Any:
        """`link` sends for the assistant; with `link.piece` the body goes there while it is written."""

        def on_piece(status: int, headers: list[tuple[str, str]], piece: bytes) -> None:
            link.piece(status, json.dumps(headers), to_js(piece))

        streams = on_piece if link and link.streams else None
        content, sender = opened and opened.to_bytes(), link and Sender(link)
        return await self.request(method, target, kind, body.to_bytes(), content, sender, streams)

    def open_document(self, kind: str, data: Any) -> bytes:
        return browser.open_document(kind, data.to_bytes())


_ready: Device | None = None


# An invented employee. The answers do not matter, they only take the program through a first run.
_EXAMPLE = {
    "add": [
        {"kind": "taxpayer", "id": "a", "label": "Kim"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
    ],
    "facts": [
        {"key": key, "value": value}
        for key, value in {
            "tp.a.birth_date": "1990-01-01",
            "tp.a.church_member": False,
            "tp.a.health_cost_support": True,
            "src.s1.gross_wage": "51266",
            "src.s1.wage_tax": "10000",
            "src.s1.tax_class": "1",
        }.items()
    ],
}


async def settle() -> None:
    """What is the same at every start: the app built, the rules read, each view asked once.

    Only for the two latest years: every year more is another megabyte to load for everybody, and reading it
    takes a second when it is needed. compile.mjs has checked all of them.
    """
    global _ready
    device = Device("/data")

    async def ask(method: str, path: str, content: Any = None) -> Any:
        sent = b"" if content is None else json.dumps(content).encode()
        status, _, body = await device.request(method, path, "application/json", sent)
        if status >= 300:
            raise RuntimeError(f"{path} {status}: {body.decode()}")
        return json.loads(body, parse_float=str)

    household = (await ask("POST", "/households", {"name": "Kim"}))["id"]
    for year in available_years()[-2:]:
        case = (
            await ask("POST", f"/households/{household}/assessments", {"year": year, "filing": "single"})
        )["id"]
        await ask("POST", f"/assessments/{case}/changes", _EXAMPLE)
        for view in ("", "/facts", "/result", "/overview", "/forms", "/filing", "/export"):
            await ask("GET", f"/assessments/{case}{view}")
        for part in ("catalogue", "advice", "explanations"):
            await ask("GET", f"/{part}/{year}")
    for path in (
        "/disclaimer",
        "/access",
        "/households",
        f"/households/{household}/assessments",
        "/catalogue",
    ):
        await ask("GET", path)
    # Nothing of the example stays, and no file is open that a start would not find.
    device.open(None, None)
    device.rest()
    _ready = device


def awake() -> Device:
    """The device of the picture, to be loaded first. Chance belongs to this start and not to the build."""
    if _ready is None:
        raise RuntimeError("Not settled")
    random.seed()
    return _ready
