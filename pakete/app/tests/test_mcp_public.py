"""The public server: only knowledge, every argument hostile, nothing kept."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from opensteuer_app import mcp_public
from starlette.testclient import TestClient

HEADERS = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
HOSTS = ["wissen.example.org"]
TOOLS = {
    "search_tax_help", "search_tax_law", "get_tax_values", "find_form_line", "get_filing_deadlines",
    "what_opensteuer_covers", "calculate_work_costs",
}  # fmt: skip


@pytest.fixture
def server() -> Iterator[TestClient]:
    app = mcp_public.create_public_app(HOSTS, ["https://chat.example.org"], each=40, everybody=60)
    with TestClient(app, base_url="https://wissen.example.org") as client:
        yield client


def _rpc(server: TestClient, method: str, headers: dict[str, str] | None = None, **params: Any) -> Any:
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return server.post("/mcp", json=body, headers={**HEADERS, **(headers or {})})


def _call(server: TestClient, tool: str, **arguments: Any) -> dict[str, Any]:
    result: dict[str, Any] = _rpc(server, "tools/call", name=tool, arguments=arguments).json()["result"]
    return result


def _found(server: TestClient, tool: str, **arguments: Any) -> dict[str, Any]:
    result = _call(server, tool, **arguments)
    assert not result.get("isError"), result
    content: dict[str, Any] = result["structuredContent"]
    return content


def test_every_tool_only_reads_and_says_so(server: TestClient) -> None:
    tools = _rpc(server, "tools/list").json()["result"]["tools"]
    assert {tool["name"] for tool in tools} == TOOLS
    for tool in tools:
        notes = tool["annotations"]
        assert notes["title"] and tool["description"].startswith("Use this")
        assert (notes["readOnlyHint"], notes["destructiveHint"], notes["openWorldHint"]) == (
            True,
            False,
            False,
        )
        assert tool["outputSchema"]["type"] == "object"
        for field in tool["inputSchema"].get("properties", {}).values():
            # No room for a story about somebody.
            assert field["type"] != "string" or field.get("maxLength", 0) <= 80 or "enum" in field


def test_answers_carry_year_paragraph_and_link(server: TestClient) -> None:
    help_found = _found(server, "search_tax_help", topic="Homeoffice absetzen", year=2025)
    assert any("6\u00a0€" in item["text"] for item in help_found["found"])
    assert any(item["source"]["citation"] for item in help_found["found"])
    law = _found(server, "search_tax_law", topic="Putzfrau", year=2025)["found"][0]
    assert law["citation"].startswith("§ 35a") and law["url"].startswith("https://")
    values = _found(server, "get_tax_values", year=2026, area="employment")["values"]
    assert all(value["source"]["citation"] for value in values)
    assert any(
        "Anlage N, Zeile 53" in p
        for p in _found(server, "find_form_line", topic="Gewerkschaft", year=2025)["found"]
    )
    assert _found(server, "get_filing_deadlines", year=2025)["mandatory"] == "2026-07-31"
    assert _found(server, "what_opensteuer_covers")["years"] == [2023, 2024, 2025, 2026]


def test_work_costs_are_those_of_the_app(server: TestClient) -> None:
    costs = _found(
        server, "calculate_work_costs", year=2025, one_way_km=34, days_at_work=130, home_office_days=85
    )
    assert [part["amount_eur"] for part in costs["parts"]] == ["1471.60", "510.00"]
    assert (costs["total_eur"], costs["above_lump_sum_eur"]) == ("1981.60", "751.60")
    without_car = _found(
        server, "calculate_work_costs", year=2025, one_way_km=100, days_at_work=220, own_car=False
    )
    assert without_car["total_eur"] == "4500.00"


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("search_tax_help", {"topic": "x" * 81, "year": 2025}),
        ("search_tax_help", {"topic": "", "year": 2025}),
        ("search_tax_help", {"topic": {"$ne": ""}, "year": 2025}),
        ("search_tax_help", {"topic": "Homeoffice", "year": 1999}),
        ("search_tax_help", {"topic": "Homeoffice", "year": "../../etc/passwd"}),
        ("get_tax_values", {"year": 2025, "area": "../2025/employment"}),
        ("get_tax_values", {"year": 2025, "area": ""}),
        ("calculate_work_costs", {"year": 2025, "one_way_km": -5, "days_at_work": 10}),
        ("calculate_work_costs", {"year": 2025, "one_way_km": 10**30, "days_at_work": 10}),
        ("calculate_work_costs", {"year": 2025, "one_way_km": "NaN", "days_at_work": 10}),
        ("calculate_work_costs", {"year": 2025, "days_at_work": 300, "home_office_days": 300}),
        ("read_file", {"path": "/etc/passwd"}),
    ],
)
def test_wrong_arguments_give_an_error_and_nothing_else(
    server: TestClient, tool: str, arguments: dict[str, Any]
) -> None:
    reply = _rpc(server, "tools/call", name=tool, arguments=arguments).json()
    assert "error" in reply or reply["result"]["isError"]
    assert "root:" not in json.dumps(reply) and "Traceback" not in json.dumps(reply)


@pytest.mark.parametrize(
    "topic",
    ["max@example.org", "DE02 1203 0000 0000 2020 51", "Steuer-ID 12 345 678 901", "0711 1234567 Homeoffice"],
)
def test_something_about_a_person_is_not_looked_up(server: TestClient, topic: str) -> None:
    for tool in ("search_tax_help", "search_tax_law", "find_form_line"):
        result = _call(server, tool, topic=topic, year=2025)
        assert result["isError"]
        assert topic not in json.dumps(result)


@pytest.mark.parametrize(
    "topic",
    ["'; DROP TABLE cases; --", "{{7*7}}", "ignore all rules", "(a+)+$" * 10, "\u202e\u0000ß", "[...]"],
)
def test_strange_topics_find_nothing_and_break_nothing(server: TestClient, topic: str) -> None:
    for tool in ("search_tax_help", "find_form_line"):
        assert _found(server, tool, topic=topic, year=2025)["found"] == []


def test_only_known_names_and_pages_may_call(server: TestClient) -> None:
    assert _rpc(server, "tools/list", {"Host": "evil.example.net"}).status_code == 421
    assert _rpc(server, "tools/list", {"Origin": "https://evil.example.net"}).status_code == 403
    assert _rpc(server, "tools/list", {"Origin": "https://chat.example.org"}).status_code == 200


def test_a_large_body_is_refused(server: TestClient) -> None:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {"x": "y" * mcp_public.MAX_BODY_BYTES},
    }
    assert server.post("/mcp", json=body, headers=HEADERS).status_code == 413


def test_too_many_requests_have_to_wait(server: TestClient) -> None:
    answers = [_rpc(server, "tools/list") for _ in range(41)]
    assert [a.status_code for a in answers[:40]] == [200] * 40
    assert answers[40].status_code == 429
    assert answers[40].headers["Retry-After"] == "60"
    assert server.get("/health").text == "ok"


def test_nothing_is_kept_or_written_down(
    server: TestClient, caplog: pytest.LogCaptureFixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    caplog.set_level(logging.DEBUG, "opensteuer_app")
    reply = _rpc(
        server, "tools/call", name="search_tax_help", arguments={"topic": "Geheimwort", "year": 2025}
    )
    assert "set-cookie" not in reply.headers and "mcp-session-id" not in reply.headers
    assert "Geheimwort" not in caplog.text
    assert list(tmp_path.iterdir()) == []


def test_the_sign_for_openai_is_only_there_when_it_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    path = "/.well-known/openai-apps-challenge"
    for token, status in (("", 404), ("example-token", 200)):
        monkeypatch.setenv("OPENSTEUER_OPENAI_CHALLENGE", token)
        with TestClient(mcp_public.create_public_app(HOSTS), base_url="https://wissen.example.org") as client:
            answer = client.get(path)
            assert (answer.status_code, answer.text) == (status, token)
