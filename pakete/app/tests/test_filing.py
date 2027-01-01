"""The way to the tax office: duty to send online, documents, frozen result, notice, and the PDF."""

from __future__ import annotations

import copy
import re
from collections.abc import Iterator
from datetime import date
from typing import Any

import pypdfium2
import pytest
from fastapi.testclient import TestClient
from opensteuer_app import submission as submission_module
from opensteuer_app.api import create_app
from opensteuer_app.catalogue import available_years
from opensteuer_app.disclaimer import disclaimer_text
from opensteuer_app.filing import _document_rules, guide_texts
from opensteuer_app.forms import load_forms
from opensteuer_app.submission import Notice, Submission, comparison, notice_deadline

FACTS: dict[str, Any] = {
    "tp.a.birth_date": "1985-04-12",
    "tp.a.church_member": False,
    "tp.a.health_cost_support": True,
    "tp.a.disability_degree": "50",
    "src.s1.tax_class": "1",
    "src.s1.gross_wage": "48250.60",
    "src.s1.wage_tax": "6812.33",
    "src.s1.solidarity_withheld": "0",
    "src.s1.church_tax_withheld": "0",
    "src.s1.pension_employee": "4487.31",
    "src.s1.pension_employer": "4487.31",
    "src.s1.health_employee": "4125.42",
    "src.s1.health_sick_pay": True,
    "src.s1.care_employee": "900.10",
    "src.s1.unemployment_employee": "627.26",
    "src.s1.employer_subsidy": False,
    "src.s1.commuting_km": "28",
    "src.s1.commuting_days": "210",
    "src.s1.commuting_own_car": True,
    "src.s1.union_fees": "120.50",
    "hh.donations": "99.01",
}


def case_file(year: int = 2025, facts: dict[str, Any] = FACTS) -> dict[str, Any]:
    return {
        "format": "opensteuer-case",
        "version": 1,
        "labels": {"entities": {"a": "Łucja Größe-Şahin", "s1": "Bäckerei Übermut"}},
        "assessment": {
            "year": year,
            "filing": "single",
            "taxpayers": [{"id": "a"}],
            "sources": [{"id": "s1", "taxpayer_id": "a", "kind": "employment"}],
            "facts": [{"key": key, "value": value, "origin": "user"} for key, value in facts.items()],
        },
    }


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    path = tmp_path_factory.mktemp("filing") / "test.db"
    with TestClient(create_app(f"sqlite:///{path}")) as client:
        yield client


def load(client: TestClient, data: dict[str, Any]) -> int:
    response = client.post("/import", json=data)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


@pytest.fixture
def case(shared: TestClient) -> int:
    return load(shared, case_file())


