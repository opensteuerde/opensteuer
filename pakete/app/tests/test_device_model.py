"""The model of the device: what may be shown of its answers, and what is proposed from a sentence.

No test here asks a real model; test_device_model_answers.py replays what one said.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from assistant_fake import VARIABLES
from device_model.evaluate import READY, YEAR, Events, Shell, ask, invented_case, request
from fastapi.testclient import TestClient
from opensteuer_app import browser
from opensteuer_app.assist import device
from opensteuer_app.assist.grounding import Grounding, Source, sentences
from opensteuer_app.assist.knowledge import Index, Passage
from opensteuer_app.assist.selection import sources_for
from opensteuer_app.assist.told import OpenQuestion, _schema, is_telling, read_number
from test_browser import _prepared  # noqa: F401

HOME_OFFICE = Source(
    "Homeoffice",
    "Du bekommst 6 € je Tag, an dem du überwiegend zu Hause gearbeitet hast, höchstens für 210 Tage im Jahr.",
)
EMPLOYEE = Source(
    "Arbeitnehmer-Pauschbetrag", "Für den Job sind es 1.230 € im Jahr.", "§ 9a Satz 1 Nr. 1 EStG"
)
CASH = Source("Bar bezahlt", "Wer bar zahlt, verliert den Abzug. Du musst überweisen.")


def check(answer: str, asked: str, *sources: Source) -> tuple[str, str | None]:
    text, _, problem = device.checked(answer, asked, sources, range(len(sources)))
    return text, problem


# -- what an answer may say --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        "Du bekommst 6 € je Tag, an dem du zu Hause gearbeitet hast, höchstens für 210 Tage.",
        "Höchstens zählen 210 Tage im Jahr.",
        "Der Pauschbetrag für den Job ist 1.230 € im Jahr (§ 9a EStG).",
        "Wer bar zahlt, verliert den Abzug.",
    ],
)
def test_an_answer_that_keeps_to_its_sources_passes(answer: str) -> None:
    assert check(answer, "Wie ist das?", HOME_OFFICE, EMPLOYEE, CASH) == (answer, None)


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("Du bekommst 5 € je Tag, an dem du zu Hause gearbeitet hast.", "number"),
        ("Du bekommst 6 € im Monat, wenn du zu Hause gearbeitet hast.", "number per something else"),
        ("Du bekommst 1.230 € je Tag im Homeoffice.", "number of something else"),
        ("Du bekommst sechs Euro je Tag, an dem du zu Hause gearbeitet hast.", "number word"),
        ("Das steht für den Job in § 35a EStG.", "paragraph"),
        ("Für den Job gilt der Pauschbetrag nach dem BGB.", "law"),
        ("Für den Job sind es 1.230 € bis zum 31.07.2026.", "date"),
        ("Wer bar zahlt, verliert den Abzug nicht.", "opposite"),
        ("Für den Job sind es 1.230 € im Jahr und sie sind steuerfrei.", "rule: tax free"),
        ("Bewahre alle Quittungen mindestens gut sortiert im Ordner auf.", "rule: at least"),
        ("Versicherungen, Benzin und Reparaturen gehören ebenfalls hierher.", "words"),
    ],
)
def test_a_sentence_without_a_source_is_found(answer: str, problem: str) -> None:
    assert Grounding([HOME_OFFICE, EMPLOYEE, CASH], "Wie ist das?").problem(answer) == problem
    assert check(answer, "Wie ist das?", HOME_OFFICE, EMPLOYEE, CASH)[0] == ""


def test_an_amount_that_only_the_question_names_is_no_proof() -> None:
    question = "Ich bekomme 20 € pro Tag im Homeoffice, oder?"
    assert check("Du bekommst 20 € je Tag im Homeoffice.", question, HOME_OFFICE)[1] == "number"


def test_a_question_about_another_year_gets_no_amount_of_this_one() -> None:
    assert check("Für den Job sind es 1.230 € im Jahr.", "Und 1990?", EMPLOYEE)[1] == "year"


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("Du bekommst 6 € je Tag, an dem", "unfinished"),
        ("Du solltest 6 € je Tag eintragen.", "advice"),
        ("Text 1 sagt, dass du 6 € je Tag bekommst.", "advice"),
        ("Ich bekomme 6 € je Tag, an dem ich zu Hause gearbeitet habe.", "advice"),
    ],
)
def test_talk_about_the_texts_and_broken_off_answers_are_not_shown(answer: str, problem: str) -> None:
    assert check(answer, "Wie viel?", HOME_OFFICE)[1] == problem


def test_a_question_for_an_amount_needs_one() -> None:
    assert check("Wer bar zahlt, verliert den Abzug.", "Wie viel ist das?", CASH)[1] == "no amount"


def test_without_a_chosen_source_nothing_is_shown() -> None:
    assert check("Du bekommst 6 € je Tag.", "Wie viel?") == ("", "no source")


def test_a_sentence_may_come_from_a_source_the_model_forgot_to_name() -> None:
    answer = "Höchstens zählen 210 Tage im Homeoffice. Wer bar zahlt, verliert den Abzug."
    assert device.checked(answer, "Wie?", [HOME_OFFICE, EMPLOYEE, CASH], [0]) == (answer, (0, 2), None)
    mixed = "Für den Job sind es 1.230 € je Tag, höchstens für 210 Tage."
    assert device.checked(mixed, "Wie?", [HOME_OFFICE, EMPLOYEE], [0, 1])[0] == ""


MOVING = Source(
    "Umzug",
    "Ziehst du wegen eines neuen Jobs um, kannst du die Kosten absetzen. Ohne Belege gibt es Pauschalen.",
)


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("Du kannst die Kosten für den Umzug absetzen.", "condition"),
        ("Du kannst die Kosten für den Umzug absetzen, wenn du wegen eines neuen Jobs umziehst.", None),
        (
            "Die Kosten für den Umzug kannst du absetzen. Das gilt, wenn du wegen eines neuen Jobs umziehst.",
            None,
        ),
        ("Du bekommst 6 € je Tag, an dem du zu Hause gearbeitet hast.", "limit"),
    ],
)
def test_a_right_keeps_its_condition_and_its_limit(answer: str, problem: str | None) -> None:
    assert check(answer, "Zählt das?", MOVING if "Umzug" in answer else HOME_OFFICE)[1] == problem


TENANT = Source(
    "Mieter: Kosten aus der Nebenkostenabrechnung absetzen",
    "20 % der Arbeitskosten gehen von der Steuer ab.",
    alone=True,
)
LETTING = Source(
    "Verbilligte Vermietung",
    "Deine Kosten kannst du voll absetzen, wenn die Miete mindestens zwei Drittel der ortsüblichen beträgt.",
    alone=True,
)


def test_a_tip_on_another_subject_does_not_answer_what_can_be_deducted() -> None:
    answer = LETTING.body
    assert check(answer, "Kann ich die Miete absetzen?", LETTING) == ("", "another subject")
    assert check(answer, "Was gilt bei der verbilligten Vermietung?", LETTING)[1] is None


def test_an_amount_belongs_to_what_was_asked() -> None:
    source = Source("Pauschbetrag", "Ein fester Betrag. Für den Job sind es 1.230 € im Jahr.")
    answer = "Für den Job sind es 1.230 € im Jahr."
    assert check(answer, "Wie viel Pflegepauschbetrag bekomme ich?", source) == ("", "another subject")
    assert check(answer, "Wie viel Pauschbetrag bekomme ich?", source) == (answer, None)


def test_money_back_needs_a_source_that_says_so() -> None:
    source = Source(
        "Steuer auf Dividenden", "Hat ein anderes Land Steuer genommen, zählt sie bis 25 Prozent."
    )
    answer = "Du bekommst die Steuer auf Dividenden zurück, wenn ein anderes Land Steuer genommen hat."
    assert check(answer, "Bekomme ich die Steuer auf Dividenden zurück?", source)[1] == "rule: refund"


def test_a_made_up_reason_or_nicht_is_found() -> None:
    source = Source("Pauschbetrag für Rentner", "Für Rentner sind es 102 € im Jahr.")
    for answer in (
        "Du zahlst Steuern nicht, da der Pauschbetrag für Rentner 102 € beträgt.",
        "Der Pauschbetrag für Rentner beträgt 102 €, da du Rentner bist.",
        "Das zahlst du nicht, der Pauschbetrag für Rentner beträgt 102 €.",
    ):
        assert check(answer, "Was gilt für Rentner?", source)[0] == ""


def test_a_question_with_a_condition_is_not_answered_with_an_amount_alone() -> None:
    source = Source(
        "Arbeitszimmer", "Für das Arbeitszimmer zählen 105 € im Monat, wenn du nur dort arbeitest."
    )
    asked = "Zählt mein Arbeitszimmer, wenn ich auch im Büro arbeite?"
    assert check("Für das Arbeitszimmer zählen 105 € im Monat.", asked, source) == ("", "condition")
    assert check(source.body, asked, source)[1] is None


def test_a_sentence_that_points_back_needs_the_one_before_it() -> None:
    source = Source(
        "Verlustvortrag",
        "Ein Verlust senkt das Einkommen in späteren Jahren. Gib dafür die Erklärung ab. "
        "Erst dann stellt das Finanzamt den Verlust fest.",
    )
    first, middle, last = sentences(source.body)
    assert check(f"{first} {last}", "Was ist ein Verlustvortrag?", source) == ("", "torn out")
    assert check(f"{first} {middle} {last}", "Was ist ein Verlustvortrag?", source)[1] is None


def test_a_right_to_what_only_the_question_names_is_found() -> None:
    source = Source("Wohnung", "Die Kosten für die neue Wohnung kannst du absetzen, wenn du umziehst.")
    answer = "Du kannst den neuen Boden in deiner Wohnung absetzen, wenn du umziehst."
    assert check(answer, "Kann ich den neuen Boden in meiner Wohnung absetzen?", source) == ("", "question")


@pytest.mark.parametrize(
    ("question", "title"),
    [
        ("Muss ich Geld von meinen Eltern angeben?", "Elterngeld"),
        ("Darf ich Kosten schätzen?", "Privat gefahrene Firmenwagen"),
    ],
)
def test_a_yes_or_no_needs_a_text_on_exactly_that(question: str, title: str) -> None:
    source = Source(title, "Der Betrag kommt aus dem Listenpreis, dem Fahrtenbuch oder deiner Schätzung.")
    assert check(source.body, question, source) == ("", "another subject")


def test_this_wage_is_only_said_where_somebody_asked_what_it_is() -> None:
    source = Source("Lohn aus dem Ausland", "Deutschland besteuert diesen Lohn.")
    assert check(source.body, "Ist Lohn aus dem Ausland steuerpflichtig?", source) == ("", "torn out")
    assert check(source.body, "Was ist Lohn aus dem Ausland?", source)[1] is None


def test_what_holds_for_letting_is_not_said_of_every_loan() -> None:
    source = Source(
        "Zinsen", "Zinsen für Kredite, mit denen du die vermietete Wohnung bezahlst, kannst du absetzen."
    )
    asked = "Kann ich Zinsen für den Hauskredit absetzen?"
    assert check("Du kannst Zinsen für den Hauskredit absetzen.", asked, source) == ("", "question")
    assert check("Du kannst Zinsen für Kredite absetzen.", asked, source) == ("", "letting")
    assert check(source.body, asked, source)[1] is None


def test_the_hint_of_another_question_decides_nothing() -> None:
    source = Source("Was hat das Arbeitszimmer gekostet?", "Es zählt der Teil für das Zimmer.", hint=True)
    assert check(source.body, "Kann ich mein Arbeitszimmer absetzen?", source) == ("", "hint")
    assert check(source.body, "Was gehört zum Arbeitszimmer?", source)[1] is None


def test_an_answer_speaks_of_what_was_asked() -> None:
    source = Source("Mutterschaftsgeld", "Es richtet sich nach deinem Netto.")
    answer = "Mutterschaftsgeld richtet sich nach deinem Netto."
    assert check(answer, "Was ist Mutterschaftsgeld?", source) == (answer, None)
    assert check(answer, "Muss ich Mutterschaftsgeld versteuern?", source) == ("", "another matter")


def test_what_holds_for_a_child_is_not_said_of_the_person() -> None:
    source = Source(
        "Schulgeld", "Gehen deine Kinder auf eine Privatschule, kannst du 30 % des Schulgelds absetzen."
    )
    answer = "Gehst du auf eine Privatschule, kannst du 30 % des Schulgelds absetzen."
    assert check(answer, "Kann ich Schulgeld absetzen?", source) == ("", "child")
    assert check(source.body, "Kann ich Schulgeld absetzen?", source)[1] is None


def test_two_tips_are_not_joined() -> None:
    first, second = TENANT.body, LETTING.body
    assert device.checked(first, "Was gilt für Mieter?", [TENANT, LETTING], [0]) == (first, (0,), None)
    both = device.checked(f"{first} {second}", "Was gilt für Mieter?", [TENANT, LETTING], [0, 1])
    assert both[2] == "mixed"


def test_the_model_does_not_read_what_holds_only_for_some_or_only_later() -> None:
    passages = [
        Passage("tip", "a", "Miete mindern", "Die Miete zählt.\nWann: Du bist Mieter."),
        Passage("tip", "b", "Miete ab dem nächsten Jahr", "Ab 2026 zählt die Miete höher."),
        Passage("question", "c", "Hast du Miete gezahlt?", "Du musst vor 2005 eingezahlt haben."),
        Passage("refusal", "e", "Miete aus dem Ausland", "Deutschland besteuert diese Miete."),
        Passage("question", "d", "Wie viel Miete war es?", "Trag die Miete ein."),
    ]
    index = Index(passages)
    read = sources_for(index, 2025, "Miete", [], None)
    assert {chosen.source.title for chosen in read} == {"Miete mindern", "Wie viel Miete war es?"}
    assert next(c.source.body for c in read if c.source.alone) == "Die Miete zählt."
    later = sources_for(index, 2026, "Miete", [passages[2], passages[3]], None)
    assert {chosen.source.title for chosen in later} == {p.title for p in passages}


def test_a_nicht_in_another_part_of_the_sentence_is_none() -> None:
    source = Source("Steuerbescheid", "Passt etwas nicht, hast du 1 Monat Zeit für einen Einspruch.")
    assert check("Für einen Einspruch hast du 1 Monat Zeit.", "Wie lange?", source)[1] is None
    assert check("Für einen Einspruch hast du 1 Monat keine Zeit.", "Wie lange?", source)[1] == "opposite"


def test_a_sentence_that_lost_its_beginning_gets_it_back() -> None:
    source = Source("Einspruch", "Mit einem Einspruch bittest du das Finanzamt um eine Prüfung.")
    said = "Einspruch bittest du das Finanzamt um eine Prüfung."
    assert check(said, "Was ist das?", source) == (source.body, None)


def test_one_may_be_written_as_a_number() -> None:
    source = Source("Einspruch", "Du kannst innerhalb eines Monats Einspruch einlegen.")
    assert check("Für den Einspruch hast du 1 Monat.", "Wie lange?", source)[1] is None
    assert check("Für den Einspruch hast du 1 Jahr.", "Wie lange?", source)[1] == "number"


def test_marks_and_a_leading_yes_are_taken_away() -> None:
    text = "Ja, für den Job sind es **1.230 €** im Jahr [1]."
    assert check(text, "Stimmt das?", EMPLOYEE) == ("Für den Job sind es 1.230 € im Jahr.", None)


def test_a_point_inside_a_number_or_an_abbreviation_ends_no_sentence() -> None:
    assert sentences("Es sind 1.230 €. Das gilt z. B. für Lohn (§ 9a Abs. 1 EStG).") == [
        "Es sind 1.230 €.",
        "Das gilt z. B. für Lohn (§ 9a Abs. 1 EStG).",
    ]
    assert Grounding([EMPLOYEE], "").problem("Für den Job sind es 1.230 € im Jahr.") is None


# -- numbers and sentences ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "number"),
    [
        ("null", 0),
        ("zwölf", 12),
        ("vierundzwanzig", 24),
        ("hundertachtzig", 180),
        ("hundertundeins", 101),
        ("zweihundertfünf", 205),
        ("tausend", 1000),
        ("zweitausenddreihundert", 2300),
        ("dreizehntausendvierhundertsechsundfünfzig", 13456),
        ("zweihunderttausend", 200000),
        ("ein", None),
        ("hunderte", None),
        ("achtung", None),
        ("zwanzigund", None),
        ("", None),
    ],
)
def test_number_words(word: str, number: int | None) -> None:
    assert read_number(word) == number


@pytest.mark.parametrize(
    ("message", "telling"),
    [
        ("Ich fahre 24 Kilometer.", True),
        ("Das waren 180 Tage.", True),
        ("Wie viele Kilometer zählen?", False),
        ("was zählt als Weg zur Arbeit", False),
        ("Kilometer", False),
    ],
)
def test_telling_is_told_from_asking(message: str, telling: bool) -> None:
    assert is_telling(message) is telling


# -- in the app --------------------------------------------------------------------------------------------


def written(answer: dict[str, Any]) -> Events:
    text = json.dumps(answer, ensure_ascii=False)
    return [
        {"type": "reading", "sources": 12},
        {"type": "object", "object": text[:9]},
        {"type": "object", "object": text},
        {"type": "end"},
    ]


class Said:
    """A model that says what the test wants."""

    def __init__(self) -> None:
        self.status: dict[str, Any] = READY
        self.answer: Events = written({"passt": "nein", "quellen": [], "antwort": ""})
        self.told: Events = written({"antworten": []})

    def __call__(self, sent: dict[str, Any]) -> Events:
        if sent["task"] == "status":
            return [self.status]
        return self.answer if sent["sources"] else self.told


@pytest.fixture
def said(monkeypatch: pytest.MonkeyPatch) -> Iterator[Said]:
    for name in VARIABLES:
        monkeypatch.delenv(f"OPENSTEUER_ASSISTANT_{name}", raising=False)
    yield Said()


@pytest.fixture
def shell(said: Said) -> Shell:
    return Shell(said)


@pytest.fixture
def app(tmp_path: Path) -> browser.Device:
    return browser.Device(str(tmp_path / "one"))


def question(app: browser.Device, shell: Shell, message: str, **extra: Any) -> Events:
    body = {"year": YEAR, "message": message, **extra}
    events: Events = request(app, shell, "POST", "/assistant/stream", body)
    return events


def text_of(events: Events) -> str:
    return "".join(event["text"] for event in events if event["type"] == "text")


def test_the_device_answers_by_itself_until_somebody_chooses(app: browser.Device, shell: Shell) -> None:
    view = request(app, shell, "GET", "/assistant/status")
    assert (view["provider"], view["configured"], view["host"]) == ("device", True, None)
    assert (view["case_data"], view["sensitive"], view["device"]["available"]) == (True, True, True)

    view = request(app, shell, "PUT", "/assistant/settings", {"provider": "off"})
    assert (view["provider"], view["configured"], view["device"]["available"]) == ("off", False, True)
    assert question(app, shell, "Was sind Werbungskosten?")[-1]["origin"] == "catalogue"

    view = request(app, shell, "PUT", "/assistant/settings", {"provider": "device"})
    assert (view["provider"], view["configured"]) == ("device", True)
    assert request(app, shell, "POST", "/assistant/check")["ok"] is True
    assert shell.elsewhere == []


@pytest.mark.parametrize(
    "reason", ["intelligence_off", "model_not_ready", "device_not_eligible", "os_too_old"]
)
def test_a_model_that_cannot_answer_says_why(
    app: browser.Device, shell: Shell, said: Said, reason: str
) -> None:
    request(app, shell, "PUT", "/assistant/settings", {"provider": "device"})
    said.status = {**READY, "available": False, "reason": reason}
    view = request(app, shell, "GET", "/assistant/status")
    assert (view["provider"], view["configured"]) == ("off", False)
    assert view["device"] == {"available": False, "reason": reason}
    assert question(app, shell, "Was sind Werbungskosten?")[-1]["origin"] == "catalogue"
    assert all(sent["task"] == "status" for sent in shell.requests)


def test_a_browser_without_a_shell_has_no_such_model(app: browser.Device, shell: Shell) -> None:
    shell.failure = "unreachable"
    view = request(app, shell, "GET", "/assistant/status")
    assert (view["provider"], view["configured"], view["device"]) == ("off", False, None)


def test_a_server_never_offers_the_device(
    client: TestClient, said: Said, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(device, "FROM_SHELL", False)
    view = client.get("/assistant/status").json()
    assert (view["provider"], view["device"]) == ("off", None)


def _sources(shell: Shell) -> list[str]:
    sent = next(sent for sent in reversed(shell.requests) if sent["task"] == "write")
    sources: list[str] = sent["sources"]
    return sources


@pytest.fixture
def model_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the checked answers, which would answer these questions before the model is asked."""
    monkeypatch.setattr("opensteuer_app.assist.answers.checked_answer", lambda message, year: None)


