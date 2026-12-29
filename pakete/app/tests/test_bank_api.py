"""Tax certificates of banks through the API: read, confirm, add up, take back."""

from __future__ import annotations

from typing import Any

import pytest
from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from test_bank_certificate import sample

PLAIN = {
    "income": "1.834,56",
    "share_gain": "412,30",
    "allowance": "1.000,00",
    "tax": "208,64",
    "soli": "11,47",
}


def case(client: TestClient, filing: str = "single", year: int = 2025) -> str:
    number = new_assessment(client, filing, year)
    for ref, label in [("a", "Erika"), ("b", "Max")][: 2 if filing == "joint" else 1]:
        body = {"kind": "taxpayer", "id": ref, "label": label}
        assert client.post(f"/assessments/{number}/entities", json=body).status_code == 201
    return f"/assessments/{number}"


def read(client: TestClient, base: str, amounts: dict[str, str], year: int = 2025, **options: Any) -> Any:
    data = sample.bank_certificate(amounts, year, options.pop("layout", "table"), **options)
    response = client.post(f"{base}/bank-certificates/read?person=a", content=data)
    assert response.status_code == 200, response.text
    return response.json()


def take(client: TestClient, base: str, found: Any, status: int = 201, **more: Any) -> Any:
    body = {"certificate": found["certificate"], "owner": found["owner"], **more}
    response = client.post(f"{base}/bank-certificates", json=body)
    assert response.status_code == status, response.text
    return response.json()


def facts(client: TestClient, base: str) -> dict[str, Any]:
    listed = client.get(f"{base}/facts").json()
    return {f["key"].removeprefix("tp."): f["current"]["value"] for f in listed if f["current"]}


def test_from_the_file_to_the_questions(client: TestClient) -> None:
    base = case(client)
    found = read(client, base, PLAIN | {"insurance": "50,00"}, extra=[("Sonderposten", "3,00")])
    assert (found["year"], found["issuer"], found["holders"]) == (2025, "Musterbank AG", ["Erika Musterfrau"])
    assert (found["blocked"], found["unread"], found["owner"]) == (None, [], "a")
    assert [(f["label"], f["value"]) for f in found["fields"]] == [
        ("Zinsen und Dividenden", "1422.26"),
        ("Aktien: Gewinn oder Verlust", "412.30"),
        ("Steuer, von der Bank abgezogen", "208.64"),
        ("Soli, von der Bank abgezogen", "11.47"),
    ]
    assert found["fields"][0]["parts"] == [
        {"name": "Höhe der Kapitalerträge", "zeile": "7", "amount": "1834.56", "minus": False},
        {"name": "Gewinn aus Aktienveräußerungen", "zeile": "8", "amount": "412.30", "minus": True},
    ]
    assert [each["zeile"] for each in found["aside"]] == ["16 oder 17"]
    assert [each["zeile"] for each in found["attention"]] == ["30"]
    assert found["unknown"] == ["Sonderposten 3,00 EUR"]
    # Nothing is stored before the confirmation.
    assert facts(client, base) == {}
    assert client.get(f"{base}/bank-certificates").json() == []
    answer = take(client, base, found)
    assert [c["issuer"] for c in answer["certificates"]] == ["Musterbank AG"]
    assert [each["amount"] for each in answer["certificates"][0]["attention"]] == ["50.00"]
    assert facts(client, base) == {
        "a.cap_other": "1422.26",
        "a.cap_shares": "412.30",
        "a.capital_tax_withheld": "208.64",
        "a.capital_soli_withheld": "11.47",
    }


def test_several_certificates_add_up_and_can_be_taken_back(client: TestClient) -> None:
    base = case(client)
    take(client, base, read(client, base, PLAIN))
    second = read(client, base, {"income": "100,00", "share_loss": "50,00"}, bank="Zweitbank AG")
    assert second["typed"] == {"a": []}
    listed = take(client, base, second)["certificates"]
    assert (facts(client, base)["a.cap_other"], facts(client, base)["a.cap_shares"]) == ("1522.26", "362.30")
    first = next(c["id"] for c in listed if c["issuer"] == "Musterbank AG")
    assert client.delete(f"{base}/bank-certificates/{first}").json()["kept"] == []
    assert facts(client, base) == {"a.cap_other": "100.00", "a.cap_shares": "-50.00"}
    last = next(c["id"] for c in listed if c["id"] != first)
    assert client.delete(f"{base}/bank-certificates/{last}").json()["certificates"] == []
    assert facts(client, base) == {}
    assert client.delete(f"{base}/bank-certificates/{last}").status_code == 404


