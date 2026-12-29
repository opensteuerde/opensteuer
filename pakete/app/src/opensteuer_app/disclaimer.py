"""The disclaimer: one text for every place that shows or hands over a result, and its confirmation.

It is confirmed once per installation, before the first work with the program. The answer stands in a small
file beside the database, like the settings of the assistant.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy.engine import make_url
from steuerkern.yaml_loader import load_text

__all__ = ["create_router", "disclaimer_page", "disclaimer_points", "disclaimer_text", "disclaimer_version"]


@cache
def _file() -> dict[str, Any]:
    data: dict[str, Any] = load_text(files("opensteuer_app").joinpath("disclaimer.yaml").read_text("utf-8"))
    return data


def disclaimer_text() -> str:
    return str(_file()["text"])


def disclaimer_points() -> list[dict[str, str]]:
    """The text once more in short lines, for the page that asks for the confirmation."""
    return [dict(point) for point in _file()["points"]]


def disclaimer_version() -> int:
    return int(_file()["version"])


def disclaimer_page(confirmed: bool) -> dict[str, Any]:
    """What the page gets, from the server and from the files of the browser edition alike."""
    return {
        "version": disclaimer_version(),
        "text": disclaimer_text(),
        "points": disclaimer_points(),
        "confirmed": confirmed,
    }


class _Confirmation:
    """Kept in memory where the database is no file."""

    def __init__(self, database_url: str) -> None:
        url = make_url(database_url)
        self._path: Path | None = None
        if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
            path = Path(url.database)
            self._path = path.with_name(f"{path.stem}.disclaimer.json")
        self._version = 0

    def version(self) -> int:
        """The version that was confirmed, 0 for none; a damaged file only asks once more."""
        if self._path is None:
            return self._version
        try:
            stored = json.loads(self._path.read_text(encoding="utf-8"), parse_float=Decimal)
        except (OSError, ValueError):
            return 0
        version = stored.get("version") if isinstance(stored, dict) else None
        return version if isinstance(version, int) else 0

    def store(self, version: int) -> None:
        self._version = version
        if self._path is not None:
            content = {"version": version, "confirmed_on": date.today().isoformat()}
            self._path.write_text(json.dumps(content), encoding="utf-8")


class ConfirmationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int


def create_router(database_url: str) -> APIRouter:
    router = APIRouter()
    confirmation = _Confirmation(database_url)

    def view() -> dict[str, Any]:
        return disclaimer_page(confirmed=confirmation.version() >= disclaimer_version())

    @router.get("/disclaimer")
    def disclaimer() -> dict[str, Any]:
        return view()

    @router.post("/disclaimer")
    def confirm(body: ConfirmationIn) -> dict[str, Any]:
        # An old page cannot confirm a text it did not show.
        if body.version == disclaimer_version():
            confirmation.store(body.version)
        return view()

    return router