def test_a_checked_answer_needs_no_model(app: browser.Device, shell: Shell) -> None:
    events = question(app, shell, "Was passiert, wenn ich zu spät abgebe?")
    assert "Zuschlag" in text_of(events)
    assert events[-1]["origin"] == "catalogue"
    assert all(sent["task"] == "status" for sent in shell.requests)


@pytest.mark.usefixtures("model_first")
def test_a_proven_answer_names_its_sources(app: browser.Device, shell: Shell, said: Said) -> None:
    answer = "Du bekommst 6 € je Tag, an dem du zu Hause gearbeitet hast, höchstens für 210 Tage im Jahr."
    said.answer = written({"passt": "ja", "quellen": [1], "antwort": answer})
    events = question(app, shell, "Wie viel bekomme ich pro Tag im Homeoffice?")
    assert text_of(events) == answer
    assert [event["type"] for event in events] == ["text", "sources", "done"]
    assert events[1]["items"][0]["title"] in _sources(shell)[0]
    assert events[-1]["origin"] == "model"


@pytest.mark.usefixtures("model_first")
def test_an_unproven_answer_gives_way_to_the_help_it_chose(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    said.answer = written(
        {"passt": "ja", "quellen": [1], "antwort": "Du bekommst 50 € je Tag im Homeoffice."}
    )
    events = question(app, shell, "Wie viel bekomme ich pro Tag im Homeoffice?")
    assert "50" not in text_of(events)
    assert [event["type"] for event in events] == ["text", "passages", "done"]
    assert events[1]["items"][0]["title"] in _sources(shell)[0]
    assert events[-1]["origin"] == "catalogue"


@pytest.mark.parametrize(
    "broken",
    [
        [{"type": "error", "reason": "refused"}],
        [{"type": "object", "object": '{"passt": "ja", "ant'}, {"type": "end"}],
        [{"type": "object", "object": '{"passt": "ja"}'}],
        [],
    ],
)
def test_without_a_whole_answer_the_built_in_help_answers(
    app: browser.Device, shell: Shell, said: Said, broken: Events
) -> None:
    said.answer = broken
    events = question(app, shell, "Was sind Werbungskosten?")
    assert [event["type"] for event in events] == ["passages", "done"]


@pytest.mark.usefixtures("model_first")
def test_a_wrong_claim_is_answered_and_a_doubt_only_shows_the_help(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    answer = "Du bekommst 6 € je Tag, an dem du zu Hause gearbeitet hast, höchstens für 210 Tage im Jahr."
    said.answer = written({"quellen": [1], "antwort": answer, "passt": "nein"})
    events = question(app, shell, "Ich bekomme doch 20 € pro Homeoffice-Tag, oder?")
    assert (text_of(events), events[-1]["origin"]) == (answer, "model")
    events = question(app, shell, "Zahlt das Homeoffice der Arbeitgeber?")
    assert [event["type"] for event in events] == ["text", "passages", "done"]
    assert events[-1]["origin"] == "catalogue"


@pytest.mark.usefixtures("model_first")
def test_another_subject_is_turned_down(app: browser.Device, shell: Shell, said: Said) -> None:
    said.answer = written({"passt": "andere", "quellen": [], "antwort": "Nimm den kleinen."})
    events = question(app, shell, "Welches Auto soll ich kaufen?")
    assert text_of(events).startswith("Dabei kann ich dir nicht helfen.")
    assert [event["type"] for event in events] == ["text", "done"]


def test_a_tax_question_the_model_takes_for_another_subject_gets_the_help(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    said.answer = written({"passt": "andere", "quellen": [1, 2, 3], "antwort": "Das ist steuerfrei."})
    events = question(app, shell, "Was gilt für das Dienstrad?")
    assert events[-1]["origin"] == "catalogue"
    assert "Dabei kann ich dir nicht helfen" not in text_of(events)
    assert any("Dienstrad" in p["title"] for e in events if e["type"] == "passages" for p in e["items"])


def test_the_engine_answers_what_it_knows(app: browser.Device, shell: Shell) -> None:
    case = invented_case(app, shell)
    for message in ("Was fehlt noch?", "Wie viel bekomme ich zurück?", "Bis wann muss ich abgeben?"):
        assert question(app, shell, message, assessment_id=case)[-1]["origin"] == "catalogue"
    assert all(sent["task"] == "status" for sent in shell.requests)


@pytest.mark.usefixtures("model_first")
def test_a_question_with_words_of_the_case_is_no_question_about_it(app: browser.Device, shell: Shell) -> None:
    case = invented_case(app, shell)
    for message in ("Wie viel bekomme ich pro Tag im Homeoffice?", "Welche Frist hat ein Einspruch?"):
        question(app, shell, message, assessment_id=case)
        assert shell.requests[-1]["task"] == "write", message


def test_own_answers_are_read_when_somebody_asks_for_them(app: browser.Device, shell: Shell) -> None:
    case = invented_case(app, shell)
    question(app, shell, "Welchen Bruttolohn habe ich eingetragen?", assessment_id=case)
    assert "48.000" in _sources(shell)[0]
    question(app, shell, "Was ist ein Bruttolohn?", assessment_id=case)
    assert "48.000" not in "".join(_sources(shell))


# -- a sentence on a step ----------------------------------------------------------------------------------


def _told(*answers: tuple[int, str]) -> Events:
    return written({"antworten": [{"frage": f"F{number}", "wert": value} for number, value in answers]})


def _tell(app: browser.Device, shell: Shell, screen: str, tell: str) -> dict[str, Any]:
    events = ask(app, shell, invented_case(app, shell), {"screen": screen, "tell": tell})
    return {event["key"]: event["value"] for event in events if event["type"] == "proposal"}


def test_a_sentence_becomes_cards_and_nothing_is_stored(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    case = invented_case(app, shell)
    said.told = _told((1, "24 Kilometer"), (2, "190 Tage"))
    item = {"screen": "src.job.commuting_km", "tell": "Ich fahre 24 Kilometer und war ungefähr 190 Tage da."}
    before = request(app, shell, "GET", f"/assessments/{case}")
    events = ask(app, shell, case, item)
    cards = [event for event in events if event["type"] == "proposal"]
    assert [(card["key"], card["value"]) for card in cards] == [
        ("src.job.commuting_km", "24"),
        ("src.job.commuting_days", "190"),
    ]
    assert events[-1]["type"] == "done"
    assert request(app, shell, "GET", f"/assessments/{case}") == before


@pytest.mark.parametrize(
    ("tell", "answers"),
    [
        # A number that was not said, a guess, a span, both ways, another unit, a week instead of the year.
        ("Ich fahre 24 Kilometer.", [(1, "25 Kilometer")]),
        ("Es sind mehr als 24 Kilometer.", [(1, "24")]),
        ("Es sind zwischen 15 und 20 Kilometer.", [(1, "15"), (1, "20")]),
        ("Hin und zurück sind es 48 Kilometer.", [(1, "48")]),
        ("Der Bus kostet 49 Euro.", [(1, "49")]),
        ("Ich fahre an 3 Tagen in der Woche.", [(2, "3")]),
        ("Ich wohne weit weg.", [(1, "weit weg"), (3, "ja")]),
    ],
)
def test_what_was_not_clearly_said_is_not_proposed(
    app: browser.Device, shell: Shell, said: Said, tell: str, answers: list[tuple[int, str]]
) -> None:
    said.told = _told(*answers)
    assert _tell(app, shell, "src.job.commuting_km", tell) == {}


def test_one_number_for_two_questions_is_not_proposed(app: browser.Device, shell: Shell, said: Said) -> None:
    said.told = _told((1, "900 Euro"), (2, "900 Euro"))
    assert _tell(app, shell, "child.kid.childcare_costs", "Kita und Schule haben 900 Euro gekostet.") == {}


@pytest.mark.parametrize(
    ("screen", "tell", "answer", "value"),
    [
        ("src.job.commuting_own_car", "Nein, ich hatte kein eigenes Auto.", "nein", False),
        ("src.job.commuting_km", "Zur Arbeit sind es vierundzwanzig Kilometer.", "vierundzwanzig", "24"),
        ("src.job.equipment_1_price", "Bezahlt habe ich 1.349,90 €.", "1.349,90 €", "1349.90"),
        ("child.kid.birth_date", "Sie ist am 14.03.2019 geboren.", "14.03.2019", "2019-03-14"),
    ],
)
def test_every_kind_of_answer_is_read_from_the_sentence(
    app: browser.Device, shell: Shell, said: Said, screen: str, tell: str, answer: str, value: bool | str
) -> None:
    said.told = _told((1, answer))
    assert _tell(app, shell, screen, tell) == {screen: value}


def test_a_yes_needs_a_word_of_its_own_question(app: browser.Device, shell: Shell, said: Said) -> None:
    said.told = _told(*((number, "ja") for number in range(1, 9)))
    assert _tell(app, shell, "src.job.home_office_days", "Ich habe viel zu Hause gearbeitet.") == {}


def test_the_price_of_something_else_is_not_proposed(app: browser.Device, shell: Shell, said: Said) -> None:
    said.told = _told((1, "310 Euro"))
    assert _tell(app, shell, "hh.craftsmen_labour", "Die Farbe allein hat 310 Euro gekostet.") == {}


def test_a_value_the_question_does_not_take_makes_no_card(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    said.told = _told((1, "4000 Kilometer"))
    assert _tell(app, shell, "src.job.commuting_km", "Es sind 4000 Kilometer.") == {}


def test_the_model_gets_the_choices_of_a_question() -> None:
    options = (("standard", "19 Prozent"), ("none", "Ohne Mehrwertsteuer"))
    schema = _schema([OpenQuestion("k", "choice", "Steuer", "Wie viel?", options=options)])
    items = schema["properties"][0]["shape"]["items"]
    assert items["properties"][1]["shape"]["options"] == ["19 Prozent", "Ohne Mehrwertsteuer"]


def test_the_voice_interview_asks_the_device_without_a_consent(
    app: browser.Device, shell: Shell, said: Said
) -> None:
    case = invented_case(app, shell)
    said.told = _told((1, "24 Kilometer"))
    body = {
        "assessment_id": case,
        "sentence": "Ich fahre 24 Kilometer zur Arbeit.",
        "screen": ["src.job.commuting_km", "src.job.commuting_days"],
        "asked": None,
    }
    told = request(app, shell, "POST", "/assistant/sentence", body)
    assert told["answers"] == [{"key": "src.job.commuting_km", "value": "24", "sure": True}]
    assert shell.elsewhere == []
