"""Choosing the model in the app: the key file, consents, addresses and what a hosted edition allows."""

from __future__ import annotations

import json
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import KEY, VARIABLES, FakeProvider, decided, running
from fastapi.testclient import TestClient
from opensteuer_app import assistant
from opensteuer_app.assist import network, providers
from opensteuer_app.assist.settings import settings_file

FILE = "test.assistant.json"


@pytest.fixture(autouse=True)
def no_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)


@pytest.fixture
def server() -> Iterator[FakeProvider]:
    with running("compatible") as fake:
        fake.pages["/v1/models"] = {"data": [{"id": "small", "created": 1}, {"id": "big", "created": 2}]}
        yield fake


def choose(client: TestClient, **body: Any) -> Any:
    return client.put("/assistant/settings", json=body)


def use(client: TestClient, server: FakeProvider, **extra: Any) -> dict[str, Any]:
    body = {"provider": "compatible", "url": server.url, "model": "big", "key": KEY, **extra}
    response = choose(client, **body)
    assert response.status_code == 200, response.text
    return response.json()


def test_key_is_stored_privately_and_never_returned(
    client: TestClient, server: FakeProvider, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    view = use(client, server)
    assert (view["configured"], view["has_key"], view["source"]) == (True, True, "user")
    path = tmp_path / FILE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text())["key"] == KEY
    assert [p.name for p in tmp_path.iterdir() if "assistant" in p.name] == [FILE]
    for response in (client.get("/assistant/status"), client.post("/assistant/check")):
        assert KEY not in response.text
    assert KEY not in caplog.text
    removed = client.delete("/assistant/settings/key").json()
    assert removed["has_key"] is False
    assert KEY not in path.read_text()


def test_chosen_model_answers(client: TestClient, server: FakeProvider) -> None:
    use(client, server)
    body = client.post("/assistant", json={"year": 2026, "message": "Was ist Homeoffice?"}).json()
    assert body["origin"] == "model"
    assert server.requests[-1]["auth"] == f"Bearer {KEY}"


def test_key_goes_only_to_the_address_it_was_entered_for(client: TestClient, server: FakeProvider) -> None:
    use(client, server)
    assert use(client, server, key=None, model="small")["has_key"] is True
    with running("compatible") as other:
        other.pages["/v1/models"] = {"data": [{"id": "x"}]}
        found = client.post("/assistant/models", json={"provider": "compatible", "url": other.url}).json()
        assert found["models"] == [{"id": "x", "name": "x"}]
        assert other.looks[0]["auth"] is None
        assert use(client, other, key=None)["has_key"] is False


def test_switching_off_forgets_the_key(client: TestClient, server: FakeProvider, tmp_path: Path) -> None:
    use(client, server)
    view = choose(client, provider="off").json()
    assert (view["configured"], view["has_key"]) == (False, False)
    assert KEY not in (tmp_path / FILE).read_text()


@pytest.mark.parametrize(
    "body, reason",
    [
        ({"provider": "openai", "model": "m"}, "missing_key"),
        ({"provider": "openai", "model": "m", "key": "two words"}, "invalid_key"),
        ({"provider": "openai", "model": "m", "key": "k", "url": "https://evil.example.org"}, "fixed_url"),
        ({"provider": "openai", "key": "k"}, "missing_model"),
        ({"provider": "compatible", "model": "m"}, "missing_url"),
        ({"provider": "compatible", "model": "m", "url": "http://llm.example.org"}, "https_required"),
        ({"provider": "compatible", "model": "m", "url": "http://169.254.169.254/latest"}, "https_required"),
        ({"provider": "local", "model": "m", "url": "https://llm.example.org"}, "not_local"),
        ({"provider": "other", "model": "m"}, "unknown_provider"),
    ],
)
def test_unusable_choice_is_refused(client: TestClient, body: dict[str, Any], reason: str) -> None:
    response = choose(client, **body)
    assert (response.status_code, response.json()["detail"]) == (422, reason)
    assert client.get("/assistant/status").json()["provider"] == "off"