def test_the_same_certificate_counts_once(client: TestClient) -> None:
    base = case(client)
    found = read(client, base, PLAIN)
    take(client, base, found)
    assert read(client, base, PLAIN)["blocked"] == "known"
    # Downloaded once more: other bytes, the same content.
    assert read(client, base, PLAIN, layout="pattern")["blocked"] == "known"
    assert take(client, base, found, 409)["detail"] == "known"
    assert facts(client, base)["a.cap_other"] == "1422.26"


def test_answers_that_were_deleted_make_room_for_the_certificate_again(client: TestClient) -> None:
    base = case(client)
    take(client, base, read(client, base, PLAIN))
    gone = [{"key": f"tp.{key}", "value": None} for key in facts(client, base)]
    assert client.post(f"{base}/changes", json={"facts": gone}).status_code == 200
    assert client.get(f"{base}/bank-certificates").json() == []
    assert read(client, base, PLAIN)["blocked"] is None


@pytest.mark.parametrize(("choice", "other"), [("add", "1722.26"), ("replace", "1422.26")])
def test_amounts_typed_before_have_to_be_decided(client: TestClient, choice: str, other: str) -> None:
    base = case(client)
    put_all(client, int(base.split("/")[-1]), {"tp.a.cap_other": "300", "tp.a.cap_foreign_tax": "7.00"})
    found = read(client, base, PLAIN)
    assert [each["value"] for each in found["typed"]["a"]] == ["300.00", "7.00"]
    assert take(client, base, found, 409)["detail"] == "existing_needed"
    listed = take(client, base, found, existing=choice)["certificates"]
    now = facts(client, base)
    assert now["a.cap_other"] == other
    assert now.get("a.cap_foreign_tax") == ("7.00" if choice == "add" else None)
    client.delete(f"{base}/bank-certificates/{listed[0]['id']}")
    assert facts(client, base).get("a.cap_other") == ("300.00" if choice == "add" else None)


def test_an_answer_changed_afterwards_stays(client: TestClient) -> None:
    base = case(client)
    listed = take(client, base, read(client, base, PLAIN))["certificates"]
    put_all(client, int(base.split("/")[-1]), {"tp.a.cap_other": "1400"})
    answer = client.delete(f"{base}/bank-certificates/{listed[0]['id']}").json()
    assert answer["kept"] == ["Zinsen und Dividenden"]
    assert facts(client, base) == {"a.cap_other": "1400.00"}


def test_a_joint_account_is_halved_for_a_joint_return(client: TestClient) -> None:
    base = case(client, "joint")
    found = read(client, base, PLAIN, holders=("Frau Erika Musterfrau", "Herrn Max Mustermann"))
    assert (found["owner"], found["blocked"]) == ("both", None)
    assert take(client, base, found)["certificates"][0]["owner"] is None
    now = facts(client, base)
    assert (now["a.cap_other"], now["b.cap_other"]) == ("711.13", "711.13")
    assert (now["a.capital_soli_withheld"], now["b.capital_soli_withheld"]) == ("5.74", "5.73")


def test_church_tax_of_a_joint_account_belongs_to_the_member(client: TestClient) -> None:
    base = case(client, "joint")
    put_all(client, int(base.split("/")[-1]), {"tp.a.church_member": False, "tp.b.church_member": True})
    amounts = {"income": "4.000,00", "tax": "978,00", "soli": "53,79", "church": "88,02"}
    found = read(client, base, amounts, holders=("Erika Musterfrau", "Max Mustermann"))
    take(client, base, found)
    now = facts(client, base)
    assert now["b.capital_church_tax_withheld"] == "88.02"
    assert "a.capital_church_tax_withheld" not in now


