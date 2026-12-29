"""Crypto files through the API: import, questions, result, take-over (docs/app/e5a-crypto-import.md)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from conftest import new_assessment
from fastapi.testclient import TestClient
from opensteuer_app.crypto_readers import READERS, TEMPLATE_HEADER

HEADER = ";".join(TEMPLATE_HEADER)
BUY = "01.02.2025;;Kauf;Börse;BTC;1;;;1000"
OLD = "01.02.2023;;Kauf;Börse;BTC;1;;;500"
SELL = "01.05.2025;;Verkauf;Börse;BTC;1;;;2500"


def case(client: TestClient, year: int = 2025) -> str:
    number = new_assessment(client, year=year)
    client.post(f"/assessments/{number}/entities", json={"kind": "taxpayer", "id": "a"})
    return f"/assessments/{number}"


def table(*lines: str) -> bytes:
    width = len(TEMPLATE_HEADER)
    return "\n".join(
        [HEADER, *(";".join((line.split(";") + [""] * width)[:width]) for line in lines)]
    ).encode()


def add(client: TestClient, base: str, data: bytes, name: str = "a.csv", status: int = 201) -> Any:
    response = client.post(f"{base}/crypto/a/files", params={"name": name}, content=data)
    assert response.status_code == status, response.text
    return response.json()


def answer(client: TestClient, base: str, **body: Any) -> Any:
    response = client.post(f"{base}/crypto/a/answers", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def facts(client: TestClient, base: str) -> dict[str, Any]:
    return {f["key"]: f["current"] and f["current"]["value"] for f in client.get(f"{base}/facts").json()}


def test_from_a_file_to_the_questions_of_the_tax_return(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table(BUY, SELL, "02.05.2025;;Staking;Börse;ETH;1;;;300"))
    assert [(f["name"], f["events"], f["reader"]) for f in view["files"]] == [("a.csv", 3, "template")]
    assert not any(view["questions"].values())
    assert view["limits"]["sales"]["net"] == "1500.00"
    assert view["limits"]["sales"]["taxable"] == "1500.00"
    assert view["limits"]["rewards"]["taxable"] == "300.00"
    bitcoin = view["coins"][0]
    assert (bitcoin["coin"], bitcoin["bought"], bitcoin["sold"], bitcoin["gain"]) == (
        "BTC",
        "1",
        "1",
        "1500.00",
    )
    assert bitcoin["sales"][0]["state"] == "taxable"
    taken = client.post(f"{base}/crypto/a/take", json={})
    assert taken.status_code == 200, taken.text
    assert facts(client, base) == {
        "tp.a.private_sales_gains": "1500.00",
        "tp.a.private_sales_losses": "0.00",
        "tp.a.crypto_services_income": "300.00",
    }
    assert all(each["done"] for each in taken.json()["crypto"]["taking"].values())


def test_the_limit_counts_other_private_sales_too(client: TestClient) -> None:
    base = case(client)
    client.put(f"{base}/facts/tp.a.private_sales_gains", json={"value": "600"})
    small = "01.05.2025;;Verkauf;Börse;BTC;1;;;1500"
    view = add(client, base, table(BUY, small))
    # 500 alone would be free, together with the 600 of the other sales it is not.
    assert view["limits"]["sales"] == {
        "net": "1100.00",
        "limit": "1000",
        "taxable": "1100.00",
        "refusal": None,
    }
    assert view["taking"]["private_sales_gains"] == {
        "crypto": "500.00",
        "others": "600.00",
        "stored": "600.00",
        "ask": True,
        "done": False,
    }
    asked = client.post(f"{base}/crypto/a/take", json={})
    assert (asked.status_code, asked.json()["detail"]) == (409, "others_needed")
    client.post(f"{base}/crypto/a/take", json={"others": {"private_sales_gains": "600"}})
    assert facts(client, base)["tp.a.private_sales_gains"] == "1100.00"
    # Taken over twice, the coins still count once.
    client.post(f"{base}/crypto/a/take", json={})
    assert facts(client, base)["tp.a.private_sales_gains"] == "1100.00"


def test_the_same_movement_in_two_files_counts_once(client: TestClient) -> None:
    base = case(client)
    first = add(client, base, table(BUY))
    assert add(client, base, table(BUY), "copy.csv", 409)["detail"] == "known_file"
    second = add(client, base, table(BUY, SELL), "b.csv")
    assert [(f["events"], f["known"]) for f in second["files"]] == [(1, 0), (1, 1)]
    assert second["limits"]["sales"]["net"] == "1500.00"
    # The purchase is still in the second file.
    left = client.delete(f"{base}/crypto/a/files/{first['files'][0]['id']}").json()
    assert left["limits"]["sales"]["net"] == "1500.00"
    empty = client.delete(f"{base}/crypto/a/files/{left['files'][0]['id']}").json()
    assert (empty["files"], empty["coins"]) == ([], [])


def test_a_missing_purchase_is_asked_and_never_costs_nothing(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table(SELL))
    question = view["questions"]["purchases"][0]
    assert (question["coin"], question["quantity"], question["wallet"]) == ("BTC", "1", "Börse")
    assert (view["taking"], view["coins"][0]["gain"]) == (None, None)
    assert client.post(f"{base}/crypto/a/take", json={}).json()["detail"] == "questions_open"
    bought = {"wallet": "Börse", "coin": "BTC", "quantity": "1", "acquired": "2024-06-01", "cost": "900"}
    view = answer(client, base, purchases=[bought])
    assert view["limits"]["sales"]["net"] == "1600.00"
    assert view["answered"] == 1
    view = answer(client, base, clear=True)
    assert (view["answered"], len(view["questions"]["purchases"])) == (0, 1)


def test_rejected_rows_block_until_the_person_has_decided(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table(BUY, SELL, "x;;Kauf;Börse;BTC;1"))
    assert view["files"][0]["rejected"] == [{"row": 4, "reason": "date", "text": "x Kauf Börse BTC 1"}]
    assert view["taking"] is None
    view = answer(client, base, accept_files=view["questions"]["files"])
    assert view["taking"]["private_sales_gains"]["crypto"] == "1500.00"


def test_coins_that_move_between_own_wallets_are_no_sale(client: TestClient) -> None:
    base = case(client)
    out, into = "01.03.2025;;Ausgang;Börse;BTC;1", "02.03.2025;;Eingang;Stick;BTC;1"
    view = add(client, base, table(BUY, out, into, "01.05.2025;;Verkauf;Stick;BTC;1;;;2500"))
    assert view["limits"]["sales"]["net"] == "1500.00"


def test_coins_that_left_are_asked_about_only_within_the_year(client: TestClient) -> None:
    base = case(client)
    out = "01.03.2025;;Ausgang;Börse;BTC;1"
    question = add(client, base, table(BUY, out))["questions"]["purposes"][0]
    paid = answer(client, base, purposes={question["event"]: "paid"})
    assert [each["event"] for each in paid["questions"]["values"]] == [question["event"]]
    assert answer(client, base, values={question["event"]: "1200"})["limits"]["sales"]["net"] == "200.00"
    own = answer(client, base, purposes={question["event"]: "own"})
    assert (own["coins"][0]["sales"], own["holdings"][0]["wallet"]) == ([], "Eigene Wallet")
    other = case(client)
    assert not any(add(client, other, table(OLD, out))["questions"].values())


def test_coins_that_arrived_need_their_purchase(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table("01.03.2025;;Eingang;Börse;BTC;1", SELL))
    event = view["questions"]["origins"][0]["event"]
    known = answer(client, base, origins={event: {"acquired": "2024-07-01", "cost": "700"}})
    assert known["limits"]["sales"]["net"] == "1800.00"
    # Back from an own wallet: then its purchase is the question.
    own = answer(client, base, origins={event: {"own": True}})
    assert own["questions"]["purchases"][0]["event"] == event


def test_an_airdrop_is_income_only_with_a_service(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table("01.03.2025;;Airdrop;Börse;UNI;10;;;400"))
    event = view["questions"]["airdrops"][0]["event"]
    assert answer(client, base, airdrops={event: True})["limits"]["rewards"]["net"] == "400.00"
    assert answer(client, base, airdrops={event: False})["limits"]["rewards"]["net"] == "0.00"


def test_prices_from_a_file_value_a_swap(client: TestClient) -> None:
    base = case(client)
    swap = "01.05.2025;;Tausch;Börse;BTC;1;ETH;10"
    assert add(client, base, table(BUY, swap))["questions"]["values"][0]["into"] == ["ETH", "10"]
    # 01.05.2025 0:00 UTC
    view = add(client, base, b"1746057600,150,180,140,170,1,1", "ETHEUR_1440.csv")
    assert view["limits"]["sales"]["net"] == "700.00"
    assert view["coins"][0]["sales"][0]["price_from"] == "prices"


def test_both_methods_are_shown_and_the_choice_stays_in_the_next_year(client: TestClient) -> None:
    base = case(client)
    lines = (BUY, "01.03.2025;;Kauf;Börse;BTC;1;;;2000", SELL, "01.02.2026;;Verkauf;Börse;BTC;0,5;;;2000")
    view = add(client, base, table(*lines))
    assert view["methods"] == {"average": "1000.00", "fifo": "1500.00"}
    answer(client, base, method="fifo")
    copy = client.post(f"{base}/years", json={"year": 2026}).json()["id"]
    later = answer(client, f"/assessments/{copy}", method="average")
    # The coins of the second purchase cost 2000; the average of what is left would be the same position's.
    assert later["methods"] == {"average": "1000.00", "fifo": "1000.00"}
    assert later["coins"][0]["sales"][0]["gain"] == "1000.00"


def test_holdings_name_the_day_from_which_selling_is_free(client: TestClient) -> None:
    base = case(client)
    view = add(client, base, table("29.02.2024;;Kauf;Börse;BTC;1;;;100"))
    assert view["holdings"] == [
        {
            "coin": "BTC",
            "wallet": "Börse",
            "acquired": "2024-02-29",
            "quantity": "1",
            "free_from": "2025-03-01",
        }
    ]


def test_the_case_file_carries_the_coins(client: TestClient) -> None:
    base = case(client)
    before = add(client, base, table(BUY, SELL))
    exported = client.get(f"{base}/export").json()
    household = client.post("/households", json={"name": "Copy"}).json()["id"]
    imported = client.post(f"/households/{household}/import", json=exported)
    assert imported.status_code == 201, imported.text
    assert client.get(f"/assessments/{imported.json()['id']}/crypto/a").json() == before
    exported["crypto"]["a"]["events"][0]["time"] = "2025-13-45"
    refused = client.post(f"/households/{household}/import", json=exported)
    assert (refused.status_code, refused.json()["detail"]) == (422, "Invalid case at: crypto")


def test_deleting_the_case_deletes_the_coins(client: TestClient) -> None:
    base = case(client)
    add(client, base, table(BUY))
    assert client.delete(base).status_code == 204
    # SQLite gives the number of a deleted case to the next one.
    assert client.get(f"{case(client)}/crypto/a").json()["files"] == []


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"PK\x03\x04\0\0", "unsupported_type"), (b"a,b\n1,2", "unknown_format"), (HEADER.encode(), "empty")],
)
def test_files_we_do_not_know(client: TestClient, data: bytes, code: str) -> None:
    assert add(client, case(client), data, status=422)["detail"] == code


def test_unknown_people_and_wrong_answers(client: TestClient) -> None:
    base = case(client)
    assert client.get(f"{base}/crypto/b").status_code == 404
    assert client.delete(f"{base}/crypto/a/files/none").status_code == 404
    wrong = {"wallet": "W", "coin": "BTC", "quantity": "1", "acquired": "2024-02-30", "cost": "9"}
    assert client.post(f"{base}/crypto/a/answers", json={"purchases": [wrong]}).status_code == 422


def test_the_template_is_what_its_reader_reads(client: TestClient) -> None:
    response = client.get("/crypto/template.csv")
    assert response.text.lstrip("\ufeff").strip() == HEADER
    assert "attachment" in response.headers["content-disposition"]


def test_names_and_account_numbers_are_not_stored(client: TestClient) -> None:
    base = case(client)
    header = READERS[1].headers[0]
    values = {
        "datetime": "2025-03-01T09:15:30Z",
        "date": "2025-03-01",
        "category": "TRADING",
        "type": "BUY",
        "asset_class": "CRYPTO",
        "symbol": "BTC",
        "shares": "1",
        "price": "100",
        "amount": "-100",
        "currency": "EUR",
        "counterparty_name": "Erika Muster",
        "payment_reference": "Geheim",
    }
    line = ";".join(values.get(name, "") for name in header)
    add(client, base, f"{';'.join(header)}\n{line}".encode())
    stored = json.dumps(client.get(f"{base}/export").json())
    assert "Muster" not in stored and "Geheim" not in stored