def today_is(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    class _Date(date):
        @classmethod
        def today(cls) -> date:
            return day

    monkeypatch.setattr("opensteuer_app.filing.date", _Date)


# -- rule data -----------------------------------------------------------------------------------------------


def test_every_document_rule_has_texts_and_names_known_forms() -> None:
    texts = guide_texts()["documents"]
    used: set[str] = set()
    for year in available_years():
        register = load_forms(year)
        rules = _document_rules(year)
        # A year whose official forms are not all published has no rules for them either.
        published = register is not None and register.complete
        assert published == bool(rules)
        assert published == (year in guide_texts()["paper_forms"])
        if not published:
            continue
        fields = {
            form.id: {part for line in form.lines for kz in _kz(line.kz) for part in re.split(r"\D+", kz)}
            for form in register.forms
        }
        for rule in rules:
            used.add(rule["id"])
            for condition in rule["when"]:
                assert condition["form"] in fields, rule["id"]
                assert set(condition.get("kz", ())) <= fields[condition["form"]], (year, rule["id"])
    assert used == set(texts)


def _kz(kz: Any) -> tuple[str, ...]:
    return () if kz is None else (kz,) if isinstance(kz, str) else tuple(kz)


# -- what the case needs -------------------------------------------------------------------------------------


def test_the_way_of_an_employee(shared: TestClient, case: int) -> None:
    view = shared.get(f"/assessments/{case}/filing").json()
    assert view["must_online"] is False
    assert view["forms_available"] is True
    assert view["paper_forms"].endswith("id=est25")
    assert view["filing_kind"] == "application"
    assert view["submission"] is None
    assert [(item["id"], item["action"]) for item in view["documents"]] == [
        ("disability_proof", "send"),
        ("job_receipts", "keep"),
        ("donation_receipts", "keep"),
    ]
    assert view["documents"][0]["citation"] == "§ 65 Abs. 3 Satz 2 EStDV"


def test_a_self_employed_person_has_to_file_online(shared: TestClient) -> None:
    data = case_file(facts={"tp.a.birth_date": "1985-04-12", "tp.a.church_member": False})
    data["assessment"]["sources"][0]["kind"] = "self_employed"
    view = shared.get(f"/assessments/{load(shared, data)}/filing").json()
    assert view["must_online"] is True


def test_a_year_without_official_forms(shared: TestClient) -> None:
    case_id = load(shared, case_file(year=2026))
    view = shared.get(f"/assessments/{case_id}/filing").json()
    assert view["forms_available"] is False
    assert view["paper_forms"] is None
    assert view["documents"] == []
    assert shared.get(f"/assessments/{case_id}/filing.pdf").status_code == 409


# -- sending -------------------------------------------------------------------------------------------------


def test_sending_freezes_the_result_until_it_is_opened_again(
    shared: TestClient, case: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    today_is(monkeypatch, date(2026, 3, 2))
    path = f"/assessments/{case}"
    balance = shared.get(f"{path}/overview").json()["settlement"]["balance"]
    sent = shared.put(f"{path}/submission", json={"sent_on": "2026-03-01", "route": "online"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["figures"]["balance"] == balance
    note = {"sent_on": "2026-03-01", "route": "online", "balance": balance, "reopened": False}
    assert shared.get(path).json()["submission"] == note

    change = {"value": "60000.00", "origin": "user"}
    assert shared.put(f"{path}/facts/src.s1.gross_wage", json=change).status_code == 409
    assert shared.delete(f"{path}/facts/src.s1.gross_wage").status_code == 409
    # Ticks and the place in the questionnaire are no answers.
    assert shared.patch(path, json={"interview": {"form_done": {}}}).status_code == 200

    assert shared.post(f"{path}/submission/reopen").json()["reopened"] is True
    assert shared.put(f"{path}/facts/src.s1.gross_wage", json=change).status_code == 200
    kept = shared.get(f"{path}/filing").json()
    assert kept["submission"]["figures"]["balance"] == balance
    assert kept["balance"] != balance

    again = shared.put(f"{path}/submission", json={"sent_on": "2026-03-02", "route": "paper"}).json()
    assert again["figures"]["balance"] == kept["balance"]
    assert again["reopened"] is False

    assert shared.delete(f"{path}/submission").status_code == 204
    assert shared.get(path).json()["submission"] is None
    assert shared.delete(f"{path}/submission").status_code == 409


@pytest.mark.parametrize("day", ["2026-03-03", "2025-12-31"])
def test_an_impossible_day_of_sending(
    shared: TestClient, case: int, monkeypatch: pytest.MonkeyPatch, day: str
) -> None:
    today_is(monkeypatch, date(2026, 3, 2))
    response = shared.put(f"/assessments/{case}/submission", json={"sent_on": day, "route": "online"})
    assert response.status_code == 422


def test_an_incomplete_case_cannot_be_marked_as_sent(shared: TestClient) -> None:
    facts = {key: value for key, value in FACTS.items() if key != "src.s1.gross_wage"}
    case_id = load(shared, case_file(facts=facts))
    response = shared.put(
        f"/assessments/{case_id}/submission", json={"sent_on": "2026-03-01", "route": "online"}
    )
    assert response.status_code == 409


def test_a_sent_case_survives_export_import_and_can_be_deleted(shared: TestClient, case: int) -> None:
    path = f"/assessments/{case}"
    shared.put(f"{path}/submission", json={"sent_on": "2026-03-01", "route": "paper"})
    before = shared.get(f"{path}/filing").json()["submission"]
    data = shared.get(f"{path}/export").json()
    copied = load(shared, data)
    assert shared.get(f"/assessments/{copied}/filing").json()["submission"] == before
    assert shared.delete(f"/assessments/{copied}").status_code == 204
    broken = copy.deepcopy(data)
    broken["labels"]["submission"]["figures"]["balance"] = "a lot"
    assert shared.post("/import", json=broken).status_code == 422


# -- the notice ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dated", "announced", "objection"),
    [
        # Monday + 4 = Friday 6 March; 6 April 2026 is Easter Monday, so the 7th.
        ("2026-03-02", "2026-03-06", "2026-04-07"),
        # Wednesday + 4 = Sunday, so Monday 15 June; one month later is a Wednesday.
        ("2026-06-10", "2026-06-15", "2026-07-15"),
        # Tuesday 27 January + 4 = Saturday 31 January, so Monday 2 February; Monday 2 March.
        ("2026-01-27", "2026-02-02", "2026-03-02"),
        # Thursday 27 August + 4 = Monday 31 August; September has 30 days: Wednesday the 30th.
        ("2026-08-27", "2026-08-31", "2026-09-30"),
        # 22 December + 4 = Saturday 26 December, a holiday; Monday 28 December; 28 January is a Thursday.
        ("2026-12-22", "2026-12-28", "2027-01-28"),
    ],
)
def test_last_day_for_an_objection(dated: str, announced: str, objection: str) -> None:
    found = notice_deadline(2025, date.fromisoformat(dated))
    assert found is not None
    assert (found["announced"], found["objection"]) == (announced, objection)
    assert found["objection_citation"] == "§ 355 Abs. 1 AO"


def test_no_deadline_for_a_notice_under_the_old_rule() -> None:
    assert notice_deadline(2023, date(2024, 12, 30)) is None


def test_the_notice_is_compared_figure_by_figure() -> None:
    sent = Submission(
        sent_on=date(2026, 3, 1),
        route="online",
        figures={
            "taxable_income": "31120.44",
            "assessed_income_tax": "4100",
            "solidarity_surcharge": "0.00",
            "church_tax": "0.00",
            "balance": "-812.33",
        },
        citations={"taxable_income": "§ 2 Abs. 5 EStG"},
        steps=[],
        notice=Notice(
            dated=date(2026, 5, 4),
            figures={"taxable_income": "31120", "assessed_income_tax": "4356", "balance": "-556.33"},
        ),
    )
    rows = {row["figure"]: row for row in comparison(sent)}
    assert list(rows) == ["taxable_income", "assessed_income_tax", "balance"]
    assert rows["taxable_income"]["same"] is True
    assert rows["taxable_income"]["citation"] == "§ 2 Abs. 5 EStG"
    assert rows["assessed_income_tax"]["delta"] == "256.00"
    assert rows["assessed_income_tax"]["same"] is False
    assert rows["balance"]["delta"] == "256.00"


def test_the_notice_over_http(shared: TestClient, case: int, monkeypatch: pytest.MonkeyPatch) -> None:
    path = f"/assessments/{case}"
    body = {"dated": "2026-05-04", "figures": {"balance": "-100"}}
    assert shared.put(f"{path}/notice", json=body).status_code == 409
    today_is(monkeypatch, date(2026, 5, 10))
    shared.put(f"{path}/submission", json={"sent_on": "2026-03-01", "route": "online"})
    notice = shared.put(f"{path}/notice", json=body).json()["notice"]
    assert notice["rows"][0]["notice"] == "-100.00"
    # Monday 4 May + 4 = Friday 8 May; one month later Monday 8 June.
    assert notice["deadline"]["objection"] == "2026-06-08"
    for wrong in ("2026-02-01", "2026-05-11"):
        assert shared.put(f"{path}/notice", json={**body, "dated": wrong}).status_code == 422
    assert shared.put(f"{path}/notice", json={**body, "figures": {"balance": "1,5"}}).status_code == 422
    assert shared.delete(f"{path}/notice").status_code == 204
    assert shared.get(f"{path}/filing").json()["submission"]["notice"] is None


def test_the_holidays_are_the_nationwide_ones() -> None:
    assert len(submission_module.nationwide_holidays(2026)) >= 7
    assert date(2026, 11, 1) not in submission_module.nationwide_holidays(2026)


# -- the PDF -------------------------------------------------------------------------------------------------


def pages_of(content: bytes) -> list[str]:
    document = pypdfium2.PdfDocument(content)
    try:
        return [_squeezed(page.get_textpage().get_text_range()) for page in document]
    finally:
        document.close()


def _squeezed(text: str) -> str:
    """Without white space and the hyphens of broken lines, so that the setting does not matter."""
    return re.sub(r"[\s\u00ad\ufffe\u0002]+", "", text)


def test_the_pdf_shows_exactly_the_lines_of_the_forms(shared: TestClient, case: int) -> None:
    response = shared.get(f"/assessments/{case}/filing.pdf", params={"route": "paper"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    pages = pages_of(response.content)
    forms = shared.get(f"/assessments/{case}/forms").json()["forms"]

    cover = pages[0]
    assert "MeineSteuererklärung2025" in cover
    assert "ŁucjaGröße-Şahin" in cover
    assert "UnterschreibvonHand" in cover
    assert disclaimer_text().replace(" ", "") in cover
    assert "steuerbescheinigung" not in cover.lower()

    frame = r"Seite\d+von\d+|MeineSteuererklärung2025|Ausfüllhilfe,nichtdasamtlicheFormular|ŁucjaGröße-Şahin"
    text = re.sub(frame, "", "".join(pages[1:]))
    marks = [_squeezed(f"Formular {index} von {len(forms)}") for index in range(1, len(forms) + 1)]
    for form, title, end in zip(forms, marks, [*marks[1:], "Dasschickstdumit"], strict=True):
        body = text[text.index(title) : text.index(end)]
        position = body.index(title)
        allowed = [title, form["name"], form["instance"] or ""]
        for line in form["lines"]:
            expected = _squeezed(f"{line['line'] or ''}{line['label']}")
            position = body.index(expected, position)
            allowed += [
                expected,
                line["kz"] or "",
                line["note"] or "",
                line["value"] or "",
                line["person"] or "",
            ]
            if line["value"] is not None:
                position = body.index(_squeezed(line["value"]), position)
        # No other number stands between them.
        rest = body
        for part in sorted(map(_squeezed, allowed), key=len, reverse=True):
            if part:
                rest = rest.replace(part, "")
        assert re.findall(r"\d+", rest) == []


def test_the_pdf_is_a4_tagged_and_numbered(shared: TestClient, case: int) -> None:
    content = shared.get(f"/assessments/{case}/filing.pdf").content
    document = pypdfium2.PdfDocument(content)
    assert [round(side) for side in document[0].get_size()] == [595, 842]
    assert document.is_tagged()
    count = len(document)
    document.close()
    pages = pages_of(content)
    for number, page in enumerate(pages, 1):
        assert f"Seite{number}von{count}" in page
        assert "Ausfüllhilfe,nichtdasamtlicheFormular" in page
    assert all("ŁucjaGröße-Şahin" in page and "2025" in page for page in pages)


def test_markup_in_a_name_is_only_text(shared: TestClient) -> None:
    data = case_file()
    data["labels"]["entities"]["a"] = '#read("/etc/passwd") *x* $y$ <b>'
    response = shared.get(f"/assessments/{load(shared, data)}/filing.pdf")
    assert response.status_code == 200, response.text
    assert '#read("/etc/passwd")*x*$y$<b>' in pages_of(response.content)[0]