def test_the_name_on_the_certificate_decides_between_spouses(client: TestClient) -> None:
    base = case(client, "joint")
    assert read(client, base, PLAIN, holders=("Max Mustermann",))["owner"] == "b"


def test_two_names_without_a_joint_return_are_refused(client: TestClient) -> None:
    base = case(client)
    found = read(client, base, PLAIN, holders=("Erika Musterfrau", "Max Mustermann"))
    assert (found["blocked"], found["certificate"]) == ("two_people", None)


def test_only_the_year_of_the_case_counts(client: TestClient) -> None:
    base = case(client, year=2026)
    found = read(client, base, PLAIN)
    assert (found["blocked"], found["year"], found["fields"]) == ("other_year", 2025, [])
    assert read(client, base, PLAIN, 2026)["blocked"] is None


def test_amounts_that_contradict_each_other_are_not_taken(client: TestClient) -> None:
    base = case(client)
    assert read(client, base, PLAIN | {"tax": "2.086,40"})["blocked"] == "sums"
    unread = read(client, base, PLAIN | {"tax": "208.64"})
    assert (unread["blocked"], unread["unread"][0]["name"]) == ("unread", "Kapitalertragsteuer")
    assert unread["certificate"] is None
    unusual = read(client, base, {"income": "5.000,00", "tax": "0,00", "soli": "0,00"})
    assert (unusual["blocked"], unusual["notes"]) == (None, ["tax_unusual"])


def test_a_negative_foreign_tax_is_named_and_not_taken(client: TestClient) -> None:
    base = case(client)
    found = read(client, base, {"income": "10,00", "foreign_open": "-5,00"})
    assert [each["amount"] for each in found["attention"]] == ["-5.00"]
    assert [each["suffix"] for each in found["fields"]] == ["cap_other"]


def test_a_corrected_certificate_waits_for_the_old_one_to_go(client: TestClient) -> None:
    base = case(client)
    old = take(client, base, read(client, base, PLAIN))["certificates"][0]["id"]
    note = [("Nach § 45a Absatz 5 EStG wurde die Steuerbescheinigung berichtigt.", "")]
    new = PLAIN | {"income": "1.900,00", "tax": "225,00", "soli": "12,37"}
    assert read(client, base, new, extra=note)["blocked"] == "corrected"
    client.delete(f"{base}/bank-certificates/{old}")
    assert read(client, base, new, extra=note)["blocked"] is None


def test_a_return_that_was_sent_stays_as_it_is(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    base = case(client)
    found = read(client, base, PLAIN)
    listed = take(client, base, found)["certificates"]
    monkeypatch.setattr("opensteuer_app.service.is_locked", lambda *_: True)
    assert client.post(f"{base}/bank-certificates/read?person=a", content=b"%PDF-").status_code == 409
    assert take(client, base, found, 409)
    assert client.delete(f"{base}/bank-certificates/{listed[0]['id']}").status_code == 409


def test_a_case_file_carries_the_certificates(client: TestClient) -> None:
    base = case(client)
    take(client, base, read(client, base, PLAIN))
    file = client.get(f"{base}/export").json()
    copy = client.post("/import", json=file)
    assert copy.status_code == 201, copy.text
    other = f"/assessments/{copy.json()['id']}"
    assert read(client, other, PLAIN)["blocked"] == "known"
    file["bank_certificates"]["certificates"][0]["shares"] = {"tp.z.cap_other": "1.00"}
    assert client.post("/import", json=file).status_code == 422
    # Another year starts without them.
    assert client.delete(base).status_code == 204


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"\x89PNG\r\n\x1a\n", "unsupported_type"), (b"%PDF-1.4 broken", "unsupported_type")],
)
def test_other_files_are_refused(client: TestClient, data: bytes, code: str) -> None:
    response = client.post(f"{case(client)}/bank-certificates/read?person=a", content=data)
    assert (response.status_code, response.json()["detail"]) == (422, code)


def test_a_made_up_line_is_refused(client: TestClient) -> None:
    base = case(client)
    found = read(client, base, PLAIN)
    found["certificate"]["lines"].append(["bonus", "1.00"])
    assert take(client, base, found, 422)["detail"] == "unknown_line"
