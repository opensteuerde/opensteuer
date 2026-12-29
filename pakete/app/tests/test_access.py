"""The password of a program that others in the network can reach (docs/app/e5c-home-install.md)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from opensteuer_app import access, cli
from opensteuer_app.api import create_app

GOOD = "Zehn-Zeichen-und-mehr"


@pytest.fixture(autouse=True)
def _quick_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(access, "_N", 2**4)


@pytest.fixture
def app(tmp_path: Path):
    return create_app(f"sqlite:///{tmp_path / 'test.db'}", password_file=tmp_path / "password.json")


@pytest.fixture
def guest(app) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://nas.local") as client:
        yield client


def test_nothing_is_asked_on_the_own_computer(client: TestClient) -> None:
    assert client.get("/access").json() == {"state": "open"}
    assert client.get("/households").status_code == 200
    assert client.post("/access/setup", json={"password": GOOD}).status_code == 404


def test_without_a_session_every_route_is_closed(app, guest: TestClient) -> None:
    assert guest.get("/access").json() == {"state": "setup"}
    guest.post("/access/setup", json={"password": GOOD})
    guest.cookies.clear()
    paths = set(app.openapi()["paths"])
    assert len(paths) > 25
    for path in paths - {"/access", "/access/setup", "/access/login"}:
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            response = guest.request(method, path)
            assert (response.status_code, response.json()) == (401, {"detail": "login_required"}), path


def test_the_first_visitor_chooses_the_password_once(guest: TestClient, tmp_path: Path) -> None:
    assert guest.post("/access/setup", json={"password": "short"}).status_code == 422
    response = guest.post("/access/setup", json={"password": GOOD})
    assert response.status_code == 201
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert guest.get("/access").json() == {"state": "in"}
    assert guest.get("/households").status_code == 200
    again = guest.post("/access/setup", json={"password": GOOD + "2"})
    assert (again.status_code, again.json()) == (409, {"detail": "already_set"})
    stored = tmp_path / "password.json"
    assert stored.stat().st_mode & 0o777 == 0o600
    assert GOOD not in stored.read_text()


def test_login_logout_and_a_new_password(app, guest: TestClient) -> None:
    guest.post("/access/setup", json={"password": GOOD})
    with TestClient(app, base_url="http://nas.local") as other:
        assert other.post("/access/login", json={"password": "wrong"}).json() == {"detail": "wrong_password"}
        assert other.post("/access/login", json={"password": GOOD}).json() == {"state": "in"}
        assert other.get("/households").status_code == 200
        # Changing it ends every other session.
        assert guest.post("/access/password", json={"old": "x", "new": GOOD + "!"}).status_code == 403
        assert guest.post("/access/password", json={"old": GOOD, "new": GOOD + "!"}).status_code == 200
        assert guest.get("/households").status_code == 200
        assert other.get("/households").status_code == 401
    guest.post("/access/logout")
    assert guest.get("/households").status_code == 401


def test_guessing_gets_slow(guest: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    guest.post("/access/setup", json={"password": GOOD})
    codes = [guest.post("/access/login", json={"password": f"guess {n}"}).status_code for n in range(6)]
    assert codes == [403, 403, 403, 403, 429, 429]
    # The right one waits as well, else the pause would tell nothing about a guess but slow nobody down.
    blocked = guest.post("/access/login", json={"password": GOOD})
    assert (blocked.status_code, blocked.json()) == (429, {"detail": "too_many_tries"})
    assert 1 <= int(blocked.headers["retry-after"]) <= 6
    later = time.monotonic() + 10
    monkeypatch.setattr(access.time, "monotonic", lambda: later)
    assert guest.post("/access/login", json={"password": GOOD}).status_code == 200


@pytest.mark.parametrize("change", ["", "x", "9999999999.", "9999999999.00", "²³.ab", ".", "1.é"])
def test_invented_sessions_are_refused(tmp_path: Path, change: str) -> None:
    door = access.Door(tmp_path / "password.json")
    door.set_password(GOOD)
    assert not door.knows(change)
    until, _, mark = door.session().partition(".")
    assert door.knows(f"{until}.{mark}")
    assert not door.knows(f"{int(until) + 1}.{mark}")


def test_a_session_ends(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    door = access.Door(tmp_path / "password.json")
    door.set_password(GOOD)
    session = door.session()
    later = time.time() + 31 * 24 * 3600
    monkeypatch.setattr(access.time, "time", lambda: later)
    assert not door.knows(session)


def test_a_damaged_password_file_does_not_open_the_door(tmp_path: Path) -> None:
    (tmp_path / "password.json").write_text("{}")
    with pytest.raises(KeyError):
        access.Door(tmp_path / "password.json").has_password()


@pytest.mark.parametrize(
    ("arguments", "asked"),
    [([], False), (["--host", "0.0.0.0"], True), (["--host", "::"], True), (["--password"], True)],
)
def test_only_the_own_computer_goes_without(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, arguments: list[str], asked: bool
) -> None:
    seen = {}
    monkeypatch.setattr(cli, "create_app", lambda *_, password_file: seen.update(file=password_file))
    monkeypatch.setattr(cli.uvicorn, "run", lambda *_, **__: None)
    file = tmp_path / "password.json"
    cli.main(["serve", "--password-file", str(file), *arguments])
    assert seen["file"] == (file if asked else None)


def test_the_owner_at_the_computer_sets_a_new_password(
    guest: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "password.json"
    guest.post("/access/setup", json={"password": GOOD})
    monkeypatch.setattr(cli, "getpass", lambda _: "short")
    with pytest.raises(SystemExit):
        cli.main(["set-password", "--password-file", str(file)])
    assert guest.get("/households").status_code == 200
    monkeypatch.setattr(cli, "getpass", lambda _: GOOD + "?")
    cli.main(["set-password", "--password-file", str(file)])
    assert guest.get("/access").json() == {"state": "login"}
    assert guest.post("/access/login", json={"password": GOOD + "?"}).status_code == 200


@pytest.mark.parametrize(
    ("host", "home"),
    [
        ("localhost", True),
        ("192.168.1.20", True),
        ("[fd00::1]", True),
        ("nas", True),
        ("NAS.local", True),
        ("steuer.fritz.box", True),
        ("steuer.example.org", True),
        ("evil.example.com", False),
        ("local", True),
        ("evillocal.com", False),
        ("127.0.0.1.evil.com", False),
        ("", False),
        (None, False),
    ],
)
def test_names_that_only_the_home_network_gives(host: str | None, home: bool) -> None:
    assert access.is_home_name(host, ["steuer.example.org"]) is home


def test_a_foreign_page_cannot_choose_the_password(app) -> None:
    with TestClient(app, base_url="http://evil.example.com") as rebound:
        response = rebound.post("/access/setup", json={"password": GOOD})
        assert (response.status_code, response.json()) == (403, {"detail": "foreign_name"})
        assert rebound.get("/access").json() == {"state": "setup"}
        assert rebound.get("/households").status_code == 401
