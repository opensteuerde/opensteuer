"""The page "Mit deinem KI-Assistenten verbinden": command, links, extension and the sign that it worked."""

from __future__ import annotations

import base64
import io
import json
import os
import shlex
import subprocess
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from opensteuer_app import connect
from opensteuer_app.api import create_app
from opensteuer_app.mcp_server import create_server


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def database(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path.joinpath('Meine Steuer', 's.db')}"


def _state(database: str, base_url: str = "http://localhost") -> dict[str, Any]:
    with TestClient(create_app(database), base_url=base_url) as client:
        answer: dict[str, Any] = client.get("/connect").json()
    return answer


@pytest.fixture(autouse=True)
def at_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(connect.CONTAINER, raising=False)
    tmp_path.joinpath("Meine Steuer").mkdir()


def test_every_link_carries_the_same_command(database: str, tmp_path: Path) -> None:
    state = _state(database)
    command = shlex.split(state["command"])
    assert Path(command[0]).name == "opensteuer-app" and Path(command[0]).is_absolute()
    assert command[1:] == ["mcp", "--database", f"sqlite:///{tmp_path.joinpath('Meine Steuer', 's.db')}"]
    cursor = parse_qs(urlsplit(state["links"]["cursor"]).query)
    assert json.loads(base64.b64decode(cursor["config"][0])) == {"command": command[0], "args": command[1:]}
    code = json.loads(unquote(state["links"]["vscode"].removeprefix("vscode:mcp/install?")))
    assert [code["command"], *code["args"]] == command
    assert state["same_computer"] is True
    assert state["last"] is None


def test_in_docker_the_command_starts_from_outside(database: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(connect.CONTAINER, "opensteuer-opensteuer-1")
    assert shlex.split(_state(database)["command"]) == connect.DOCKER_COMMAND


def test_without_a_file_of_its_own_there_is_nothing_to_connect() -> None:
    assert connect.home_command("postgresql://name:secret@db/steuer") is None
    with TestClient(create_app("sqlite://"), base_url="http://localhost") as client:
        assert client.get("/connect").json()["command"] is None
        assert client.get("/connect/opensteuer.mcpb").status_code == 404


def test_the_extension_starts_the_command_and_passes_the_switches(tmp_path: Path) -> None:
    told = tmp_path.joinpath("told")
    command = ["sh", "-c", 'echo "$@" > "$0"', str(told), "mcp", 'it\'s "quoted"']
    with zipfile.ZipFile(io.BytesIO(connect.extension(command))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        tmp_path.joinpath("index.js").write_bytes(archive.read(manifest["server"]["entry_point"]))
    settings = manifest["server"]["mcp_config"]["env"]
    assert settings["OPENSTEUER_SENSITIVE"] == "${user_config.sensitive}"
    assert manifest["user_config"]["sensitive"]["default"] is False
    node = ["node", str(tmp_path.joinpath("index.js"))]
    subprocess.run(node, env={**os.environ, "OPENSTEUER_SENSITIVE": "false"}, check=True, timeout=30)
    assert told.read_text().strip() == 'mcp it\'s "quoted"'
    subprocess.run(node, env={**os.environ, "OPENSTEUER_SENSITIVE": "true"}, check=True, timeout=30)
    assert told.read_text().strip().endswith("--sensitive")


def test_a_program_that_is_missing_ends_the_extension(tmp_path: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(connect.extension(["opensteuer-is-not-here"]))) as archive:
        tmp_path.joinpath("index.js").write_bytes(archive.read("server/index.js"))
    ended = subprocess.run(
        ["node", str(tmp_path.joinpath("index.js"))], capture_output=True, text=True, timeout=30
    )
    assert ended.returncode == 1
    assert "opensteuer does not start" in ended.stderr
    assert ended.stdout == ""


@pytest.mark.anyio
async def test_the_page_sees_who_connected(database: str, tmp_path: Path) -> None:
    async with Client(create_server(database)) as client:
        await client.list_tools()
    last = _state(database)["last"]
    assert last["name"] and last["at"].endswith("+00:00")
    kept = json.loads(tmp_path.joinpath("Meine Steuer", "s.connection.json").read_text())
    assert set(kept) == {"name", "at"}


def test_a_hostile_name_stays_short_and_a_broken_note_is_none(database: str, tmp_path: Path) -> None:
    connect.remember(database, "\x1b[31m" + "x" * 5000)
    last = connect.connected(database)
    assert last is not None and len(last["name"]) == 60 and "\x1b" not in last["name"]
    tmp_path.joinpath("Meine Steuer", "s.connection.json").write_text("[1]")
    assert connect.connected(database) is None


def test_seen_from_another_device(database: str) -> None:
    with TestClient(create_app(database, ["steuer.lan"]), base_url="http://steuer.lan") as client:
        assert client.get("/connect").json()["same_computer"] is False
