"""What a case for another year takes over, what it only remembers, and the cases of the same people."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from opensteuer_app import database
from opensteuer_app.api import create_app
from opensteuer_app.catalogue import available_years, lasting_rules, load_catalogue
from opensteuer_app.overview import filing_state
from sqlalchemy import create_engine, text

LINKS = [{"taxpayer_id": "p1"}, {"taxpayer_id": "p2"}]


def _case(
    client: TestClient, *sources: tuple[str, str, str], filing: str = "single", year: int = 2025
) -> int:
    """`sources`: id, owner and kind. A couple has a child."""
    case = new_assessment(client, filing=filing, year=year)
    couple = filing == "joint"
    add = [{"kind": "taxpayer", "id": "p1", "label": "Jana"}]
    if couple:
        add.append({"kind": "taxpayer", "id": "p2", "label": "Tom"})
        add.append({"kind": "child", "id": "k1", "label": "Lina", "links": LINKS})
    add += [
        {"kind": "source", "id": ref, "taxpayer_id": owner, "source_kind": kind, "label": f"Name of {ref}"}
        for ref, owner, kind in sources
    ]
    response = client.post(f"/assessments/{case}/changes", json={"add": add})
    assert response.status_code == 200, response.text
    client.patch(f"/assessments/{case}", json={"label": "Jana und Tom" if couple else "Jana"})
    put_all(client, case, {"tp.p1.birth_date": "1987-06-02"})
    if couple:
        put_all(client, case, {"tp.p2.birth_date": "1985-11-14", "child.k1.birth_date": "2020-04-08"})
    return case


def _start(client: TestClient, case: int, year: int = 2026, **more: Any) -> dict[str, Any]:
    response = client.post(f"/assessments/{case}/years", json={"year": year, **more})
    assert response.status_code == 201, response.text
    return response.json()


def _facts(client: TestClient, case: int, prefix: str = "") -> dict[str, Any]:
    rows = client.get(f"/assessments/{case}/facts").json()
    return {
        r["key"].removeprefix(prefix): r["current"]["value"]
        for r in rows
        if r["current"] and r["key"].startswith(prefix)
    }


def test_the_rules_name_questions_that_exist() -> None:
    entries = [entry for year in available_years() for entry in load_catalogue(year).entries]
    keys = {entry.key for entry in entries}
    rules = lasting_rules()
    named = [*rules["lasting"], *rules["opening"], *rules["ends"], *rules["refers_to"]]
    assert set(named) <= keys
    assert len(set(rules["lasting"])) == len(rules["lasting"])
    assert not set(rules["lasting"]) & set(rules["opening"])
    # An entry of a list only lasts together with the length of the list.
    lasting = {entry.key for entry in entries if entry.lasting}
    for entry in entries:
        if entry.lasting and entry.repeat:
            assert f"{entry.key.rsplit('.', 1)[0]}.{entry.repeat}" in lasting, entry.key


def test_amounts_of_the_year_are_only_remembered(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"))
    put_all(
        client,
        source,
        {
            "src.s1.gross_wage": "51266",
            "src.s1.tax_class": "1",
            "src.s1.commuting_days": "200",
            "src.s1.commuting_km": "18",
            "hh.donations": "250",
            "tp.p1.other_insurance": "0",
        },
    )
    case = _start(client, source)
    facts = _facts(client, case["id"])
    assert facts == {"tp.p1.birth_date": "1987-06-02", "src.s1.commuting_km": "18"}
    assert case["previous"]["year"] == 2025
    # Neither a choice, nor a nothing, nor what was taken over already.
    assert case["previous"]["values"] == {
        "src.s1.gross_wage": "51266.00",
        "src.s1.commuting_days": "200",
        "hh.donations": "250.00",
    }
    # The deleted employer is not remembered either.
    client.post(f"/assessments/{case['id']}/changes", json={"remove": ["s1"]})
    left = client.get(f"/assessments/{case['id']}").json()["previous"]["values"]
    assert left == {"hh.donations": "250.00"}


def test_chosen_topics_come_along_without_the_events(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"))
    chosen = {"employment": True, "work_costs": True, "severance": True, "rental": False}
    client.patch(
        f"/assessments/{source}",
        json={"interview": {"topics": {"p1": chosen}, "seen": ["group:x"]}},
    )
    put_all(client, source, {"src.s1.commuting_km": "18"})
    interview = _start(client, source)["interview"]
    assert interview["from_year"] == 2025 and "seen" not in interview
    # The commute has an answer, although nobody chose the tile (an imported case).
    assert interview["topics"] == {
        "p1": {"commute": True, "employment": True, "work_costs": True},
    }


def test_chosen_pictures_come_along_with_the_amount_to_be_asked_again(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"))
    chosen = {
        "other_insurance:p1": {"liability": {"amount": "89,90", "per": "year"}},
        "work_costs:gone": {"union": {"amount": "12", "per": "month"}},
    }
    client.patch(f"/assessments/{source}", json={"interview": {"picks": chosen}})
    assert _start(client, source)["interview"]["picks"] == {
        "other_insurance:p1": {"liability": {"amount": "", "per": "year", "last": "89,90"}},
    }


def test_a_rented_home_comes_along_until_it_is_given_up(client: TestClient) -> None:
    source = _case(client, ("r1", "p1", "rental"), ("r2", "p1", "rental"))
    for ref in ("r1", "r2"):
        put_all(
            client,
            source,
            {
                f"src.{ref}.rental_acquired_date": "2019-05-01",
                f"src.{ref}.rental_cost_total": "240000",
            },
        )
    put_all(client, source, {"src.r2.rental_end_date": "2025-09-30"})
    case = _start(client, source)
    assert [e["id"] for e in case["entities"]] == ["p1", "r1"]
    assert _facts(client, case["id"], "src.r1.") == {
        "rental_acquired_date": "2019-05-01",
        "rental_cost_total": "240000.00",
    }
    # In the year before, the home that was sold later still belongs to them.
    assert [e["id"] for e in _start(client, source, 2024)["entities"]] == ["p1", "r1", "r2"]
    # Before the purchase there is none.
    put_all(client, source, {"src.r1.rental_acquired_date": "2024-02-01"})
    assert [e["id"] for e in _start(client, source, 2023)["entities"]] == ["p1", "r2"]


def test_a_purchase_without_a_year_keeps_the_year_of_its_case(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"))
    put_all(client, source, {"src.s1.equipment_items": 1, "src.s1.equipment_1_price": "1500"})
    case = _start(client, source)["id"]
    assert _facts(client, case, "src.s1.") == {
        "equipment_items": "1",
        "equipment_1_price": "1500.00",
        "equipment_1_year": "2025",
    }
    # It did not exist in the year before.
    earlier = _start(client, source, 2024)["id"]
    assert _facts(client, earlier, "src.s1.") == {}


def _business(client: TestClient) -> int:
    source = _case(client, ("b1", "p1", "business"))
    facts: dict[str, object] = {"src.b1.eur_assets": 3, "src.b1.eur_cars": 2}
    for n, (kind, price) in enumerate((("vehicle", "30000"), ("movable", "2000"), ("vehicle", "50000")), 1):
        facts |= {
            f"src.b1.eur_asset_{n}_kind": kind,
            f"src.b1.eur_asset_{n}_net_price": price,
            f"src.b1.eur_asset_{n}_year": 2024,
        }
    facts |= {"src.b1.eur_car_1_asset": 1, "src.b1.eur_car_1_list_price": "38000"}
    facts |= {"src.b1.eur_car_2_asset": 3, "src.b1.eur_car_2_list_price": "61000"}
    put_all(client, source, facts)
    return source


SECOND_AND_THIRD = {
    "eur_assets": "2",
    "eur_asset_1_kind": "movable",
    "eur_asset_1_net_price": "2000.00",
    "eur_asset_1_year": "2024",
    "eur_asset_2_kind": "vehicle",
    "eur_asset_2_net_price": "50000.00",
    "eur_asset_2_year": "2024",
    "eur_cars": "1",
    "eur_car_1_asset": "2",
    "eur_car_1_list_price": "61000.00",
}


def test_what_was_sold_leaves_the_list_and_its_car_with_it(client: TestClient) -> None:
    source = _business(client)
    put_all(
        client,
        source,
        {
            "src.b1.eur_asset_1_disposal_month": 7,
            # A collective item goes on after the sale (§ 6 Abs. 2a EStG).
            "src.b1.eur_asset_2_disposal_month": 7,
            "src.b1.eur_asset_2_method": "pool",
            "src.b1.eur_car_2_running_costs": "4200",
        },
    )
    case = _start(client, source)
    assert _facts(client, case["id"], "src.b1.") == {**SECOND_AND_THIRD, "eur_asset_1_method": "pool"}
    assert case["previous"]["values"] == {"src.b1.eur_car_1_running_costs": "4200.00"}


def test_an_entry_of_a_list_is_removed_whatever_its_place(client: TestClient) -> None:
    case = _business(client)
    url = f"/assessments/{case}/changes"
    response = client.post(url, json={"remove_items": [{"key": "src.b1.eur_assets", "n": 1}]})
    assert response.status_code == 200, response.text
    assert _facts(client, case, "src.b1.") == SECOND_AND_THIRD
    for key, n, status in (("src.b1.eur_assets", 3, 404), ("src.b1.gross_wage", 1, 422)):
        assert client.post(url, json={"remove_items": [{"key": key, "n": n}]}).status_code == status


def test_balances_are_offered_from_what_makes_them_up(client: TestClient) -> None:
    source = _business(client)
    put_all(
        client,
        source,
        {
            "src.b1.eur_asset_1_special": "1000.50",
            "src.b1.eur_asset_1_special_prior": "2000.25",
            "src.b1.eur_asset_1_book_value": "9000",
            "src.b1.eur_withdrawals": "100",
            "src.b1.eur_withdrawals_prior": "300",
        },
    )
    values = _start(client, source)["previous"]["values"]
    assert values == {
        "src.b1.eur_asset_1_special_prior": "3000.75",
        "src.b1.eur_withdrawals": "100.00",
        "src.b1.eur_withdrawals_prior": "400.00",
    }
    # Only the year that follows starts with them.
    earlier = _start(client, source, 2024)["previous"]["values"]
    assert earlier == {"src.b1.eur_withdrawals": "100.00"}


def test_a_loss_of_the_year_is_offered_as_carry_forward(client: TestClient) -> None:
    source = _case(client, ("b1", "p1", "business"))
    put_all(
        client,
        source,
        {
            "tp.p1.church_member": False,
            "tp.p1.state": "NW",
            "tp.p1.loss_carried_back": "0",
            "src.b1.cash_accounting": False,
            "src.b1.profit": "-20000",
            "src.b1.disposal": False,
        },
    )
    case = _start(client, source)
    assert case["previous"]["carryforwards"] == [
        {"taxpayer_id": "p1", "pot": "loss_10d", "amount": "20000.00"}
    ]
    assert case["previous"]["complete"] is True
    # Offered, but not in effect before somebody confirms it.
    assert client.get(f"/assessments/{case['id']}/export").json()["assessment"]["carryforwards"] == []


def test_an_unfinished_business_leaves_no_silent_gap(client: TestClient) -> None:
    unfinished = _start(client, _case(client, ("b1", "p1", "business")))["previous"]
    assert (unfinished["carryforwards"], unfinished["complete"]) == ([], False)
    # With wages alone there is nothing that could be left over.
    assert _start(client, _case(client, ("s1", "p1", "employment")))["previous"]["complete"] is True


def test_one_of_a_couple_files_alone(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"), ("s2", "p2", "employment"), filing="joint")
    put_all(client, source, {"hh.donations": "250", "src.s2.gross_wage": "40000"})
    url = f"/assessments/{source}/years"
    assert client.post(url, json={"year": 2026, "filing": "single"}).status_code == 422
    assert client.post(url, json={"year": 2026, "person": "p1"}).status_code == 422
    assert client.post(url, json={"year": 2026, "filing": "single", "person": "p9"}).status_code == 422
    case = _start(client, source, filing="separate", person="p2", label="Tom")
    assert (case["filing"], case["label"]) == ("separate", "Tom")
    assert [e["id"] for e in case["entities"]] == ["p2", "k1", "s2"]
    assert case["child_links"] == [{"child_id": "k1", "taxpayer_id": "p2", "relation": "own"}]
    # What both shared is not divided by itself.
    assert case["previous"]["values"] == {"src.s2.gross_wage": "40000.00"}
    # An own entry now, which the next year of the couple's file finds again.
    couple = client.get(f"/assessments/{source}").json()["household_id"]
    assert case["household_id"] != couple
    earlier = _start(client, source, 2024, filing="single", person="p2", label="Tom")
    assert earlier["household_id"] == case["household_id"]
    refused = client.post(url, json={"year": 2026, "filing": "single", "person": "p2", "label": "Tom"})
    assert refused.status_code == 409


def test_somebody_joins_after_a_wedding(client: TestClient) -> None:
    source = _case(client, ("s1", "p1", "employment"))
    child = {"kind": "child", "id": "k1", "links": [{"taxpayer_id": "p1"}]}
    client.post(f"/assessments/{source}/changes", json={"add": [child]})
    url = f"/assessments/{source}/years"
    assert client.post(url, json={"year": 2026, "filing": "joint"}).status_code == 422
    case = _start(client, source, filing="joint", partner="Tom", label="Jana und Tom")
    assert [(e["id"], e["label"]) for e in case["entities"][:2]] == [("p1", "Jana"), ("p2", "Tom")]
    assert {link["taxpayer_id"] for link in case["child_links"]} == {"p1", "p2"}
    assert _facts(client, case["id"])["tp.p1.birth_date"] == "1987-06-02"


def test_names_change_in_every_year(client: TestClient) -> None:
    first = _case(client)
    second = _start(client, first)
    body = {"label": "Johanna", "people": {"p1": "Johanna"}}
    assert client.patch(f"/assessments/{second['id']}/people", json=body).status_code == 200
    renamed = client.get(f"/assessments/{first}").json()
    assert (renamed["label"], renamed["entities"][0]["label"]) == ("Johanna", "Johanna")
    assert client.get("/households").json()[0]["name"] == "Johanna"


def test_people_are_deleted_with_all_years(client: TestClient) -> None:
    first = _case(client)
    second = _start(client, first)["id"]
    other = _case(client)
    # One year alone leaves the other one.
    third = _start(client, first, 2024)["id"]
    assert client.delete(f"/assessments/{third}").status_code == 204
    assert client.get(f"/assessments/{first}").status_code == 200
    assert client.delete(f"/assessments/{second}/people").status_code == 204
    assert client.get(f"/assessments/{first}").status_code == 404
    assert client.get(f"/assessments/{other}").status_code == 200
    assert len(client.get("/households").json()) == 1


def test_a_loaded_file_joins_the_years_of_the_same_people(client: TestClient) -> None:
    first = _case(client)
    second = _start(client, first)
    file = client.get(f"/assessments/{second['id']}/export").json()
    client.delete(f"/assessments/{second['id']}")
    loaded = client.post("/import", json=file).json()
    assert loaded["household_id"] == second["household_id"]
    assert loaded["previous"] == second["previous"]
    assert len(client.get("/households").json()) == 1
    # Somebody else with the same name stays apart.
    for fact in file["assessment"]["facts"]:
        fact["value"] = "1990-01-01"
    assert client.post("/import", json=file).json()["household_id"] != second["household_id"]


def test_what_a_file_remembers_is_checked(client: TestClient) -> None:
    file = client.get(f"/assessments/{_case(client)}/export").json()
    assert "previous" not in file["labels"]
    for wrong in (
        {"year": 2024, "values": {"hh.unknown": "1"}},
        {"year": 2024, "values": {"hh.donations": "many"}},
        {"values": {}},
        "text",
    ):
        file["labels"]["previous"] = wrong
        assert client.post("/import", json=file).status_code == 422
    assert len(client.get("/households").json()) == 1


def test_the_last_days_to_file_a_year() -> None:
    # 31 August 2024 is a Saturday, so Monday (§ 108 Abs. 3 AO).
    assert filing_state(2023, date(2026, 12, 22)) == {
        "mandatory": "2024-09-02",
        "mandatory_over": True,
        "adviser": "2025-06-02",
        "voluntary": "2027-12-31",
        "voluntary_over": False,
        "running": False,
    }
    # 31 July 2027 is a Saturday, too.
    running = filing_state(2026, date(2026, 12, 22))
    assert running is not None
    assert (running["mandatory"], running["mandatory_over"], running["running"]) == (
        "2027-08-02",
        False,
        True,
    )
    # The last day itself is in time.
    last = filing_state(2023, date(2027, 12, 31))
    after = filing_state(2023, date(2028, 1, 1))
    assert last is not None and after is not None
    assert (last["voluntary_over"], after["voluntary_over"]) == (False, True)


def test_the_catalogue_names_the_last_days(client: TestClient) -> None:
    body = client.get("/catalogue").json()
    assert set(body["deadlines"]) == {str(year) for year in body["years"]}


def test_a_database_without_the_remembered_year_keeps_working(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with TestClient(create_app(url)) as client:
        case = _case(client)
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE assessment DROP COLUMN previous"))
    engine.dispose()
    for _ in range(2):
        database.make_session_factory(url)
    with TestClient(create_app(url)) as client:
        assert client.get(f"/assessments/{case}").json()["previous"] is None
        assert _start(client, case)["previous"]["year"] == 2025
