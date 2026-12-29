"""One disclaimer in every place that hands a result over, confirmed once."""

from __future__ import annotations

from pathlib import Path

from conftest import employee
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app
from opensteuer_app.disclaimer import disclaimer_points, disclaimer_text


def test_confirmed_once_per_installation(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'home.db'}"
    with TestClient(create_app(url)) as client:
        shown = client.get("/disclaimer").json()
        expected = {"text": disclaimer_text(), "points": disclaimer_points(), "confirmed": False}
        assert shown == {"version": shown["version"], **expected}
        # Another text than the current one was on the screen.
        assert client.post("/disclaimer", json={"version": shown["version"] + 1}).json()["confirmed"] is False
        assert client.post("/disclaimer", json={"version": shown["version"]}).json()["confirmed"] is True
    with TestClient(create_app(url)) as client:
        assert client.get("/disclaimer").json()["confirmed"] is True
    tmp_path.joinpath("home.disclaimer.json").write_text("{", encoding="utf-8")
    with TestClient(create_app(url)) as client:
        assert client.get("/disclaimer").json()["confirmed"] is False


def test_the_text_promises_nothing_about_liability() -> None:
    text = disclaimer_text().lower()
    assert "steuerberatung" in text
    assert "haft" not in text


def test_a_saved_file_carries_it_and_loads_again(client: TestClient) -> None:
    saved = client.get(f"/assessments/{employee(client)}/export").json()
    assert saved["disclaimer"] == disclaimer_text()
    assert client.post("/import", json=saved).status_code == 201
    del saved["disclaimer"]
    assert client.post("/import", json=saved).status_code == 201
