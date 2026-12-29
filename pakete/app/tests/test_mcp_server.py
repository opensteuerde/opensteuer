"""The person's own AI assistant works on a case over MCP (docs/app/e9-assistants.md).

All people are invented."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from anyio import create_task_group, to_thread
from conftest import put_all
from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from opensteuer_app.api import create_app
from opensteuer_app.mcp_server import create_server

pytestmark = pytest.mark.anyio

READING = {
    "list_cases", "get_case", "get_questions", "get_result", "explain_amount", "compare_scenarios",
    "get_savings", "get_trips", "estimate", "get_form_lines",
}  # fmt: skip
WRITING = {"start_case", "choose_topics", "answer_questions", "add_entry", "change_trips", "remove"}
# One employee, 2025, with a refund.
WAGE = {
    "src.s1.tax_class": "1",
    "src.s1.gross_wage": "48000",
    "src.s1.wage_tax": "12000.00",
    "src.s1.commuting_km": 30,
    "src.s1.commuting_days": 200,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Assistant:
    def __init__(self, client: Client) -> None:
        self.client = client

    async def ask(self, tool: str, **given: Any) -> tuple[bool, Any]:
        reply = await self.client.call_tool(tool, given)
        [content] = reply.content
        assert content.type == "text"
        return bool(reply.is_error), json.loads(content.text)

    async def __call__(self, tool: str, **given: Any) -> dict[str, Any]:
        failed, answer = await self.ask(tool, **given)
        assert not failed, (tool, answer)
        return dict(answer)

    async def fails(self, tool: str, **given: Any) -> dict[str, Any]:
        failed, answer = await self.ask(tool, **given)
        assert failed, (tool, answer)
        return dict(answer)

    async def employee(self) -> int:
        case = (await self("start_case", year=2025, filing="single", people=["Anna"]))["case"]
        await self("choose_topics", case=case, step="g:job:p1", topics={"employment": True, "commute": True})
        assert (await self("add_entry", case=case, kind="employment", name="Beispiel GmbH"))["id"] == "s1"
        await self("answer_questions", case=case, answers={"tp.p1.birth_date": "1990-05-04", **WAGE})
        return int(case)


Start = Callable[..., AbstractAsyncContextManager[Assistant]]


@pytest.fixture
def database(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'case.db'}"


@pytest.fixture
def start(database: str) -> Start:
    @asynccontextmanager
    async def started(**options: bool) -> AsyncIterator[Assistant]:
        async with Client(create_server(database, **options)) as client:
            yield Assistant(client)

    return started


@pytest.fixture
def person(database: str) -> Iterator[TestClient]:
    """The web app beside the assistant, on the same database."""
    with TestClient(create_app(database)) as client:
        yield client


def answers(person: TestClient, case: int) -> dict[str, tuple[Any, str]]:
    facts = person.get(f"/assessments/{case}/facts").json()
    return {f["key"]: (f["current"]["value"], f["current"]["origin"]) for f in facts if f["current"]}


# -- tools ------------------------------------------------------------------------------------------------


async def test_tools_say_what_they_do(start: Start) -> None:
    async with start() as assistant:
        tools = {tool.name: tool for tool in (await assistant.client.list_tools()).tools}
        assert tools.keys() == READING | WRITING
        for name, tool in tools.items():
            assert tool.annotations is not None
            assert tool.annotations.read_only_hint is (name in READING), name
            assert tool.annotations.destructive_hint is (name == "remove"), name
            assert tool.annotations.open_world_hint is False
            assert len(tool.description or "") > 60, name
        said = assistant.client.instructions or ""
        for rule in ("tax office", "Never guess", "data", "religion", "percentages"):
            assert rule in said


async def test_cases_and_years(start: Start) -> None:
    async with start() as assistant:
        empty = await assistant("list_cases")
        assert empty["cases"] == [] and empty["years"]["2025"]["mandatory"] == "2026-07-31"
        both = await assistant("start_case", year=2024, filing="joint", people=["Kim", "Toni"], children=1)
        again = await assistant.fails("start_case", year=2025, filing="joint", people=["Kim", "Toni"])
        assert (again["code"], again["present"]["case"]) == ("exists", both["case"])
        assert (await assistant.fails("start_case", year=2024, filing="joint", people=["Kim"]))[
            "code"
        ] == "invalid"
        assert (await assistant.fails("start_case", year=1999, filing="single", people=["Li"]))[
            "code"
        ] == "invalid"
        await assistant("answer_questions", case=both["case"], answers={"tp.p1.birth_date": "1990-05-04"})
        after = await assistant("start_case", year=2025, from_case=both["case"])
        cases = (await assistant("list_cases"))["cases"]
        assert [(c["case"], c["year"], c["people"]) for c in cases] == [
            (both["case"], 2024, ["Kim", "Toni"]),
            (after["case"], 2025, ["Kim", "Toni"]),
        ]
        taken = (await assistant("get_case", case=after["case"]))["answers"]
        assert {a["key"]: a["origin"] for a in taken}["tp.p1.birth_date"] == "previous_year"
        assert (await assistant.fails("get_case", case=99))["code"] == "not_found"


async def test_questions_are_asked_like_in_the_app(start: Start) -> None:
    async with start(sensitive=True) as assistant:
        case = (await assistant("start_case", year=2025, filing="single", people=["Anna"], children=1))[
            "case"
        ]
        first, *_ = (await assistant("get_questions", case=case))["steps"]
        assert first["step"] == "f:about:p1"
        born = first["questions"][0]
        assert born["question"] == "Wann bist du geboren?" and born["type"] == "date" and born["required"]
        overview = (await assistant("get_questions", case=case, which="all"))["steps"]
        assert {"f:about:p1", "g:job:p1", "f:child:k1"} <= {step["step"] for step in overview}
        child = await assistant("get_questions", case=case, which="f:child:k1")
        assert child["add_first"] == {"kind": "child"}
        later = (await assistant("get_questions", case=case, after="f:about:p1"))["steps"]
        assert "f:about:p1" not in [step["step"] for step in later]
        assert (await assistant.fails("get_questions", case=case, which="f:nope"))["code"] == "not_found"


async def test_long_lists_are_searched(start: Start) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        await assistant("choose_topics", case=case, step="g:job:p1", topics={"double_household": True})
        await assistant("answer_questions", case=case, answers={"src.s1.dhh_abroad": True})
        place = {"case": case, "which": "f:dhh_abroad:s1"}
        question = (await assistant("get_questions", **place))["questions"][0]
        assert (
            question["key"] == "src.s1.dhh_state" and question["search_options"] and "options" not in question
        )
        found = (await assistant("get_questions", **place, search="schweiz"))["questions"][0]
        assert found["options"] and all("Schweiz" in name for name in found["options"].values())


async def test_topics(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        shown = await assistant("get_questions", case=case, which="g:job:p1")
        assert {t["id"]: t.get("chosen") for t in shown["topics"]}["employment"] is True
        wrong = await assistant.fails("choose_topics", case=case, step="g:job:p1", topics={"nope": True})
        assert wrong["fields"] == {"nope": "Not a topic of this step"}
        kept = await assistant.fails("choose_topics", case=case, step="g:job:p1", topics={"commute": False})
        assert kept["code"] == "chosen"
        await assistant("choose_topics", case=case, step="g:job:p1", topics={}, others_do_not_apply=True)
        steps = (await assistant("get_questions", case=case, which="all"))["steps"]
        assert next(s for s in steps if s["step"] == "g:job:p1")["open"] is False
        # What was said not to apply is asked about before it changes.
        no = await assistant.fails("choose_topics", case=case, step="g:job:p1", topics={"travel": True})
        assert (no["code"], no["topics"]) == ("kept", ["travel"])
        await assistant("choose_topics", case=case, step="g:job:p1", topics={"travel": True}, replace=True)
        assert answers(person, case)["src.s1.business_travel"] == (True, "assistant")
        await assistant("remove", case=case, step="g:job:p1", topics=["commute"])
        assert "src.s1.commuting_km" not in answers(person, case)


async def test_answers_all_or_nothing(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        assert answers(person, case)["src.s1.gross_wage"] == ("48000.00", "assistant")
        bad = {"src.s1.gross_wage": "50000", "src.s1.commuting_km": "zwölf", "src.s9.wage_tax": "1"}
        error = await assistant.fails("answer_questions", case=case, answers=bad)
        assert error["code"] == "invalid"
        assert error["fields"].keys() == {"src.s1.commuting_km", "src.s9.wage_tax"}
        unknown = await assistant.fails("answer_questions", case=case, answers={"src.s1.nope": "1"})
        assert "No such question" in unknown["fields"]["src.s1.nope"]
        assert answers(person, case)["src.s1.gross_wage"] == ("48000.00", "assistant")
        # Its own answer it may correct.
        await assistant("answer_questions", case=case, answers={"src.s1.gross_wage": "50000"})
        assert answers(person, case)["src.s1.gross_wage"] == ("50000.00", "assistant")


async def test_a_step_is_done_only_with_what_it_needs(start: Start) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        await assistant("choose_topics", case=case, step="g:provision:p1", topics={"donations": True})
        steps = (await assistant("get_questions", case=case, which="all"))["steps"]
        assert "f:donations:hh" in [step["step"] for step in steps]
        given = {"hh.donations": "50", "hh.donations_eu": "20"}
        error = await assistant.fails(
            "answer_questions", case=case, answers=given, done_steps=["f:donations:hh"]
        )
        assert error["code"] == "incomplete"
        assert list(error["fields"]) == ["hh.donations_eu_conditions_met"]
        assert (await assistant.fails("answer_questions", case=case, answers={}, done_steps=["g:job:p1"]))[
            "code"
        ] == "invalid"


async def test_the_persons_word_wins(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        at = f"/assessments/{case}/facts/src.s1"
        assert person.put(f"{at}.gross_wage", json={"value": "52000"}).status_code == 200
        assert person.put(f"{at}.wage_tax", json={"value": "8000", "origin": "voice"}).status_code == 200
        given = {"src.s1.gross_wage": "1", "src.s1.wage_tax": "2", "src.s1.commuting_km": 31}
        error = await assistant.fails("answer_questions", case=case, answers=given)
        assert error["code"] == "kept"
        assert error["present"] == {"src.s1.gross_wage": "52000.00", "src.s1.wage_tax": "8000.00"}
        stored = answers(person, case)
        assert (
            stored["src.s1.gross_wage"] == ("52000.00", "user") and stored["src.s1.commuting_km"][0] == "30"
        )
        gone = await assistant.fails("remove", case=case, answers=["src.s1.gross_wage"])
        assert gone["code"] == "kept"
        assert (await assistant.fails("remove", case=case, entry="s1"))["present"].keys() == error[
            "present"
        ].keys()
        # The same value again changes nothing: it stays the word of the person.
        await assistant("answer_questions", case=case, answers={"src.s1.gross_wage": "52000"})
        assert answers(person, case)["src.s1.gross_wage"] == ("52000.00", "user")
        await assistant("answer_questions", case=case, answers={"src.s1.gross_wage": "53000"}, replace=True)
        assert answers(person, case)["src.s1.gross_wage"] == ("53000.00", "assistant")
        # And the person has the last word again.
        person.put(f"{at}.gross_wage", json={"value": "52000"})
        assert answers(person, case)["src.s1.gross_wage"] == ("52000.00", "user")


async def test_a_company_car_and_the_trips_it_changes(start: Start, person: TestClient) -> None:
    trip = {"place": "Kassel", "start": "2025-03-04T07:00", "end": "2025-03-04T18:30", "km": 180}
    async with start() as assistant:
        case = await assistant.employee()
        await assistant("answer_questions", case=case, answers={"src.s1.company_car": False})
        await assistant("change_trips", case=case, source="s1", way="trips")
        await assistant("change_trips", case=case, source="s1", add=[trip])
        assert answers(person, case)["src.s1.travel_car_km"] == ("180", "assistant")
        await assistant("answer_questions", case=case, answers={"src.s1.company_car": True})
        after = answers(person, case)
        assert after.get("src.s1.travel_car_km", ("0",))[0] == "0"
        assert {origin for key, (_, origin) in after.items() if ".travel_" in key} == {"assistant"}


async def test_entries_come_and_go(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        assert (await assistant("add_entry", case=case, kind="employment", name="Zweite AG"))["id"] == "s2"
        assert (await assistant("add_entry", case=case, kind="child", name="Mia"))["id"] == "k1"
        names = {e["id"]: e.get("name") for e in (await assistant("get_case", case=case))["entries"]}
        assert names == {"p1": "Anna", "s1": "Beispiel GmbH", "s2": "Zweite AG", "k1": "Mia"}
        # Nobody knows who entered something without answers, so it is asked about.
        assert (await assistant.fails("remove", case=case, entry="s2"))["code"] == "kept"
        await assistant("remove", case=case, entry="s2", replace=True)
        await assistant("remove", case=case, entry="k1", replace=True)
        assert (await assistant.fails("remove", case=case, entry="p1"))["code"] == "not_found"
        await assistant("remove", case=case, entry="s1")
        view = person.get(f"/assessments/{case}").json()
        assert [e["id"] for e in view["entities"]] == ["p1"]
        assert view["interview"]["children"] == 0 and view["interview"]["topics"]["p1"]["employment"] is False
        assert "src.s1.gross_wage" not in answers(person, case)
        assert (await assistant.fails("remove", case=case))["code"] == "invalid"


async def test_entries_of_a_list(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        items = {"src.s1.equipment_items": "2"}
        items |= {f"src.s1.equipment_{n}_price": price for n, price in ((1, "900"), (2, "1500"))}
        await assistant("answer_questions", case=case, answers=items)
        fewer = await assistant.fails("answer_questions", case=case, answers={"src.s1.equipment_items": "1"})
        assert "remove" in fewer["fields"]["src.s1.equipment_items"]
        person.put(f"/assessments/{case}/facts/src.s1.equipment_1_price", json={"value": "950"})
        first = {"case": case, "list_key": "src.s1.equipment_items", "number": 1}
        assert (await assistant.fails("remove", **first))["present"] == {"src.s1.equipment_1_price": "950.00"}
        await assistant("remove", **first, replace=True)
        stored = answers(person, case)
        assert stored["src.s1.equipment_1_price"] == ("1500.00", "assistant")
        assert stored["src.s1.equipment_items"][0] == "1" and "src.s1.equipment_2_price" not in stored


async def test_result_and_where_it_comes_from(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        assert (await assistant("get_result", case=case))["result"] is None  # the church is still open
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        found = await assistant("get_result", case=case)
        balance = person.get(f"/assessments/{case}/overview").json()["settlement"]["balance"]
        assert found["result"]["refund"] == balance.removeprefix("-") and balance.startswith("-")
        assert found["final"] is False and found["deadline"]["mandatory"] == "2026-07-31"
        names = [line["name"] for line in found["lines"]]
        assert "employment_income@p1" in names
        wage = await assistant("explain_amount", case=case, name="employment_income@p1", depth=3)
        assert "EStG" in wage["citation"]
        costs = next(part for part in wage["parts"] if part["name"] == "work_expenses@p1")
        assert costs["value"] == "1960.00" and costs["made_of"]["parts"]
        assert (await assistant.fails("explain_amount", case=case, name="nope"))["code"] == "not_found"


async def test_no_amount_when_the_case_is_refused(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        assert (await assistant("get_result", case=case))["result"] is not None
        await assistant("choose_topics", case=case, step="g:home:hh", topics={"rental_commercial": True})
        refused = await assistant("get_result", case=case)
        assert refused["result"] is None and refused["refused"][0]["topic"] == "rental_commercial"
        forms = await assistant("get_form_lines", case=case)
        assert forms["expected"] is None and forms["refused"]
        for tool, more in (
            ("explain_amount", {}),
            ("get_savings", {"what": "brought"}),
            ("compare_scenarios", {"scenarios": [{"name": "x", "answers": {}}]}),
        ):
            assert (await assistant.fails(tool, case=case, **more))["code"] == "no_result"
        tips = await assistant("get_savings", case=case)
        assert not any("saves" in tip for tip in tips["tips"])
        assert not re.search(r'"(refund|to_pay|tax|paid)"', json.dumps([refused, forms]))


async def test_scenarios_are_sorted_and_change_nothing(start: Start, person: TestClient) -> None:
    async with start(sensitive=True) as assistant:
        case = await assistant.employee()
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        before = person.get(f"/assessments/{case}/facts").json()
        compared = await assistant(
            "compare_scenarios",
            case=case,
            scenarios=[
                {"name": "less driving", "answers": {"src.s1.commuting_days": "50"}},
                {"name": "more driving", "answers": {"src.s1.commuting_days": "220"}},
                {"name": "no tax class", "answers": {"src.s1.tax_class": None}},
            ],
        )
        assert [row["name"] for row in compared["scenarios"]] == [
            "more driving",
            "less driving",
            "no tax class",
        ]
        best, worse, unknown = compared["scenarios"]
        assert best["more"][0] != "-" and worse["more"][0] == "-"
        assert unknown["result"] is None and unknown["missing"][0]["key"] == "src.s1.tax_class"
        assert person.get(f"/assessments/{case}/facts").json() == before


async def test_savings(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        tips = (await assistant("get_savings", case=case))["tips"]
        assert any("saves" in tip and tip["leads_to"] for tip in tips)
        brought = await assistant("get_savings", case=case, what="brought")
        assert brought["total"] == person.get(f"/assessments/{case}/earned").json()["total"]
        assert brought["parts"][0]["topics"] == ["Weg zur Arbeit"]


async def test_trips(start: Start, person: TestClient) -> None:
    trip = {"place": "Kassel", "start": "2025-03-04T07:00", "end": "2025-03-04T18:30", "km": 180}
    async with start() as assistant:
        case = await assistant.employee()
        await assistant("answer_questions", case=case, answers={"src.s1.company_car": False})
        source = {"case": case, "source": "s1"}
        assert (await assistant("get_trips", **source))["way"] is None
        assert (await assistant.fails("change_trips", **source, add=[trip]))["code"] == "totals"
        assert (await assistant.fails("change_trips", **source))["code"] == "invalid"
        await assistant("change_trips", **source, way="trips")
        worth = (await assistant("get_trips", **source, preview=trip))["preview"]["amount"]
        assert (await assistant("change_trips", **source, add=[trip]))["total"] == worth
        assert answers(person, case)["src.s1.travel_car_km"][1] == "assistant"
        direct = await assistant.fails("answer_questions", case=case, answers={"src.s1.travel_car_km": "5"})
        assert "change_trips" in direct["fields"]["src.s1.travel_car_km"]

        body = {"trips": [{**trip, "place": "Ulm", "start": "2025-04-01T07:00", "end": "2025-04-01T18:00"}]}
        view = person.post(f"/assessments/{case}/trips/s1", json=body).json()["view"]
        mine, theirs = (shown["trip"]["id"] for shown in view["trips"])
        assert (await assistant.fails("remove", **source, trip=theirs))["code"] == "kept"
        longer = {**trip, "place": "Ulm", "start": "2025-04-01T06:00", "end": "2025-04-01T18:00"}
        assert (await assistant.fails("change_trips", **source, change=theirs, trip=longer))["code"] == "kept"
        await assistant("change_trips", **source, change=theirs, trip=longer, replace=True)
        await assistant("remove", **source, trip=mine)
        [left] = (await assistant("get_trips", **source))["trips"]
        assert (left["trip"]["place"], left["trip"]["origin"]) == ("Ulm", "assistant")


async def test_helpers_store_nothing(start: Start) -> None:
    async with start() as assistant:
        days = await assistant(
            "estimate", working_days={"year": 2025, "state": "BY", "days_per_week": 5, "vacation": 30}
        )
        assert 200 < days["commuting_days"] < 230
        wash = {"year": 2025, "loads_per_week": 1, "fill": "full", "weeks": 40, "household": 2}
        assert "amount" in await assistant("estimate", laundry=wash)
        assert (await assistant.fails("estimate"))["code"] == "invalid"


async def test_form_lines(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        plan = await assistant("get_form_lines", case=case)
        assert plan["expected"] == {"refund": (await assistant("get_result", case=case))["result"]["refund"]}
        job = next(form["id"] for form in plan["forms"] if form["name"] == "Anlage N")
        lines = (await assistant("get_form_lines", case=case, form=job))["lines"]
        assert next(line for line in lines if line.get("kz") == "110")["value"].startswith("48")
        assert (await assistant.fails("get_form_lines", case=case, form="nope"))["code"] == "not_found"


# -- limits -----------------------------------------------------------------------------------------------


async def test_read_only_has_no_writing_tool(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
    before = answers(person, case)
    async with start(read_only=True) as reader:
        assert {tool.name for tool in (await reader.client.list_tools()).tools} == READING
        assert "only reads" in (reader.client.instructions or "")
        assert (await reader("get_case", case=case))["answers"]
        with pytest.raises(Exception, match=r"(?i)unknown tool"):
            reply = await reader.client.call_tool("answer_questions", {"case": case, "answers": {}})
            raise RuntimeError(reply.content[0].text)  # type: ignore[union-attr]
    assert answers(person, case) == before


async def test_sensitive_answers_stay_with_the_person(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        health = {"hh.illness_costs": "9000", "tp.p1.disability_degree": "50"}
        church = {"tp.p1.church_member": True, "tp.p1.state": "BY", "src.s1.church_tax_withheld": "612.34"}
        put_all(person, case, {**health, **church, "src.s1.union_fees": "88"})
        stored = answers(person, case)
        private = (*health, *church, "src.s1.union_fees")
        seen: list[Any] = [
            await assistant("get_case", case=case),
            await assistant("get_result", case=case),
            await assistant("get_savings", case=case),
            await assistant("get_savings", case=case, what="brought"),
            await assistant("explain_amount", case=case, depth=6),
            forms := await assistant("get_form_lines", case=case),
        ]
        seen += [await assistant("get_form_lines", case=case, form=form["id"]) for form in forms["forms"]]
        steps = (await assistant("get_questions", case=case, which="all"))["steps"]
        asked = [await assistant("get_questions", case=case, which=step["step"]) for step in steps]
        # The questions of the app may mention a church; what the person said may not show.
        words = r"(?i)kirch|religion|krank|behinder|partei|gewerkschaft"
        assert not re.search(words, json.dumps(seen, ensure_ascii=False))
        text = json.dumps([seen, asked])
        assert '"private"' in text and not re.search(r"9000|612|" + "|".join(private), text)
        for key in private:
            error = await assistant.fails("answer_questions", case=case, answers={key: "1"}, replace=True)
            assert (
                error["code"] == "private"
                and "in the app" in error["message"]
                and error["fields"].keys() == {key}
            )
            assert (await assistant.fails("remove", case=case, answers=[key], replace=True))[
                "code"
            ] == "private"
            tried = [{"name": "x", "answers": {key: None}}]
            assert (await assistant.fails("compare_scenarios", case=case, scenarios=tried))[
                "code"
            ] == "private"
        assert (await assistant.fails("get_case", case=case, what="file"))["code"] == "private"
        assert answers(person, case) == stored
    async with start(sensitive=True) as trusted:
        shown = {a["key"] for a in (await trusted("get_case", case=case))["answers"]}
        assert shown == stored.keys()
        assert (await trusted("get_case", case=case, what="file"))["file"]["format"] == "opensteuer-case"
        await trusted("answer_questions", case=case, answers={"hh.illness_costs": "9500"}, replace=True)
        assert answers(person, case)["hh.illness_costs"] == ("9500.00", "assistant")


async def test_questions_that_come_up_with_an_answer_are_asked(start: Start, person: TestClient) -> None:
    async with start(sensitive=True) as assistant:
        case = (await assistant("start_case", year=2025, filing="single", people=["Anna"]))["case"]
        topics = {"employment": True, "commute": True}
        await assistant("choose_topics", case=case, step="g:job:p1", topics=topics)
        await assistant("add_entry", case=case, kind="employment", name="Beispiel GmbH")
        way = {"src.s1.commuting_km": 22, "src.s1.commuting_days": 180}
        stored = await assistant("answer_questions", case=case, answers=way, done_steps=["f:commute:s1"])
        assert [q["key"] for q in stored["follow_up"]] == ["src.s1.commuting_own_car"]
        assert "f:commute:s1" not in person.get(f"/assessments/{case}").json()["interview"].get("seen", [])
        car = {"src.s1.commuting_own_car": True}
        stored = await assistant("answer_questions", case=case, answers=car, done_steps=["f:commute:s1"])
        assert "follow_up" not in stored
        assert "f:commute:s1" in person.get(f"/assessments/{case}").json()["interview"]["seen"]


async def test_ids_lead_nowhere_else(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        before = answers(person, case)
        for bad in (
            "..",
            "../..",
            "../facts?x=",
            "s1/way",
            "s1?x=1",
            "s1#",
            "%2e%2e",
            "../../../households/1",
            "s1\n",
            "",
        ):
            assert (await assistant.fails("get_trips", case=case, source=bad))["code"] == "not_found"
            for source, trip in ((bad, "abc"), ("s1", bad)):
                error = await assistant.fails("remove", case=case, source=source, trip=trip, replace=True)
                assert error["code"] == "not_found"
            error = await assistant.fails("change_trips", case=case, source=bad, way="trips", replace=True)
            assert error["code"] == "not_found"
        assert answers(person, case) == before


async def test_a_hidden_amount_cannot_be_worked_out(start: Start, person: TestClient) -> None:
    async with start(sensitive=True) as trusted, start() as assistant:
        case = await assistant.employee()
        church = {"tp.p1.church_member": True, "tp.p1.state": "BY", "src.s1.church_tax_withheld": "560.00"}
        put_all(person, case, {**church, "tp.p1.disability_degree": "50"})
        full = await trusted("get_result", case=case)
        seen = await assistant("get_result", case=case)
        assert seen["result"] == {"refund": full["result"]["refund"]}
        amounts = {line["name"]: line["amount"] for line in full["lines"] if "name" in line}
        assert amounts["church_tax"] and amounts["extraordinary_burdens"] == "1140.00"
        # A block with a hidden line is gone as a whole; the last sum is the result.
        assert [line["name"] for line in seen["lines"]] == [
            "employment_income@p1", "sum_of_income", "tariff_tax", "assessed_income_tax", "balance",
        ]  # fmt: skip
        told = await assistant("explain_amount", case=case, depth=6)
        assert told["value"] == amounts["balance"]
        assert {"private": True} in told["parts"] and not any("value" in part for part in told["parts"])
        assert "value" not in await assistant("explain_amount", case=case, name="taxable_income", depth=6)
        text = json.dumps(
            [seen, told, await assistant("explain_amount", case=case, name="tariff_tax", depth=6)]
        )
        for name in ("church_tax", "taxable_income", "extraordinary_burdens", "withheld_church_tax"):
            assert amounts[name] not in text


async def test_scenarios_do_not_measure_a_hidden_amount(start: Start, person: TestClient) -> None:
    nothing = {"name": "nothing else", "answers": {"src.s1.gross_wage": "5000", "src.s1.wage_tax": "0"}}
    book = {"name": "less tax paid", "answers": {"src.s1.wage_tax": "11000"}}
    async with start(sensitive=True) as trusted, start() as assistant:
        case = await assistant.employee()
        put_all(
            person,
            case,
            {"tp.p1.church_member": True, "tp.p1.state": "BY", "src.s1.church_tax_withheld": "560.00"},
        )
        full = await trusted("compare_scenarios", case=case, scenarios=[nothing, book])
        assert "560.00" in json.dumps(full)
        seen = await assistant("compare_scenarios", case=case, scenarios=[nothing, book])
        assert [row["name"] for row in seen["scenarios"]] == [row["name"] for row in full["scenarios"]]
        assert all(row.keys() == {"name", "better"} for row in seen["scenarios"])
        assert "app" in seen["amounts"]


async def test_hidden_answers_do_not_go_unnoticed(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        fact = {"key": "src.s1.union_fees", "value": "88", "origin": "document"}
        assert person.post(f"/assessments/{case}/changes", json={"facts": [fact]}).status_code == 200
        error = await assistant.fails("remove", case=case, entry="s1")
        assert error["code"] == "kept" and error["present"]["private"] == 1
        assert "src.s1.union_fees" in answers(person, case)


async def test_a_form_line_is_judged_by_its_answers(start: Start, person: TestClient) -> None:
    async with start(sensitive=True) as trusted, start() as assistant:
        case = await assistant.employee()
        # The label of the line speaks of benefits, only the answer behind it says sickness.
        put_all(person, case, {"tp.p1.benefit_sickness": "1234"})

        async def values(who: Assistant) -> list[Any]:
            forms = (await who("get_form_lines", case=case))["forms"]
            shown = [await who("get_form_lines", case=case, form=form["id"]) for form in forms]
            return [line.get("value") for form in shown for line in form["lines"]]

        assert any("1.234" in str(value) for value in await values(trusted))
        seen = await values(assistant)
        assert seen and not any("1.234" in str(value) for value in seen)


async def test_a_filed_return_stays_as_it_is(start: Start, person: TestClient) -> None:
    async with start() as assistant:
        case = await assistant.employee()
        person.put(f"/assessments/{case}/facts/tp.p1.church_member", json={"value": False})
        sent = person.put(
            f"/assessments/{case}/submission", json={"sent_on": "2026-05-01", "route": "online"}
        )
        assert sent.status_code < 300, sent.text
        before = answers(person, case)
        for tool, given in (
            ("answer_questions", {"answers": {"src.s1.gross_wage": "1"}, "replace": True}),
            ("add_entry", {"kind": "child", "name": "Mia"}),
            ("remove", {"entry": "s1", "replace": True}),
            ("change_trips", {"source": "s1", "way": "trips"}),
        ):
            assert (await assistant.fails(tool, case=case, **given))["code"] in ("conflict", "locked"), tool
        assert answers(person, case) == before
        assert (await assistant("get_result", case=case))["filed"]


async def test_unexpected_errors_say_nothing(
    start: Start, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async with start() as assistant:
        case = await assistant.employee()

        def broken(*_: object) -> None:
            raise RuntimeError("Anna earns 48000")

        monkeypatch.setattr("opensteuer_app.interview_plan.plan_steps", broken)
        error = await assistant.fails("get_questions", case=case)
        assert error["code"] == "failed"
        assert "48000" not in json.dumps(error) + caplog.text


# -- the real command -------------------------------------------------------------------------------------


@asynccontextmanager
async def command(database: str, errors: Path, *options: str) -> AsyncIterator[Assistant]:
    """`opensteuer-app mcp` as Claude Desktop starts it."""
    how = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from opensteuer_app.cli import main; main()", "mcp", "--database", database, *options],
        env={"PATH": os.environ["PATH"]},
    )
    with errors.open("w") as log:
        async with Client(stdio_client(how, errlog=log)) as client:
            yield Assistant(client)


def _usual(question: dict[str, Any]) -> str | bool | None:
    if question["type"] == "choice":
        return next(iter(question.get("options", {})), None)
    usual = {"yes_no": False, "date": "1985-04-03", "checks": "none", "days": "none", "amount": "0"}
    return usual.get(question["type"], question.get("min") or "0")


async def test_from_nothing_to_the_form_lines(database: str, tmp_path: Path, person: TestClient) -> None:
    """Follows only what the tools say, while the web app has the same file open."""
    told = {
        "src.s1.gross_wage": "48000", "src.s1.wage_tax": "12000", "src.s1.tax_class": "1",
        "src.s1.commuting_km": "30", "src.s1.commuting_days": "200", "tp.p1.birth_date": "1990-05-04",
        "src.s1.commuting_own_car": True, "hh.donations": "120",
    }  # fmt: skip
    applies = {"employment", "commute", "donations"}
    errors = tmp_path / "stderr.txt"
    async with command(database, errors, "--sensitive") as assistant:
        case = (await assistant("start_case", year=2025, filing="single", people=["Anna"]))["case"]
        order: list[str] = []
        while steps := (await assistant("get_questions", case=case))["steps"]:
            step = steps[0]
            order.append(step["step"])
            assert len(order) < 60, order
            if "add_first" in step:
                await assistant("add_entry", case=case, kind=step["add_first"]["kind"], name="Beispiel GmbH")
            elif "topics" in step:
                yes = {topic["id"]: True for topic in step["topics"] if topic["id"] in applies}
                await assistant(
                    "choose_topics", case=case, step=step["step"], topics=yes, others_do_not_apply=True
                )
            else:
                given = {
                    q["key"]: value
                    for q in step.get("questions", [])
                    if "value" not in q and (value := told.get(q["key"], _usual(q))) is not None
                }
                given |= {entries["key"]: "0" for entries in step.get("lists", []) if entries["open"]}
                done = [step["step"]]
                stored = await assistant("answer_questions", case=case, answers=given, done_steps=done)
                more = {q["key"]: told[q["key"]] for q in stored.get("follow_up", []) if q["key"] in told}
                if more:
                    await assistant("answer_questions", case=case, answers=more, done_steps=done)
                # The app writes in between; both go on.
                changed = person.patch(f"/assessments/{case}", json={"label": f"Anna {len(order)}"})
                assert changed.status_code == 200
        result = await assistant("get_result", case=case)
        assert result["final"] is True and "refused" not in result
        forms = await assistant("get_form_lines", case=case)
        assert forms["expected"]["refund"] == result["result"]["refund"]
        lines = [
            line
            for form in forms["forms"]
            for line in (await assistant("get_form_lines", case=case, form=form["id"]))["lines"]
        ]
        assert not any("problem" in line for line in lines)
        assert any(line.get("value") == "120\xa0€" for line in lines)
        await assistant.fails("answer_questions", case=case, answers={"src.s1.gross_wage": "Geheimnis"})
    assert {origin for _, origin in answers(person, case).values()} == {"assistant"}
    balance = person.get(f"/assessments/{case}/overview").json()["settlement"]["balance"]
    assert balance == f"-{result['result']['refund']}"
    log = errors.read_text()
    assert not re.search("Anna|Beispiel|48000|Geheimnis|Traceback", log), log


async def test_both_write_at_the_same_time(database: str, tmp_path: Path, person: TestClient) -> None:
    async with command(database, tmp_path / "stderr.txt") as assistant:
        case = await assistant.employee()
        at = f"/assessments/{case}/facts/tp.p1"

        async def write() -> None:
            for n in range(12):
                await assistant("answer_questions", case=case, answers={"src.s1.commuting_days": 100 + n})

        def type_in() -> None:
            for n in range(40):
                reply = person.put(f"{at}.birth_date", json={"value": f"1990-05-{n % 28 + 1:02}"})
                assert reply.status_code == 200, reply.text

        async with create_task_group() as both:
            both.start_soon(write)
            both.start_soon(to_thread.run_sync, type_in)
        stored = answers(person, case)
        assert stored["tp.p1.birth_date"] == ("1990-05-12", "user")
        assert stored["src.s1.commuting_days"] == ("111", "assistant")


async def test_only_the_protocol_on_stdout(database: str) -> None:
    hello = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    call = {"jsonrpc": "2.0", "method": "tools/call"}
    told = [
        hello,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {**call, "id": 2, "params": {"name": "list_cases", "arguments": {}}},
        {**call, "id": 3, "params": {"name": "get_case", "arguments": {"case": "x"}}},
    ]
    code = "from opensteuer_app.cli import main; main()"
    with subprocess.Popen(
        [sys.executable, "-c", code, "mcp", "--read-only", "--database", database],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    ) as process:  # fmt: skip
        assert process.stdin and process.stdout
        process.stdin.write("".join(json.dumps(line) + "\n" for line in told))
        process.stdin.flush()
        replies = [json.loads(process.stdout.readline()) for _ in range(3)]
        process.stdin.close()
        assert process.stdout.read() == ""
        assert process.wait(60) == 0
    assert {reply["id"] for reply in replies} == {1, 2, 3}


def test_nothing_else_needs_the_package() -> None:
    """The browser edition does not ship it, and the web server does not load it."""
    code = "import sys, opensteuer_app.browser, opensteuer_app.cli; print('mcp' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"
    script = (Path(__file__).parents[3] / "scripts" / "browser-runtime.py").read_text()
    assert re.search(r'LEFT_OUT = \{[^}]*"mcp"', script)