def test_environment_wins(client: TestClient, server: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    use(client, server)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_PROVIDER", "compatible")
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_URL", server.url)
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_MODEL", "from-operator")
    view = client.get("/assistant/status").json()
    assert (view["model"], view["source"], view["editable"]) == ("from-operator", "environment", False)
    assert choose(client, provider="off").status_code == 403


def test_hosted_edition_allows_no_choice_and_calls_nothing(
    client: TestClient, server: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(client, server)
    server.requests.clear()
    server.looks.clear()
    monkeypatch.setenv("OPENSTEUER_ASSISTANT_USER_CONFIG", "0")
    view = client.get("/assistant/status").json()
    assert (view["configured"], view["editable"], view["consent_editable"]) == (False, False, False)
    draft = {"provider": "compatible", "url": server.url}
    calls = [
        client.put("/assistant/settings", json={**draft, "model": "m"}),
        client.put("/assistant/consent", json={"case_data": True, "sensitive": True}),
        client.delete("/assistant/settings/key"),
        client.post("/assistant/models", json=draft),
        client.post("/assistant/detect"),
        client.post("/assistant/check"),
    ]
    assert [response.status_code for response in calls] == [403] * 6
    assert (server.requests, server.looks) == ([], [])


def test_consent_belongs_to_one_recipient(
    client: TestClient, server: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("opensteuer_app.assist.settings.is_local", decided(lambda _: False))
    assert use(client, server)["case_data"] is False
    # The second yes counts only together with the first.
    lone = client.put("/assistant/consent", json={"case_data": False, "sensitive": True}).json()
    assert (lone["case_data"], lone["sensitive"]) == (False, False)
    both = client.put("/assistant/consent", json={"case_data": True, "sensitive": True}).json()
    assert (both["case_data"], both["sensitive"]) == (True, True)
    assert use(client, server, model="small")["case_data"] is True
    with running("compatible") as other:
        assert use(client, other)["case_data"] is False
    assert use(client, server)["case_data"] is False


def test_models_come_from_the_server(client: TestClient, server: FakeProvider) -> None:
    server.pages["/v1/models"]["data"].append({"id": "text-embedding-1"})
    draft = {"provider": "compatible", "url": server.url + "/v1", "key": KEY}
    found = client.post("/assistant/models", json=draft).json()
    assert found == {
        "models": [{"id": "big", "name": "big"}, {"id": "small", "name": "small"}],
        "error": None,
    }


@pytest.mark.parametrize(
    "status, code",
    [(401, "invalid_key"), (403, "forbidden"), (429, "limit"), (500, "overloaded"), (302, "rejected")],
)
def test_errors_are_codes(client: TestClient, server: FakeProvider, status: int, code: str) -> None:
    use(client, server)
    server.status = status
    server.replies = [{"error": f"secret detail {KEY}"}]
    draft = {"provider": "compatible", "url": server.url}
    assert client.post("/assistant/models", json=draft).json() == {"models": [], "error": code}
    checked = client.post("/assistant/check")
    assert checked.json() == {"ok": False, "error": code, "tools": False}


def test_address_without_a_model_server(client: TestClient, server: FakeProvider) -> None:
    server.pages.clear()
    draft = {"provider": "compatible", "url": server.url}
    assert client.post("/assistant/models", json=draft).json()["error"] == "no_model_server"
    nobody = {"provider": "compatible", "url": "http://127.0.0.1:9"}
    assert client.post("/assistant/models", json=nobody).json()["error"] == "unreachable"


def test_check_says_whether_the_model_can_look_things_up(client: TestClient, server: FakeProvider) -> None:
    use(client, server)
    assert client.post("/assistant/check").json() == {"ok": True, "error": None, "tools": True}
    use(client, server, model="small")
    server.refuses_tools = True
    assert client.post("/assistant/check").json() == {"ok": True, "error": None, "tools": False}


OLLAMA = {
    "models": [
        {"name": "llama:8b", "details": {"parameter_size": "8.0B"}},
        {"name": "huge:cloud", "remote_model": "huge", "remote_host": "https://ollama.com:443"},
    ]
}


def test_detect_finds_installed_models(
    client: TestClient, server: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(assistant, "OLLAMA_URL", server.url)
    server.pages["/api/tags"] = OLLAMA
    found = client.post("/assistant/detect").json()
    assert found["found"] is True
    # A model that Ollama runs on its own servers is no model on this computer.
    assert found["models"] == [{"id": "llama:8b", "name": "llama:8b (8.0B)"}]
    monkeypatch.setattr(assistant, "OLLAMA_URL", "http://127.0.0.1:9")
    assert client.post("/assistant/detect").json()["found"] is False


@pytest.mark.parametrize(
    "model, local", [("llama:8b", True), ("huge:cloud", False), ("huge-x:20b-cloud", False), ("other", False)]
)
def test_only_an_installed_model_counts_as_local(server: FakeProvider, model: str, local: bool) -> None:
    server.pages["/api/tags"] = OLLAMA
    wire = providers.PRESETS["local"].wire
    provider = providers.Provider("local", wire, server.url, "127.0.0.1", model)
    assert network.finish(providers.is_local(provider)) is local


def test_no_file_without_a_database_file(tmp_path: Path) -> None:
    assert settings_file("sqlite://") is None
    assert settings_file("sqlite:///:memory:") is None
    assert settings_file(f"sqlite:///{tmp_path}/a.db") == tmp_path / "a.assistant.json"


def test_broken_file_switches_off(
    client: TestClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / FILE).write_text(f'{{"provider": 1, "key": "{KEY}"')
    assert client.get("/assistant/status").json()["configured"] is False
    assert KEY not in caplog.text
