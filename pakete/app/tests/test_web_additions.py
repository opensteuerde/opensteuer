"""E2b-1 backend additions: interview state, section texts, section per missing question, serving the SPA."""

from __future__ import annotations

from pathlib import Path

from conftest import new_assessment
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app


def test_interview_patch_keeps_label_and_round_trips(client: TestClient) -> None:
    assessment = new_assessment(client)
    state = {"sections": {"capital": {"applies": False, "done": True}}}
    response = client.patch(f"/assessments/{assessment}", json={"interview": state})
    assert response.status_code == 200
    assert response.json()["interview"] == state
    assert (
        client.patch(f"/assessments/{assessment}", json={"label": "Mein Fall"}).json()["interview"] == state
    )
    exported = client.get(f"/assessments/{assessment}/export").json()
    household = client.get("/households").json()[0]["id"]
    imported = client.post(f"/households/{household}/import", json=exported).json()
    assert imported["interview"] == state
    assert imported["label"] == "Mein Fall"


def test_new_assessment_has_empty_interview(client: TestClient) -> None:
    assert new_assessment_view(client)["interview"] == {}


def new_assessment_view(client: TestClient) -> dict[str, object]:
    return client.get(f"/assessments/{new_assessment(client)}").json()  # type: ignore[no-any-return]


def test_catalogue_has_section_texts(client: TestClient) -> None:
    payload = client.get("/catalogue/2026").json()
    sections = payload["sections"]
    used = {q["section"] for q in payload["questions"]}
    assert used <= set(sections)
    for text in sections.values():
        assert text["title"]


def test_missing_questions_carry_their_section(client: TestClient) -> None:
    assessment = new_assessment(client)
    client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    missing = client.get(f"/assessments/{assessment}/result").json()["missing"]
    assert missing
    assert all(item["section"] for item in missing)


def test_serves_web_app_and_api_on_one_port(tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (web / "app.js").write_text("1", encoding="utf-8")
    with TestClient(create_app(f"sqlite:///{tmp_path / 't.db'}", web_dir=web)) as client:
        assert client.get("/fall/1/personen").text.startswith("<!doctype html>")
        assert client.get("/app.js").text == "1"
        assert client.get("/../../etc/passwd").text.startswith("<!doctype html>")
        assert client.get("/api/catalogue").json()["years"]
        assert client.post("/api/households", json={"name": "x"}).status_code == 201


def test_one_step_import_leaves_no_household_behind_on_rejection(client: TestClient) -> None:
    before = len(client.get("/households").json())
    assert client.post("/import", json={"format": "other"}).status_code == 422
    assert len(client.get("/households").json()) == before
    assessment = new_assessment_view(client)["id"]
    exported = client.get(f"/assessments/{assessment}/export").json()
    before = len(client.get("/households").json())
    assert client.post("/import?name=Copy", json=exported).status_code == 201
    assert len(client.get("/households").json()) == before + 1
