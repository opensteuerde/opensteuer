"""API behaviour: CRUD, append-only history, export/import, families from steuerkern, errors."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from conftest import employee, new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app.api import create_app
from opensteuer_app.database import make_session_factory
from sqlalchemy import event, text
from sqlalchemy.orm import Session


def _entity(client: TestClient, assessment: int, **body: object) -> None:
    response = client.post(f"/assessments/{assessment}/entities", json=body)
    assert response.status_code == 201, response.text


def _single_employee(client: TestClient) -> int:
    # Family of steuerkern test_cases_2026: wage 51,266, taxable 50,000, tax 10,548, withheld 10,000.
    assessment = new_assessment(client)
    _entity(client, assessment, kind="taxpayer", id="a")
    _entity(client, assessment, kind="source", id="s1", taxpayer_id="a", source_kind="employment")
    put_all(
        client,
        assessment,
        {
            "tp.a.birth_date": "1990-01-01",
            "tp.a.church_member": False,
            "tp.a.health_cost_support": True,
            "src.s1.gross_wage": "51266",
            "src.s1.wage_tax": "10000",
            "src.s1.tax_class": "1",
        },
    )
    return assessment


def _joint_couple(client: TestClient) -> int:
    # Same family as steuerkern test_cases_2026: wages 72,532 + 30,000, tax 21,096, withheld 12,000 + 8,000.
    assessment = new_assessment(client, "joint")
    _entity(client, assessment, kind="taxpayer", id="a")
    _entity(client, assessment, kind="taxpayer", id="b")
    _entity(client, assessment, kind="source", id="s1", taxpayer_id="a", source_kind="employment")
    _entity(client, assessment, kind="source", id="s2", taxpayer_id="b", source_kind="employment")
    put_all(
        client,
        assessment,
        {
            "tp.a.birth_date": "1985-01-01",
            "tp.b.birth_date": "1986-01-01",
            "tp.a.church_member": False,
            "tp.b.church_member": False,
            "tp.a.health_cost_support": True,
            "tp.b.health_cost_support": True,
            "src.s1.gross_wage": "72532",
            "src.s1.wage_tax": "12000",
            "src.s1.tax_class": "3",
            "src.s2.gross_wage": "30000",
            "src.s2.wage_tax": "8000",
            "src.s2.tax_class": "5",
        },
    )
    return assessment


def test_single_family_balance(client: TestClient) -> None:
    result = client.get(f"/assessments/{_single_employee(client)}/result").json()
    assert result["status"] == "complete"
    assert result["values"]["taxable_income"] == "50000.00"
    assert result["values"]["assessed_income_tax"] == "10548.00"
    assert result["balance"]["total"] == "548.00"
    assert result["missing"] == []


def test_joint_family_balance(client: TestClient) -> None:
    result = client.get(f"/assessments/{_joint_couple(client)}/result").json()
    assert result["status"] == "complete"
    assert result["values"]["assessed_income_tax"] == "21096.00"
    assert result["balance"]["income_tax"] == "1096.00"
    assert result["values"]["assessment_reason"]["kind"] == "mandatory"


def test_missing_keys_come_back_as_questions(client: TestClient) -> None:
    assessment = new_assessment(client)
    _entity(client, assessment, kind="taxpayer", id="a")
    _entity(client, assessment, kind="source", id="s1", taxpayer_id="a", source_kind="employment")
    result = client.get(f"/assessments/{assessment}/result").json()
    assert result["status"] == "incomplete"
    by_key = {question["key"]: question for question in result["missing"]}
    wage = by_key["src.s1.gross_wage"]
    assert wage["pattern"] == "src.{source}.gross_wage"
    assert wage["type"] == "amount"
    assert wage["entity_ids"] == {"source": "s1"}
    assert wage["text"]["question"]
    assert wage["text"]["where_to_find"]
    assert all(question["text"] is not None for question in result["missing"])


def test_facts_are_append_only(client: TestClient) -> None:
    assessment = _single_employee(client)
    key = "src.s1.gross_wage"
    client.put(f"/assessments/{assessment}/facts/{key}", json={"value": "52000"})
    assert client.delete(f"/assessments/{assessment}/facts/{key}").status_code == 204
    entry = next(f for f in client.get(f"/assessments/{assessment}/facts").json() if f["key"] == key)
    assert entry["current"] is None
    assert [h["deleted"] for h in entry["history"]] == [False, False, True]
    assert [h["value"] for h in entry["history"]] == ["51266.00", "52000.00", None]
    assert [h["superseded_by"] is not None for h in entry["history"]] == [True, True, False]
    assert client.delete(f"/assessments/{assessment}/facts/{key}").status_code == 404


def test_origin_priority_in_facts_and_result(client: TestClient) -> None:
    assessment = _single_employee(client)
    key = "src.s1.gross_wage"
    client.put(f"/assessments/{assessment}/facts/{key}", json={"value": "40000", "origin": "estimate"})
    entry = next(f for f in client.get(f"/assessments/{assessment}/facts").json() if f["key"] == key)
    assert entry["current"] == {"value": "51266.00", "origin": "user"}


def test_export_import_round_trip(client: TestClient) -> None:
    assessment = _joint_couple(client)
    client.put(f"/assessments/{assessment}/claims/waive_loss_carryback", json={"value": True})
    before = client.get(f"/assessments/{assessment}/result").json()
    exported = client.get(f"/assessments/{assessment}/export").json()
    assert exported["format"] == "opensteuer-case"
    household = client.get(f"/assessments/{assessment}").json()["household_id"]
    imported = client.post(f"/households/{household}/import", json=exported)
    assert imported.status_code == 201, imported.text
    after = client.get(f"/assessments/{imported.json()['id']}/result").json()
    assert after == before
    assert client.get(f"/assessments/{imported.json()['id']}/export").json() == exported


def test_import_rejects_foreign_documents(client: TestClient) -> None:
    household = client.post("/households", json={"name": "H"}).json()["id"]
    assert client.post(f"/households/{household}/import", json={"format": "other"}).status_code == 422
    bad = {"format": "opensteuer-case", "version": 1, "assessment": {"year": 2026, "filing": "triple"}}
    assert client.post(f"/households/{household}/import", json=bad).status_code == 422


def test_crud_and_delete(client: TestClient) -> None:
    assessment = _single_employee(client)
    assert client.patch(f"/assessments/{assessment}", json={"label": "2026"}).json()["label"] == "2026"
    view = client.get(f"/assessments/{assessment}").json()
    assert [e["id"] for e in view["entities"]] == ["a", "s1"]
    assert client.delete(f"/assessments/{assessment}/entities/a").status_code == 409
    assert client.delete(f"/assessments/{assessment}/entities/s1").status_code == 204
    assert client.delete(f"/assessments/{assessment}").status_code == 204
    assert client.get(f"/assessments/{assessment}").status_code == 404
    assert client.get("/households").json()[0]["name"] == "Test household"


def test_entity_rules(client: TestClient) -> None:
    assessment = new_assessment(client)
    _entity(client, assessment, kind="taxpayer", id="a")
    second = client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "b"})
    assert second.status_code == 409
    duplicate = client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    assert duplicate.status_code == 409
    orphan = client.post(
        f"/assessments/{assessment}/entities",
        json={"kind": "source", "id": "s1", "source_kind": "employment"},
    )
    assert orphan.status_code == 422
    _entity(client, assessment, kind="child", id="k1", links=[{"taxpayer_id": "a", "relation": "own"}])
    put = client.put(
        f"/assessments/{assessment}/facts/link.k1.a.other_parent_full_share", json={"value": True}
    )
    assert put.status_code == 200


def test_fact_validation(client: TestClient) -> None:
    assessment = _single_employee(client)
    base = f"/assessments/{assessment}/facts"
    assert client.put(f"{base}/src.s1.nothing", json={"value": "1"}).status_code == 422
    assert client.put(f"{base}/src.zz.gross_wage", json={"value": "1"}).status_code == 422
    assert client.put(f"{base}/src.s1.gross_wage", json={"value": "abc"}).status_code == 422
    assert client.put(f"{base}/src.s1.gross_wage", json={"value": "1.234"}).status_code == 422
    assert client.put(f"{base}/src.s1.tax_class", json={"value": "9"}).status_code == 422
    assert client.put(f"{base}/tp.a.church_member", json={"value": "yes"}).status_code == 422
    assert client.put(f"{base}/src.s1.commuting_km", json={"value": "1.5"}).status_code == 422
    assert client.put(f"{base}/tp.a.birth_date", json={"value": "yesterday"}).status_code == 422
    assert client.put(f"{base}/src.s1.gross_wage", json={"value": "1", "origin": "bogus"}).status_code == 422


def test_validation_errors_do_not_echo_input(client: TestClient) -> None:
    secret = "SECRET-VALUE-12345"
    for response in (
        client.post("/households", json={"name": ["x"], "extra": secret}),
        client.post("/households", json={"name": 1, "other": {"x": secret}}),
        client.get("/assessments/" + secret),
    ):
        assert response.status_code == 422
        assert secret not in response.text
        assert all("input" not in item for item in response.json()["detail"])
    assessment = _single_employee(client)
    rejected = client.put(f"/assessments/{assessment}/facts/src.s1.gross_wage", json={"value": secret})
    assert rejected.status_code == 422
    assert secret not in rejected.text


def test_derivation_shows_statutory_values_with_unit_and_citation(client: TestClient) -> None:
    assessment = _single_employee(client)
    steps = client.get(f"/assessments/{assessment}/derivation/work_expenses?entity=a").json()["steps"]
    values = {p["key"]: p for step in steps for p in step["parameters"]}
    lump_sum = values["employment.employee_lump_sum"]
    assert lump_sum["text"] == "1.230\u00a0€"
    assert lump_sum["citation"] == "§ 9a Satz 1 Nr. 1 Buchst. a EStG"
    # A table has no single value to show; its citation still says where to look.
    tiers = values["employment.commuting_allowance_tiers"]
    assert tiers["text"] is None and tiers["citation"].startswith("§ 9")


def test_derivation_tells_the_assessment_from_side_calculations(client: TestClient) -> None:
    assessment = _single_employee(client)
    url = f"/assessments/{assessment}/derivation/solidarity_surcharge"
    step = client.get(url).json()["steps"][-1]
    assert step["context"] == "assessment"
    base = next(i for i in step["inputs"] if i["node"] == "assessed_income_tax")
    assert base["context"] == "surcharge"
    side = client.get(f"/assessments/{assessment}/derivation/{base['node']}?context=surcharge")
    assert side.json()["steps"][-1]["context"] == "surcharge"
    assert client.get(f"{url}?context=nope").status_code == 404


def test_derivation_in_plain_language(client: TestClient) -> None:
    assessment = _single_employee(client)
    steps = client.get(f"/assessments/{assessment}/derivation/tariff_tax").json()["steps"]
    last = steps[-1]
    assert last["node"] == "tariff_tax"
    assert last["value"] == "10548.00"
    assert last["label"] == "Steuer auf dein Einkommen"
    assert last["explanation"]
    assert any(step["facts"] for step in steps)
    assert client.get(f"/assessments/{assessment}/derivation/nope").status_code == 404


def test_catalogue_endpoint(client: TestClient) -> None:
    payload = client.get("/catalogue/2026").json()
    assert payload["language"] == "de"
    assert any(q["pattern"] == "src.{source}.gross_wage" for q in payload["questions"])
    assert client.get("/catalogue/1999").status_code == 422
    assert client.get("/catalogue").json()["years"] == [2023, 2024, 2025, 2026]


def test_result_for_unsupported_case(client: TestClient) -> None:
    assessment = _single_employee(client)
    put_all(client, assessment, {"hh.foreign_tax_paid": "10"})
    result = client.get(f"/assessments/{assessment}/result").json()
    assert result["status"] == "unsupported"
    assert [(r["code"], r["kind"], r["key"]) for r in result["unsupported"]] == [
        ("foreign_tax_other", "not_covered", "hh.foreign_tax_paid")
    ]
    assert result["unsupported"][0]["title"] == "Steuer aus einem anderen Land, aber kein Geld von dort"
    steps = client.get(f"/assessments/{assessment}/derivation/balance").json()["steps"]
    assert steps[-1]["refusal"] == result["unsupported"][0]


def test_contradicting_answers_name_the_item_and_the_question(client: TestClient) -> None:
    assessment = _single_employee(client)
    put_all(client, assessment, {"src.s1.equipment_items": "1", "src.s1.equipment_1_price": "-5"})
    refusals = client.get(f"/assessments/{assessment}/result").json()["unsupported"]
    assert [(r["code"], r["kind"], r["key"], r["entity"], r["item"]) for r in refusals] == [
        ("negative_amount", "entries", "src.s1.equipment_1_price", "s1", 1)
    ]


def test_rental_source_is_accepted_and_computed(client: TestClient) -> None:
    # Share from a separate assessment notice: the loss of 1,000 lowers the taxable 50,000 to 49,000.
    assessment = _single_employee(client)
    _entity(client, assessment, kind="source", id="r1", taxpayer_id="a", source_kind="rental")
    put_all(
        client,
        assessment,
        {"src.r1.rental_property_type": "notice_share", "src.r1.rental_notice_share": "-1000"},
    )
    result = client.get(f"/assessments/{assessment}/result").json()
    assert result["status"] == "complete"
    assert result["values"]["taxable_income"] == "49000.00"


def test_carryforwards_and_claims(client: TestClient) -> None:
    assessment = _single_employee(client)
    items = [{"taxpayer_id": "a", "pot": "loss_10d", "amount": "1000", "origin": "user"}]
    assert client.put(f"/assessments/{assessment}/carryforwards", json=items).status_code == 204
    exported = client.get(f"/assessments/{assessment}/export").json()
    assert exported["assessment"]["carryforwards"][0]["pot"] == "loss_10d"
    unknown = [{"taxpayer_id": "zz", "pot": "loss_10d", "amount": "1", "origin": "user"}]
    assert client.put(f"/assessments/{assessment}/carryforwards", json=unknown).status_code == 422
    assert client.delete(f"/assessments/{assessment}/claims/waive_loss_carryback").status_code == 404


def _taxpayer_with_pots(client: TestClient) -> int:
    assessment = new_assessment(client)
    client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    return assessment


def test_taxpayer_with_claims_or_carryforwards_cannot_be_deleted(client: TestClient) -> None:
    assessment = _taxpayer_with_pots(client)
    items = [{"taxpayer_id": "a", "pot": "loss_10d", "amount": "10", "origin": "user"}]
    assert client.put(f"/assessments/{assessment}/carryforwards", json=items).status_code == 204
    response = client.delete(f"/assessments/{assessment}/entities/a")
    assert response.status_code == 409 and "carry-forwards" in response.json()["detail"]
    client.put(f"/assessments/{assessment}/carryforwards", json=[])
    client.put(f"/assessments/{assessment}/claims/waive_loss_carryback", json={"entity_id": "a"})
    response = client.delete(f"/assessments/{assessment}/entities/a")
    assert response.status_code == 409 and "claim" in response.json()["detail"]
    client.delete(f"/assessments/{assessment}/claims/waive_loss_carryback", params={"entity": "a"})
    assert client.delete(f"/assessments/{assessment}/entities/a").status_code == 204


def test_claims_are_validated_without_echo(client: TestClient) -> None:
    assessment = _taxpayer_with_pots(client)
    url = f"/assessments/{assessment}/claims"
    bad_kind = client.put(f"{url}/secret-kind-xyz", json={})
    assert bad_kind.status_code == 422 and "secret-kind-xyz" not in bad_kind.text
    bad_entity = client.put(f"{url}/waive_loss_carryback", json={"entity_id": "ghost-xyz"})
    assert bad_entity.status_code == 422 and "ghost-xyz" not in bad_entity.text
    assert client.put(f"{url}/waive_loss_carryback", json={"entity_id": "a"}).status_code == 204
    assert client.put(f"{url}/capital_tariff_check", json={}).status_code == 204


def test_import_validates_claims_and_carryforwards(client: TestClient) -> None:
    assessment = _taxpayer_with_pots(client)
    household = client.get(f"/assessments/{assessment}").json()["household_id"]
    case = client.get(f"/assessments/{assessment}/export").json()
    for claims, pots in (
        ([{"kind": "unknown_kind", "entity_id": None, "value": True}], []),
        ([{"kind": "waive_loss_carryback", "entity_id": "ghost", "value": True}], []),
        ([], [{"taxpayer_id": "ghost", "pot": "loss_10d", "amount": "1", "origin": "user"}]),
    ):
        broken = {**case, "assessment": {**case["assessment"], "claims": claims, "carryforwards": pots}}
        response = client.post(f"/households/{household}/import", json=broken)
        assert response.status_code == 422, response.text
    assert len(client.get(f"/households/{household}/assessments").json()) == 1


def test_incomplete_case_exports_and_imports(client: TestClient) -> None:
    assessment = new_assessment(client, "joint")
    client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    client.put(f"/assessments/{assessment}/facts/tp.a.church_member", json={"value": False})
    assert client.get(f"/assessments/{assessment}/result").status_code == 409
    exported = client.get(f"/assessments/{assessment}/export")
    assert exported.status_code == 200
    household = client.get(f"/assessments/{assessment}").json()["household_id"]
    imported = client.post(f"/households/{household}/import", json=exported.json())
    assert imported.status_code == 201, imported.text
    again = client.get(f"/assessments/{imported.json()['id']}/export").json()
    assert again["assessment"] == exported.json()["assessment"]


def test_unknown_host_header_is_rejected(client: TestClient) -> None:
    assert client.get("/households", headers={"host": "evil.example.org"}).status_code == 400


def test_data_is_committed_before_the_response_is_sent() -> None:
    order: list[str] = []
    app = create_app("sqlite://")

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b'{"name": "Test"}', "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            order.append(str(message["status"]))

    def committed(_: Session) -> None:
        order.append("commit")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/households",
        "raw_path": b"/households",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"localhost"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("127.0.0.1", 1),
    }
    event.listen(Session, "after_commit", committed)
    try:
        asyncio.run(app(scope, receive, send))
    finally:
        event.remove(Session, "after_commit", committed)
    assert order == ["commit", "201"]


def test_changes_of_a_step_are_stored_together(client: TestClient) -> None:
    assessment = new_assessment(client)
    body = {
        "add": [
            {"kind": "taxpayer", "id": "a", "label": "Anna"},
            {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
        ],
        "facts": [
            {"key": "tp.a.birth_date", "value": "1990-04-12"},
            {"key": "src.s1.gross_wage", "value": "51266.00"},
        ],
        "interview": {"seen": ["f:about:a"]},
    }
    stored = client.post(f"/assessments/{assessment}/changes", json=body)
    assert stored.status_code == 200, stored.text
    assert stored.json()["assessment"] == client.get(f"/assessments/{assessment}").json()
    assert stored.json()["facts"] == client.get(f"/assessments/{assessment}/facts").json()
    assert {f["key"]: f["current"]["value"] for f in stored.json()["facts"]} == {
        "tp.a.birth_date": "1990-04-12",
        "src.s1.gross_wage": "51266.00",
    }

    # None removes the value of every origin; removing what is not there is no error.
    client.put(
        f"/assessments/{assessment}/facts/tp.a.birth_date", json={"value": "1990-04-13", "origin": "document"}
    )
    gone = {
        "facts": [{"key": "tp.a.birth_date", "value": None}, {"key": "tp.a.state", "value": None}],
        "remove": ["s1"],
    }
    left = client.post(f"/assessments/{assessment}/changes", json=gone).json()
    assert [f["key"] for f in left["facts"] if f["current"]] == []
    assert [e["id"] for e in left["assessment"]["entities"]] == ["a"]


@pytest.mark.parametrize(
    "bad",
    [
        {"facts": [{"key": "tp.a.birth_date", "value": "31.02.1990"}]},
        {"facts": [{"key": "tp.a.no_such_key", "value": True}]},
        {"facts": [{"key": "tp.a.church_member", "value": True, "origin": "nobody"}]},
        {"facts": [{"key": "tp.b.church_member", "value": None}]},
        {"remove": ["nobody"]},
        {"add": [{"kind": "source", "id": "s2", "taxpayer_id": "nobody", "source_kind": "pension"}]},
    ],
)
def test_one_bad_change_leaves_nothing_stored(client: TestClient, bad: dict[str, Any]) -> None:
    assessment = new_assessment(client)
    client.post(f"/assessments/{assessment}/entities", json={"kind": "taxpayer", "id": "a"})
    good: dict[str, Any] = {
        "add": [{"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"}],
        "facts": [{"key": "src.s1.gross_wage", "value": "51266.00"}],
        "remove": [],
        "interview": {"seen": ["x"]},
    }
    body = {**good, **{part: good[part] + entries for part, entries in bad.items()}}
    before = client.get(f"/assessments/{assessment}").json()
    answer = client.post(f"/assessments/{assessment}/changes", json=body)
    assert answer.status_code in (404, 422)
    assert "31.02.1990" not in answer.text
    assert client.get(f"/assessments/{assessment}").json() == before
    assert client.get(f"/assessments/{assessment}/facts").json() == []


def test_database_files_use_the_write_ahead_log(tmp_path: Path) -> None:
    factory = make_session_factory(f"sqlite:///{tmp_path}/case.db")
    with factory() as session:
        assert session.scalar(text("PRAGMA journal_mode")) == "wal"
        assert session.scalar(text("PRAGMA synchronous")) == 1


def test_an_answer_said_aloud_counts_like_a_typed_one(client: TestClient) -> None:
    assessment = _single_employee(client)
    key = "src.s1.gross_wage"

    def store(value: str | None, **origin: str) -> Any:
        change = {"key": key, "value": value, **origin}
        stored = client.post(f"/assessments/{assessment}/changes", json={"facts": [change]})
        assert stored.status_code == 200, stored.text
        return next(f for f in stored.json()["facts"] if f["key"] == key)

    said = store("60000", origin="voice")
    assert (said["current"], said["conflict"]) == ({"value": "60000.00", "origin": "voice"}, False)
    # A value the person confirmed is no estimate: the result stays final.
    assert client.get(f"/assessments/{assessment}/result").json()["status"] == "complete"
    typed = store("61000")
    assert (typed["current"], typed["conflict"]) == ({"value": "61000.00", "origin": "user"}, False)
    store("62000", origin="voice")
    assert store(None)["current"] is None


def test_answers_of_the_assistant(client: TestClient) -> None:
    """They rank below the word of the person and above documents, and an export keeps whose they are."""
    case = employee(client)
    at = f"/assessments/{case}/facts/src.s1.commuting_km"
    for origin, value in (("document", "10"), ("assistant", "20"), ("prefill", "15")):
        assert client.put(at, json={"value": value, "origin": origin}).status_code == 200

    def current(assessment: int) -> dict[str, str]:
        facts = client.get(f"/assessments/{assessment}/facts").json()
        found: dict[str, str] = next(f["current"] for f in facts if f["key"] == "src.s1.commuting_km")
        return found

    assert current(case) == {"value": "20", "origin": "assistant"}
    copy = client.post("/import", json=client.get(f"/assessments/{case}/export").json()).json()["id"]
    assert current(copy) == {"value": "20", "origin": "assistant"}
    assert client.put(at, json={"value": "30"}).status_code == 200
    assert current(case) == {"value": "30", "origin": "user"}
    refused = client.put(at, json={"value": "40", "origin": "assistant"})
    assert refused.status_code == 409 and current(case)["value"] == "30"


def test_every_wrong_answer_is_named(client: TestClient) -> None:
    case = employee(client)
    facts = [
        {"key": "src.s1.commuting_km", "value": "12"},
        {"key": "src.s1.commuting_days", "value": "many"},
        {"key": "src.nope.gross_wage", "value": "1"},
    ]
    reply = client.post(f"/assessments/{case}/changes", json={"facts": facts})
    assert reply.status_code == 422
    assert reply.json()["fields"].keys() == {"src.s1.commuting_days", "src.nope.gross_wage"}
    assert "src.s1.commuting_km" not in [f["key"] for f in client.get(f"/assessments/{case}/facts").json()]


def test_scenarios_store_nothing(client: TestClient) -> None:
    case = employee(client)
    at = f"/assessments/{case}"
    before = client.get(f"{at}/facts").json()
    scenarios = [{}, {"src.s1.gross_wage": "60000"}, {"src.s1.tax_class": None}]
    present, more, unknown = client.post(f"{at}/what-if", json={"scenarios": scenarios}).json()
    assert present == {"balance": "548.00", "missing": [], "unsupported": []}
    assert Decimal(more["balance"]) > Decimal(present["balance"])
    assert unknown["balance"] is None and unknown["missing"] == ["src.s1.tax_class"]
    assert client.get(f"{at}/facts").json() == before
