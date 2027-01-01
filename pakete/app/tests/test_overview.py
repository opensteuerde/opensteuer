"""The dashboard read model: the chain adds up to the engine values, and the landing example is current."""

from __future__ import annotations

import itertools
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from conftest import new_assessment, put_all
from fastapi.testclient import TestClient
from steuerkern.parameters import load_parameters

EXAMPLE = Path(__file__).parents[3] / "web" / "src" / "landing" / "example.json"

# Synthetic employee shown on the landing page.
FACTS: dict[str, object] = {
    "tp.a.birth_date": "1990-04-12",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    "src.s1.gross_wage": "51266",
    "src.s1.wage_tax": "8400",
    "src.s1.tax_class": "1",
    "src.s1.pension_employee": "4767.74",
    "src.s1.pension_employer": "4767.74",
    "src.s1.health_employee": "4485.78",
    "src.s1.care_employee": "922.79",
    "src.s1.unemployment_employee": "666.46",
    "src.s1.health_sick_pay": True,
    "src.s1.commuting_km": "24",
    "src.s1.commuting_days": "190",
    "src.s1.commuting_own_car": True,
    "src.s1.home_office_days": "30",
    "hh.donations": "250",
    "hh.craftsmen_labour": "1180",
}


def _case(client: TestClient, facts: dict[str, object]) -> int:
    assessment = new_assessment(client)
    for body in (
        {"kind": "taxpayer", "id": "a", "label": "Anna"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
    ):
        response = client.post(f"/assessments/{assessment}/entities", json=body)
        assert response.status_code == 201, response.text
    put_all(client, assessment, facts)
    return assessment


def _walk(steps: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Adds up every block line by line; each `equals` line has to match the running total."""
    totals: dict[str, Decimal] = {}
    running: dict[str, Decimal] = {}
    for step in steps:
        block, amount = step["block"], Decimal(step["amount"])
        current = running.get(block, Decimal("0"))
        if step["op"] == "equals":
            assert current == amount, (block, step["label"])
            totals[step["node"] or step["label"]] = amount
        else:
            running[block] = current + (amount if step["op"] == "add" else -amount)
    return totals


def test_chain_with_a_farm_a_monument_and_inheritance_tax(client: TestClient) -> None:
    assessment = new_assessment(client)
    for body in (
        {"kind": "taxpayer", "id": "a", "label": "Anna"},
        {"kind": "source", "id": "f1", "taxpayer_id": "a", "source_kind": "agriculture"},
    ):
        response = client.post(f"/assessments/{assessment}/entities", json=body)
        assert response.status_code == 201, response.text
    facts: dict[str, object] = {
        "tp.a.birth_date": "1990-04-12",
        "tp.a.church_member": False,
        "tp.a.health_cost_support": False,
        "src.f1.farm_average_rate": False,
        "src.f1.farm_financial_year": "july",
        "src.f1.farm_years": "2",
        "src.f1.farm_year_1_profit": "30000",
        "src.f1.farm_year_2_profit": "30000",
        "hh.monuments": "1",
        "hh.monument_1_kind": "home_building",
        "hh.monument_1_cost": "10000",
        "hh.monument_1_completion_year": "2025",
        "hh.monument_1_income_use": False,
        "hh.monument_1_obstacles": "none",
        "hh.inheritance_relief": True,
        "hh.inheritance_death_date": "2025-03-01",
        "hh.inheritance_prior_gifts": False,
        "hh.inheritance_tax": "11000",
        "hh.inheritance_taxable": "100000",
        "hh.inheritance_allowances": "100000",
        "hh.inheritance_income": "15000",
    }
    put_all(client, assessment, facts)
    result = client.get(f"/assessments/{assessment}/result").json()
    steps = client.get(f"/assessments/{assessment}/overview").json()["steps"]
    totals = _walk(steps)
    for node in ("sum_of_income", "total_income", "taxable_income", "assessed_income_tax"):
        assert totals[node] == Decimal(result["values"][node])
    shown = {step["node"] for step in steps}
    assert {"agriculture_income", "farm_allowance", "monument_deduction", "inheritance_tax_relief"} <= shown


def test_chain_adds_up_to_the_engine_values(client: TestClient) -> None:
    assessment = _case(client, FACTS)
    result = client.get(f"/assessments/{assessment}/result").json()
    overview = client.get(f"/assessments/{assessment}/overview").json()
    totals = _walk(overview["steps"])
    for node in ("sum_of_income", "taxable_income", "assessed_income_tax"):
        assert totals[node] == Decimal(result["values"][node])
    assert totals["balance"] == Decimal(result["balance"]["total"])
    assert overview["settlement"] == {"tax": "6691.00", "paid": "8400.00", "balance": "-1709.00"}
    # The only line without a node is the rounding to full euros, below one euro.
    assert all(Decimal(s["amount"]) < 1 for s in overview["steps"] if not s["node"] and s["op"] != "equals")
    amounts = [Decimal(item["amount"]) for item in overview["deductions"]]
    assert amounts == sorted(amounts, reverse=True) and amounts
    assert overview["sections"]["work"][0]["amount"] == "51266.00"


def test_every_amount_leads_to_an_answer(client: TestClient) -> None:
    overview = client.get(f"/assessments/{_case(client, FACTS)}/overview").json()
    origins = overview["origins"]
    for step in overview["steps"]:
        assert step["origin"] in origins or step["node"] is None
    for origin in origins.values():
        assert origin["parts"], origin["label"]
        signs = [part["op"] for part in origin["parts"] if part["kind"] == "money"]
        if any(signs):  # signs are only given where the parts add up exactly
            total = sum(
                (Decimal(p["value"]) if p["op"] == "add" else -Decimal(p["value"]))
                for p in origin["parts"]
                if p["op"]
            )
            assert total == Decimal(origin["value"]), origin["label"]

    def answers(name: str) -> set[str]:
        parts = origins[name]["parts"]
        return {p["key"] for p in parts if "key" in p}.union(
            *(answers(p["ref"]) for p in parts if p.get("ref"))
        )

    reached = answers("balance")
    assert {"hh.craftsmen_labour", "hh.donations", "src.s1.gross_wage", "src.s1.wage_tax"} <= reached


def test_origin_names_the_legal_values_and_the_receipt(client: TestClient) -> None:
    origins = client.get(f"/assessments/{_case(client, FACTS)}/overview").json()["origins"]
    reduction = origins["household_reduction"]
    assert [(r["value"], r["unit"]) for r in reduction["rules"]] == [("20", "percent"), ("1200", "EUR")]
    assert all(
        r["citation"].startswith("§") and r["source"].startswith("https://") for r in reduction["rules"]
    )
    assert reduction["parts"][0]["where"] == "Rechnung und Kontoauszug"
    # 20 percent of the labour costs is not a sum, so the part has no sign.
    assert reduction["parts"][0]["op"] is None


def test_chain_shows_a_cut_at_zero_as_its_own_line(client: TestClient) -> None:
    facts = {**FACTS, "src.s1.gross_wage": "2000", "src.s1.wage_tax": "100"}
    overview = client.get(f"/assessments/{_case(client, facts)}/overview").json()
    totals = _walk(overview["steps"])
    assert totals["taxable_income"] == Decimal("0")
    assert any(step["node"] is None and step["op"] != "equals" for step in overview["steps"])


def test_chain_names_the_foreign_tax_credit(client: TestClient) -> None:
    abroad = {
        "tp.a.abroad_items": "1",
        "tp.a.abroad_1_state": "polen",
        "tp.a.abroad_rare_cases": "none",
        "tp.a.abroad_1_type": "wages",
        "tp.a.abroad_1_method": "credit",
        "tp.a.abroad_1_income": "5000",
        "tp.a.abroad_1_tax_paid": "300",
        "tp.a.abroad_1_wage_tax_withheld": True,
    }
    overview = client.get(f"/assessments/{_case(client, {**FACTS, **abroad})}/overview").json()
    _walk(overview["steps"])
    lines = {step["node"]: step for step in overview["steps"]}
    # 300 EUR is far below the German tax on 5,000 EUR of wages, so all of it is credited.
    credit = lines["income_tax_foreign_credit"]
    assert (credit["op"], Decimal(credit["amount"])) == ("subtract", Decimal(300))
    assert "Weitere Posten" not in {step["label"] for step in overview["steps"]}


def test_incomplete_case_has_no_chain_but_known_amounts(client: TestClient) -> None:
    facts = {k: v for k, v in FACTS.items() if k != "src.s1.wage_tax"}
    overview = client.get(f"/assessments/{_case(client, facts)}/overview").json()
    assert overview["steps"] == []
    assert overview["sections"]["work"]


def test_empty_case(client: TestClient) -> None:
    overview = client.get(f"/assessments/{new_assessment(client)}/overview").json()
    assert overview["steps"] == []
    assert overview["deductions"] == []


def test_deadline_comes_from_the_rule_file(client: TestClient) -> None:
    deadline = client.get(f"/assessments/{new_assessment(client)}/overview").json()["deadline"]
    # 31 July 2027 is a Saturday (§ 108 Abs. 3 AO).
    assert deadline["mandatory"] == "2027-08-02"
    assert deadline["voluntary"] == "2030-12-31"
    assert "§ 149" in deadline["mandatory_citation"]


def test_landing_example_is_what_the_engine_computes(client: TestClient) -> None:
    overview = client.get(f"/assessments/{_case(client, FACTS)}/overview").json()
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")) == overview


DEMO = EXAMPLE.with_name("demo.json")
DEMO_YEAR = 2026
DEMO_WAGE_TAX = "7210"
# What a visitor can tick on the landing page, with the answers behind each tile.
DEMO_TOPICS: dict[str, dict[str, object]] = {
    "commute": {
        "src.s1.commuting_km": "28",
        "src.s1.commuting_days": "200",
        "src.s1.commuting_own_car": True,
    },
    "training": {"src.s1.training_costs": "1400"},
    "craftsmen": {"hh.craftsmen_labour": "1180"},
    "donations": {"hh.donations": "250"},
}
DEMO_FIGURES = {
    "gross": "src.s1.gross_wage",
    "wage_tax": "src.s1.wage_tax",
    "pension": "src.s1.pension_employee",
    "health": "src.s1.health_employee",
    "km": "src.s1.commuting_km",
    "training": "src.s1.training_costs",
    "craftsmen": "hh.craftsmen_labour",
    "donations": "hh.donations",
}


def test_landing_demo_is_what_the_engine_computes(client: TestClient) -> None:
    """All 16 combinations; the key lists the ticked tiles as a string of 0 and 1."""
    extras = {key for topic in DEMO_TOPICS.values() for key in topic}
    base = {key: value for key, value in FACTS.items() if key not in extras}
    # The wage tax fits the wages exactly, so without any tile nothing comes back.
    base |= {
        "src.s1.wage_tax": DEMO_WAGE_TAX,
        "src.s1.solidarity_withheld": "0",
        "src.s1.employer_subsidy": False,
    }
    assessment = new_assessment(client, year=DEMO_YEAR)
    for body in (
        {"kind": "taxpayer", "id": "a", "label": "Anna"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
    ):
        assert client.post(f"/assessments/{assessment}/entities", json=body).status_code == 201
    put_all(client, assessment, base)
    balances: dict[str, str] = {}
    for ticks in itertools.product("01", repeat=len(DEMO_TOPICS)):
        chosen = [facts for tick, facts in zip(ticks, DEMO_TOPICS.values(), strict=True) if tick == "1"]
        wanted: dict[str, object] = {}
        for facts in chosen:
            wanted |= facts
        for key in extras:
            if key in wanted:
                put_all(client, assessment, {key: wanted[key]})
            else:
                client.delete(f"/assessments/{assessment}/facts/{key}")
        result = client.get(f"/assessments/{assessment}/result").json()
        assert result["status"] == "complete", result
        balances["".join(ticks)] = result["balance"]["total"]
    assert balances["0000"] == "0.00"
    # 20 percent of 1,180 EUR of labour are a reduction of the tax itself (§ 35a para. 3 EStG).
    assert balances["0010"] == "-236.00"
    rate = load_parameters(DEMO_YEAR).get("reductions.household_reduction_rate").value
    answers = base | {key: value for topic in DEMO_TOPICS.values() for key, value in topic.items()}
    assert json.loads(DEMO.read_text(encoding="utf-8")) == {
        "year": DEMO_YEAR,
        # The texts of the page take every amount from here (web/src/landing/texts.ts).
        "figures": {name: str(answers[key]) for name, key in DEMO_FIGURES.items()} | {"rate": str(rate)},
        "topics": list(DEMO_TOPICS),
        "balances": balances,
    }


def test_prepayments_count_as_paid(client: TestClient) -> None:
    prepaid = {"hh.prepaid_income_tax": "300", "hh.prepaid_church_tax": "24"}
    overview = client.get(f"/assessments/{_case(client, FACTS | prepaid)}/overview").json()
    assert overview["settlement"] == {"tax": "6691.00", "paid": "8724.00", "balance": "-2033.00"}
    assert {"prepaid_income_tax", "prepaid_church_tax"} <= {step["node"] for step in overview["steps"]}
    assert _walk(overview["steps"])["balance"] == Decimal("-2033.00")


FORGOTTEN = EXAMPLE.with_name("forgotten.json")
# What many people leave out, in the order of the landing page, with an ordinary amount each.
FORGOTTEN_TOPICS: dict[str, dict[str, object]] = {
    "washing": {"src.s1.other_work_expenses": "110"},
    "home_office": {"src.s1.home_office_days": "60"},
    "service_charges": {"hh.household_services": "240"},
    "union": {"src.s1.union_fees": "290"},
    "account": {"src.s1.account_fee_flat": True},
    "chimney": {"hh.craftsmen_labour": "95"},
    "phone": {"src.s1.work_phone_monthly_costs": "45", "src.s1.work_phone_months": "12"},
    "training": {"src.s1.training_costs": "400"},
}


def test_landing_forgotten_items_are_what_the_engine_computes(client: TestClient) -> None:
    """What each further answer brings the example employee, one after the other."""
    facts = {key: value for key, value in FACTS.items() if key not in {"hh.donations", "hh.craftsmen_labour"}}
    facts |= {
        "src.s1.wage_tax": DEMO_WAGE_TAX,
        "src.s1.solidarity_withheld": "0",
        "src.s1.employer_subsidy": False,
    }
    facts |= DEMO_TOPICS["commute"] | {"src.s1.commuting_days": "160", "src.s1.home_office_days": "0"}
    assessment = new_assessment(client, year=DEMO_YEAR)
    for body in (
        {"kind": "taxpayer", "id": "a", "label": "Anna"},
        {"kind": "source", "id": "s1", "taxpayer_id": "a", "source_kind": "employment"},
    ):
        assert client.post(f"/assessments/{assessment}/entities", json=body).status_code == 201

    def refund(more: dict[str, object]) -> Decimal:
        put_all(client, assessment, more)
        result = client.get(f"/assessments/{assessment}/result").json()
        assert result["status"] == "complete", result
        return -Decimal(result["balance"]["total"])

    before = refund(facts)
    gains: dict[str, str] = {}
    for topic, answers in FORGOTTEN_TOPICS.items():
        after = refund(answers)
        gains[topic] = str(after - before)
        before = after
    # 20 percent of the labour are a reduction of the tax itself (§ 35a paras. 2 and 3 EStG).
    assert (gains["service_charges"], gains["chimney"]) == ("48.00", "19.00")
    assert json.loads(FORGOTTEN.read_text(encoding="utf-8")) == gains
