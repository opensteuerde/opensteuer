"""Connecting the person's own AI assistant without typing (docs/app/e9-assistants.md): the command of this
installation, links that hand it to an assistant, and the sign that one is connected.

Only the standard library beside FastAPI: the browser edition loads this module as well.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import shlex
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.engine import make_url

__all__ = ["DOCKER_COMMAND", "connected", "create_router", "extension", "home_command", "remember"]

NAME = "opensteuer"
# compose.yaml names its container here; the assistant runs outside of it.
CONTAINER = "OPENSTEUER_CONTAINER"
DOCKER_COMMAND = ["docker", "exec", "-i", "opensteuer-opensteuer-1", "opensteuer-app", "mcp"]
_LOOPBACK = {"localhost", "127.0.0.1", "::1"}
_MAX_NAME = 60


def _database_file(database: str) -> Path | None:
    url = make_url(database)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    return Path(url.database).absolute()


def home_command(database: str) -> list[str] | None:
    """What an assistant on the same computer has to start, None if it cannot reach this installation."""
    file = _database_file(database)
    if file is None or sys.platform == "emscripten":
        return None
    if container := os.environ.get(CONTAINER):
        return ["docker", "exec", "-i", container, "opensteuer-app", "mcp"]
    program = Path(sys.executable).with_name(
        "opensteuer-app.exe" if sys.platform == "win32" else "opensteuer-app"
    )
    # In a container of its own making the path would be one nobody outside can start.
    if not program.exists() or Path("/.dockerenv").exists():
        return None
    return [str(program), "mcp", "--database", f"sqlite:///{file.as_posix()}"]


def _record(database: str) -> Path | None:
    file = _database_file(database)
    return file.with_name(f"{file.stem}.connection.json") if file else None


def remember(database: str, client: str) -> None:
    """An assistant asked for the tools. Kept: its name and the time, nothing about the case."""
    file = _record(database)
    if file is None:
        return
    name = "".join(c for c in client if c.isprintable())[:_MAX_NAME] or "?"
    entry = {"name": name, "at": datetime.now(UTC).isoformat(timespec="seconds")}
    # The assistant works without the sign, e.g. in a folder that cannot be written.
    with contextlib.suppress(OSError):
        file.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")


def connected(database: str) -> dict[str, str] | None:
    """The assistant that came last, and when."""
    file = _record(database)
    try:
        entry = json.loads(file.read_text(encoding="utf-8"), parse_float=Decimal) if file else None
        return {"name": str(entry["name"]), "at": str(entry["at"])} if entry else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


# Claude Desktop brings Node along. A program opened from the desktop does not know the folders a shell does,
# so the usual places of Docker are added.
_START = """\
const { spawn } = require('node:child_process');
const { delimiter } = require('node:path');

const [command, ...args] = COMMAND;
if (process.env.OPENSTEUER_SENSITIVE === 'true') args.push('--sensitive');
if (process.env.OPENSTEUER_READ_ONLY === 'true') args.push('--read-only');
const places =
  process.platform === 'win32'
    ? ['C:\\\\Program Files\\\\Docker\\\\Docker\\\\resources\\\\bin']
    : ['/usr/local/bin', '/opt/homebrew/bin', `${process.env.HOME}/.docker/bin`, '/usr/bin'];
const env = { ...process.env, PATH: [process.env.PATH, ...places].filter(Boolean).join(delimiter) };

const program = spawn(command, args, { stdio: 'inherit', env, windowsHide: true });
program.on('error', (error) => {
  console.error(`opensteuer does not start: ${error.message}`);
  process.exit(1);
});
program.on('exit', (code) => process.exit(code ?? 1));
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => program.kill(signal));
"""


def _manifest() -> dict[str, Any]:
    return {
        "manifest_version": "0.3",
        "name": NAME,
        "display_name": "opensteuer",
        "version": version("opensteuer-app"),
        "description": "Deine Steuererklärung mit opensteuer auf deinem Computer ausfüllen.",
        "long_description": (
            "Claude trägt ein, was du erzählst, und opensteuer rechnet. Du prüfst alles in opensteuer und "
            "gibst selbst über Mein ELSTER ab. Was Claude liest, geht an Anthropic."
        ),
        "author": {"name": "opensteuer"},
        "license": "AGPL-3.0-or-later",
        "server": {
            "type": "node",
            "entry_point": "server/index.js",
            "mcp_config": {
                "command": "node",
                "args": ["${__dirname}/server/index.js"],
                "env": {
                    "OPENSTEUER_SENSITIVE": "${user_config.sensitive}",
                    "OPENSTEUER_READ_ONLY": "${user_config.read_only}",
                },
            },
        },
        "user_config": {
            "sensitive": {
                "type": "boolean",
                "title": "Auch private Angaben",
                "description": (
                    "Religion, Gesundheit, Behinderung, Gewerkschaft und Parteien. "
                    "Ohne den Haken trägst du sie selbst ein."
                ),
                "default": False,
                "required": False,
            },
            "read_only": {
                "type": "boolean",
                "title": "Nur ansehen",
                "description": "Claude kann erklären und nichts ändern.",
                "default": False,
                "required": False,
            },
        },
        "compatibility": {"platforms": ["darwin", "win32", "linux"]},
    }


def extension(command: list[str], icon: bytes | None = None) -> bytes:
    """The extension for Claude Desktop (.mcpb) that starts `command`. `icon`: a square PNG."""
    packed = io.BytesIO()
    manifest = _manifest() | ({"icon": "icon.png"} if icon else {})
    files: dict[str, str | bytes] = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
        "server/index.js": _START.replace("COMMAND", json.dumps(command), 1),
    }
    if icon:
        files["icon.png"] = icon
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            # A fixed time, so that the same program always gives the same file.
            archive.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), content)
    return packed.getvalue()


def _links(command: list[str]) -> dict[str, str]:
    entry = {"command": command[0], "args": command[1:]}
    packed = base64.b64encode(json.dumps(entry).encode()).decode()
    return {
        "cursor": "cursor://anysphere.cursor-deeplink/mcp/install?"
        + urlencode({"name": NAME, "config": packed}),
        "vscode": "vscode:mcp/install?" + quote(json.dumps({"name": NAME, "type": "stdio", **entry})),
    }


def create_router(database: str) -> APIRouter:
    router = APIRouter(prefix="/connect", tags=["connect"])

    @router.get("")
    def state(request: Request) -> dict[str, Any]:
        command = home_command(database)
        join = subprocess.list2cmdline if os.name == "nt" else shlex.join
        return {
            "command": join(command) if command else None,
            "links": _links(command) if command else None,
            "same_computer": request.url.hostname in _LOOPBACK,
            "last": connected(database),
        }

    @router.get("/opensteuer.mcpb")
    def download() -> Response:
        command = home_command(database)
        if command is None:
            raise HTTPException(404, "no_command")
        return Response(
            extension(command),
            media_type="application/octet-stream",
            headers={"Content-Disposition": 'attachment; filename="opensteuer.mcpb"'},
        )

    return router
