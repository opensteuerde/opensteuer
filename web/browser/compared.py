"""What scripts/browser-compare.py compares: runs natively and in the runtime of the browser."""

from __future__ import annotations

import json
import re
import tempfile

from opensteuer_app import browser
from steuerkern import calculate
from steuerkern.model import Assessment

_STORED_AT = re.compile(r'"created_at":"[^"]*",')
VIEWS = ("result", "overview", "forms", "filing", "facts")


def _kernel(text: str) -> list[str]:
    """Every value and every step with its inputs, answers and parameters, as text."""
    result = calculate(Assessment.model_validate_json(text))
    values = [f"{name} = {value!r}" for name, value in result.values.items()]
    rest = [repr(result.status), repr(result.missing), repr(result.refusals), repr(result.carryforwards)]
    return [*values, *(repr(step) for step in result.steps), *rest]


async def _app(device: browser.Device, text: str) -> list[str]:
    """The raw answers of the API to the same case. A case it does not take says so on both sides."""
    case = json.loads(text, parse_float=str)
    file = json.dumps({"format": "opensteuer-case", "version": 1, "labels": {}, "assessment": case}).encode()
    status, _, body = await device.request("POST", "/import?name=x", "application/json", file)
    lines = [f"import {status} {body.decode()}"]
    if status == 201:
        number = json.loads(body, parse_float=str)["id"]
        for view in VIEWS:
            status, _, body = await device.request("GET", f"/assessments/{number}/{view}", "", b"")
            # The only thing that differs is when an answer was stored.
            lines.append(f"{view} {status} {_STORED_AT.sub('', body.decode())}")
    return lines


async def compared(cases: list[str]) -> list[list[str]]:
    browser.prepare()
    device = browser.Device(tempfile.mkdtemp())
    return [[*_kernel(text), *await _app(device, text)] for text in cases]
