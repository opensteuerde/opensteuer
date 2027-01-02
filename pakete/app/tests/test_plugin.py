"""plugins/opensteuer: what the manifests and skills promise has to be there."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from opensteuer_app import connect, mcp_server
from steuerkern.yaml_loader import load_text

ROOT = Path(__file__).resolve().parents[3]
PLUGIN = ROOT.joinpath("plugins", "opensteuer")
SKILLS = sorted(PLUGIN.glob("skills/*/SKILL.md"))
RULES = "## Regeln, die immer gelten"


def _json(*path: str) -> dict[str, Any]:
    content: dict[str, Any] = json.loads(ROOT.joinpath(*path).read_text(encoding="utf-8"), parse_float=str)
    return content


def test_the_plugin_starts_the_command_of_the_docker_install() -> None:
    server = _json("plugins", "opensteuer", ".mcp.json")["mcpServers"]["opensteuer"]
    assert [server["command"], *server["args"]] == connect.DOCKER_COMMAND


def test_both_catalogues_lead_to_the_plugin() -> None:
    claude = _json(".claude-plugin", "marketplace.json")["plugins"][0]
    codex = _json(".agents", "plugins", "marketplace.json")["plugins"][0]
    assert ROOT.joinpath(claude["source"]) == ROOT.joinpath(codex["source"]["path"]) == PLUGIN
    first, second = (
        _json("plugins", "opensteuer", folder, "plugin.json")
        for folder in (".claude-plugin", ".codex-plugin")
    )
    for field in ("name", "version", "description", "license"):
        assert first[field] == second[field]
    shown = second["interface"]
    assert len(shown["displayName"]) <= 30 and len(shown["shortDescription"]) <= 30
    assert len(shown["defaultPrompt"]) <= 3 and all(len(p) <= 128 for p in shown["defaultPrompt"])


@pytest.mark.parametrize("skill", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_names_existing_tools_and_keeps_the_rules(skill: Path) -> None:
    text = skill.read_text(encoding="utf-8")
    _, head, body = text.split("---\n", 2)
    about = load_text(head)
    assert about["name"] == skill.parent.name
    assert len(about["description"]) <= 1024
    tools = set(re.findall(r"`([a-z_]+)`", body))
    assert tools and tools <= set(mcp_server._READS | mcp_server._WRITES)
    rules = body.partition(RULES)[2]
    assert rules == SKILLS[0].read_text(encoding="utf-8").partition(RULES)[2]
    for promise in ("warte auf ihr Ja", "Gib nichts ab", "Versprich keine Erstattung"):
        assert promise in rules


def test_there_are_three_skills() -> None:
    assert len(SKILLS) == 3
