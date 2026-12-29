"""Many requests at once, as from several open tabs, must not wait for each other."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from conftest import employee
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app


def test_many_requests_at_once_are_all_answered(tmp_path: Path) -> None:
    app = create_app(f"sqlite:///{tmp_path / 'many.db'}")
    with TestClient(app) as client:
        case = employee(client)

    async def ask() -> list[int]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as many:
            paths = [f"/assessments/{case}/{what}" for what in ("facts", "result", "overview")] * 30
            answers = await asyncio.gather(*(many.get(path) for path in paths))
        return [answer.status_code for answer in answers]

    # The pool would give up after 30 seconds.
    assert asyncio.run(asyncio.wait_for(ask(), 25)) == [200] * 90
