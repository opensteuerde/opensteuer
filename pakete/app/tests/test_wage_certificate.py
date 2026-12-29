"""Reading an uploaded wage tax certificate: only invented people and amounts, all files made here."""

from __future__ import annotations

import importlib.util
import io
import logging
import stat
import threading
import time
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient
from opensteuer_app import document_worker, documents
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.wage_certificate import Word, _definition, _split, load_lines, read_certificate
from PIL import Image

URL = "/documents/wage-certificate"
# pdfium is not thread-safe. The app uses it only in child processes, the fake recognition here in threads.
PDFIUM = threading.Lock()


def _load_sample_script() -> ModuleType:
    path = Path(__file__).resolve().parents[3].joinpath("scripts", "sample-certificate.py")
    spec = importlib.util.spec_from_file_location("sample_certificate", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sample = _load_sample_script()
FULL = {
    "1": "01.01.2025 - 31.12.2025",
    "3": "51.266 00",
    "4": "8.013 12",
    "5": "12 50",
    "6": "721 17",
    "22a": "4.767 74",
    "23a": "4.767 74",
    "25": "4.383 24",
    "26": "1.230 38",
    "27": "666 46",
}


def _post(client: TestClient, data: bytes, year: int = 2025, kind: str = "application/pdf"):
    return client.post(f"{URL}?year={year}", content=data, headers={"content-type": kind})


def _read(client: TestClient, values: dict[str, str], year: int = 2025, **options) -> dict:
    response = _post(client, sample.write_pdf(*sample.certificate(values, year, **options)), year)
    assert response.status_code == 200, response.text
    return response.json()


def _values(answer: dict) -> dict[str, object]:
    return {item["suffix"]: item["value"] for item in answer["values"]}


def _unread_line(answer: dict, line: str) -> bool:
    return any(text.startswith(f"Nr. {line}:") for text in answer["unread"])


# -- the official layout ---------------------------------------------------------------------------------


def test_every_answer_of_the_certificate_screens_is_read(client: TestClient) -> None:
    answer = _read(client, FULL, allowance="1.200 00", tax_class="3")
    assert answer["year"] == 2025
    assert answer["employer"] == "Muster GmbH"
    assert answer["unread"] == []
    assert answer["not_covered"] == []
    assert _values(answer) == {
        "tax_class": "3",
        "allowance_on_card": True,
        "gross_wage": "51266.00",
        "wage_tax": "8013.12",
        "solidarity_withheld": "12.50",
        "church_tax_withheld": "721.17",
        "pension_employer": "4767.74",
        "pension_employee": "4767.74",
        "health_employee": "4383.24",
        "care_employee": "1230.38",
        "unemployment_employee": "666.46",
        "commuting_tax_free_reimbursement": "0.00",
        "commuting_flat_taxed_reimbursement": "0.00",
    }
    gross = next(item for item in answer["values"] if item["suffix"] == "gross_wage")
    assert gross["line"] == "3"
    assert gross["label"] == load_catalogue(2025).texts["src.{source}.gross_wage"].label


def test_both_addresses_are_read(client: TestClient) -> None:
    answer = _read(client, FULL)
    assert answer["employer_address"] == "Beispielweg 1, 12345 Musterstadt"
    assert answer["employee_address"] == "Beispielstraße 2, 12345 Musterstadt"


@pytest.mark.parametrize(
    ("employer", "expected"),
    [
        (
            ("Muster GmbH", "Am Alten Markt 12-14 a", "D-54321 Bad Beispiel"),
            "Am Alten Markt 12-14 a, 54321 Bad Beispiel",
        ),
        (("Muster GmbH, Beispielweg 1", "12345 Musterstadt"), "Beispielweg 1, 12345 Musterstadt"),
        (("Muster GmbH", "Postfach 1234", "12345 Musterstadt"), None),
        (("Muster GmbH", "Beispielweg", "12345 Musterstadt"), None),
        (("Muster GmbH", "Steuernummer 1234", "12345 Musterstadt"), None),
        (("Muster GmbH", "Beispielweg 1", "Musterstadt"), None),
    ],
)
def test_the_address_of_the_employer_is_never_guessed(
    client: TestClient, employer: tuple[str, ...], expected: str | None
) -> None:
    answer = _read(client, FULL, employer=employer)
    assert answer["employer_address"] == expected
    # Without it nobody knows whose address the other one is.
    assert (answer["employee_address"] is None) == (expected is None)


def test_a_third_address_leaves_the_home_open(client: TestClient) -> None:
    texts, lines = sample.certificate(FULL)
    texts += [(60, 180, 10, "Lohnbüroweg 5"), (60, 193, 10, "54321 Beispielhausen")]
    answer = _post(client, sample.write_pdf(texts, lines)).json()
    assert answer["employee_address"] is None
    assert answer["employer_address"] == "Beispielweg 1, 12345 Musterstadt"


def test_the_values_are_accepted_by_the_facts_api(client: TestClient) -> None:
    more = {"15": "900 00", "17": "120 00", "18": "60 00", "21": "300 00", "24a": "500 00"}
    pension = {"8": "9.000 00", "9": "700 00", "29": "9.000 00", "31": "07 - 12", "32": "200 00"}
    answer = _read(client, FULL | more | pension)
    household = client.post("/households", json={"name": "Test"}).json()["id"]
    case = client.post(f"/households/{household}/assessments", json={"year": 2025, "filing": "single"}).json()
    base = f"/assessments/{case['id']}"
    client.post(f"{base}/entities", json={"kind": "taxpayer", "id": "p1"})
    job = {"kind": "source", "id": "job1", "taxpayer_id": "p1", "source_kind": "employment"}
    assert client.post(f"{base}/entities", json=job).status_code == 201
    assert len(answer["values"]) >= 20
    for item in answer["values"]:
        stored = client.put(f"{base}/facts/src.job1.{item['suffix']}", json={"value": item["value"]})
        assert stored.status_code == 200, item


@pytest.mark.parametrize("year", available_years())
def test_every_question_of_the_certificate_screens_has_a_line(year: int) -> None:
    known = {entry.get("suffix") for entry in load_lines(year).values()}
    known |= {"tax_class", "allowance_on_card", "employer_subsidy"}
    # Whether the health insurance pays sick pay is not printed on the certificate.
    known.add("health_sick_pay")
    asked = {
        entry.key.rsplit(".", 1)[1]
        for entry in load_catalogue(year).entries
        if entry.entity == "source" and entry.screen in {"cert_a", "cert_b", "cert_subsidy"}
    }
    assert asked <= known


def test_every_line_with_a_question_names_an_existing_one() -> None:
    keys = {entry.key for year in available_years() for entry in load_catalogue(year).entries}
    for year in available_years():
        for line, entry in load_lines(year).items():
            if "suffix" in entry:
                assert f"src.{{source}}.{entry['suffix']}" in keys, line
            elif entry.get("kind", "amount") in {"amount", "count", "letters"}:
                assert entry["note"], line


def test_an_empty_line_gives_no_value(client: TestClient) -> None:
    answer = _read(client, {key: text for key, text in FULL.items() if key not in {"5", "6"}})
    assert {"solidarity_withheld", "church_tax_withheld"}.isdisjoint(_values(answer))
    assert answer["unread"] == []


def test_the_lines_for_the_way_to_work_are_read_and_0_when_empty(client: TestClient) -> None:
    answer = _read(client, FULL | {"17": "120 00"})
    assert _values(answer)["commuting_tax_free_reimbursement"] == "120.00"
    assert _values(answer)["commuting_flat_taxed_reimbursement"] == "0.00"
    # Something was not legible, so an empty box proves nothing.
    answer = _read(client, FULL | {"6": "x7 1"})
    assert answer["unread"]
    assert "commuting_flat_taxed_reimbursement" not in _values(answer)


def test_lines_without_a_question_are_named_with_their_amount(client: TestClient) -> None:
    more = {"2": "3", "letters": "M FR", "7": "55 10", "10": "9.000 00", "16a": "1.234 56", "28": "2.400 00"}
    answer = _read(client, FULL | more | {"34": "77 00"})
    named = {item["line"]: item["text"] for item in answer["not_covered"]}
    assert set(named) == {"2", "7", "10", "16a", "28", "34"}
    assert "9.000,00 €" in named["10"]
    assert "1.234,56 €" in named["16a"]
    letters = [item["text"] for item in answer["not_covered"] if item["line"] == "2"]
    assert len(letters) == 3
    assert {text[:3] for text in letters[1:]} == {"M: ", "FR:"}
    assert answer["unread"] == []


def test_pension_fund_and_statutory_pension_are_added(client: TestClient) -> None:
    answer = _read(client, FULL | {"22b": "100 10", "23b": "100 10"})
    employer = next(item for item in answer["values"] if item["suffix"] == "pension_employer")
    assert (employer["value"], employer["line"]) == ("4867.84", "22a, 22b")


def test_a_sum_with_an_unread_half_reports_both_lines(client: TestClient) -> None:
    answer = _read(client, FULL | {"22b": "100"})
    assert "pension_employer" not in _values(answer)
    assert _unread_line(answer, "22a")
    assert _unread_line(answer, "22b")


def test_employer_subsidies_answer_the_question_before_them(client: TestClient) -> None:
    values = _values(_read(client, FULL | {"24b": "2.400 00", "24c": "600 00"}))
    assert values["employer_subsidy"] is True
    assert values["employer_subsidy_private"] == "2400.00"
    assert values["employer_subsidy_care"] == "600.00"
    assert "employer_subsidy_statutory" not in values


@pytest.mark.parametrize(
    ("values", "suffix", "expected"),
    [
        ({"8": "9.000 00", "30": "2019"}, "service_pension_start_year", "2019"),
        ({"9": "9.000 00", "30": "2019"}, "service_pension_one_off_start_year", "2019"),
        ({"8": "9.000 00", "31": "07 - 12"}, "service_pension_gap_months", "6"),
    ],
)
def test_service_pension_details(
    client: TestClient, values: dict[str, str], suffix: str, expected: str
) -> None:
    assert _values(_read(client, FULL | values))[suffix] == expected


def test_start_year_of_two_pensions_is_not_guessed(client: TestClient) -> None:
    answer = _read(client, FULL | {"8": "9.000 00", "9": "500 00", "30": "2019"})
    assert _unread_line(answer, "30")


def test_2026_has_its_own_layout(client: TestClient) -> None:
    values = FULL | {"1": "01.01.2026 - 31.12.2026"}
    extra = [("SteuerfreibetragAktivrente", "6.000 00")]
    answer = _read(client, values, 2026, extra=extra)
    assert answer["year"] == 2026
    assert _values(answer)["active_pension_tax_free"] == "6000.00"
    assert answer["unread"] == []
    # Nr. 28 is not used in 2026, so an amount there is an unknown layout.
    assert _unread_line(_read(client, values | {"28": "10 00"}, 2026), "28")


def test_an_extra_line_is_named(client: TestClient) -> None:
    answer = _read(client, FULL, extra=[("Vermögenswirksame Leistungen", "480 00")])
    assert answer["not_covered"] == [{"line": "", "text": "Vermögenswirksame Leistungen: 480,00 €"}]


def test_the_year_comes_from_the_certificate(client: TestClient) -> None:
    pdf = sample.write_pdf(*sample.certificate(FULL | {"1": "01.01.2026 - 30.06.2026"}, 2026))
    answer = _post(client, pdf, 2025).json()
    assert answer["year"] == 2026
    assert _values(answer)["gross_wage"] == "51266.00"


def test_an_older_certificate_gives_no_amounts(client: TestClient) -> None:
    older = available_years()[0] - 1
    pdf = sample.write_pdf(*sample.certificate(FULL | {"1": f"01.01.{older} - 31.12.{older}"}, older))
    answer = _post(client, pdf).json()
    assert (answer["year"], answer["values"]) == (older, [])
    assert str(older) in answer["unread"][0]


@pytest.mark.parametrize("year", [2023, 2024])
def test_until_2024_reduced_pay_stands_beside_the_gross_wage(client: TestClient, year: int) -> None:
    values = FULL | {"1": f"01.01.{year} - 31.12.{year}", "10": "60.000 00", "11": "9.000 00", "12": "50 00"}
    values |= {"33": "3.000 00"} if year == 2023 else {}  # child benefit paid out by the employer
    answer = _read(client, values | {"13": "810 00", "14": "20 00", "19": "3.000 00", "28": "2.400 00"}, year)
    # 60,000 are more than the gross wage of 51,266 without being a contradiction.
    assert answer["unread"] == []
    read = _values(answer)
    assert read["gross_wage"] == "51266.00"
    assert read["reduced_wages"] == "60000.00"
    assert read["reduced_wage_tax"] == "9000.00"
    assert read["reduced_solidarity_withheld"] == "50.00"
    assert read["reduced_church_tax_withheld"] == "810.00"
    beside = {"14", "19", "28"} | ({"33"} if year == 2023 else set())
    assert {item["line"] for item in answer["not_covered"]} == beside


def test_contradicting_years_are_reported(client: TestClient) -> None:
    answer = _read(client, FULL | {"1": "01.01.2026 - 31.12.2026"})
    assert answer["year"] is None
    assert any("Jahr" in text for text in answer["unread"])


# -- other layouts ---------------------------------------------------------------------------------------


def _plain_layout(amounts: dict[str, str], number_first: bool = True) -> bytes:
    """One line per number over the whole width, as payroll programs without the form print it."""
    texts = [(40, 40, 14, "Ausdruck der elektronischen Lohnsteuerbescheinigung für 2025")]
    y = 80
    for number, label in sample.LINES:
        name = number.strip(".")
        long = _definition()["lines"].get(name, {}).get("long")
        text = f"{name[-1]}) {long}" if long else " ".join(label)
        if name in {"16a", "16b"}:
            number, text = "16.", text
        elif long:
            number = f"{name[:-1]}."
        if number_first:
            texts.append((40, y, 8, number))
            texts.append((70, y, 8, text))
        else:
            texts.append((40, y, 8, f"{number} {text}".strip()))
        if name in amounts:
            texts.append((555, y, -8, amounts[name]))
        y += 17
    texts += [(40, 790, 8, "Anschrift und Steuernummer des Arbeitgebers: Beispiel AG")]
    return sample.write_pdf(texts)


@pytest.mark.parametrize("number_first", [True, False])
@pytest.mark.parametrize("amount", ["51.266,00", "51 266,00", "51266,00", "51 266 00", "51.266,-- "])
def test_lines_over_the_whole_width(client: TestClient, amount: str, number_first: bool) -> None:
    amounts = {"3": amount.strip(), "4": "8.013,12", "22a": "4.767,74", "23a": "4.767,74", "25": "4.383,24"}
    answer = _post(client, _plain_layout(amounts, number_first)).json()
    assert _values(answer) == {
        "gross_wage": "51266.00",
        "wage_tax": "8013.12",
        "pension_employer": "4767.74",
        "pension_employee": "4767.74",
        "health_employee": "4383.24",
    }
    assert answer["employer"] == "Beispiel AG"


def _turned(pdf: bytes) -> bytes:
    """The same page lying on its side with a note to show it upright (as some scanners write it)."""
    text = pdf.replace(b"/MediaBox [0 0 595 842]", b"/MediaBox [0 0 842 595] /Rotate 90")
    start = text.index(b"stream\n0.5 w")
    return text[: start + 7] + b"0 1 -1 0 842 0 cm " + text[start + 7 :]


def test_a_turned_page_is_read_as_shown(client: TestClient) -> None:
    pdf = _turned(sample.write_pdf(*sample.certificate(FULL)))
    assert _values(_post(client, pdf).json())["gross_wage"] == "51266.00"


def test_values_typed_into_form_fields_are_read(client: TestClient) -> None:
    empty = {key: text for key, text in FULL.items() if key != "3"}
    pdf = sample.write_pdf(*sample.certificate(empty))
    look = b"BT /F1 9 Tf 2 3 Td (51.266,00) Tj ET"
    field = (
        b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (g) /V (51.266,00) /F 4 /P 4 0 R "
        b"/Rect [495 694 562 707] /AP << /N 7 0 R >> >>"
    )
    form = (
        b"<< /Type /XObject /Subtype /Form /BBox [0 0 67 13] /Resources << /Font << /F1 3 0 R >> >> "
        b"/Length %d >>\nstream\n%s\nendstream" % (len(look), look)
    )
    parts = pdf.split(b"endobj\n")[:-1]
    objects = [part.split(b" obj\n", 1)[1].removesuffix(b"\n") for part in parts]
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [6 0 R] >> >>"
    objects[3] = objects[3].replace(b"/Contents", b"/Annots [6 0 R] /Contents")
    answer = _post(client, sample.assemble([*objects, field, form])).json()
    assert _values(answer)["gross_wage"] == "51266.00"


# -- nothing is guessed ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "printed",
    ["51.266", "51266", "51.26 00", "51,266.00", "5l.266 00", "-51.266 00", "1 51.266 00", "051 20"],
)
def test_an_ambiguous_amount_is_reported_not_guessed(client: TestClient, printed: str) -> None:
    answer = _read(client, {"1": FULL["1"], "3": printed})
    assert "gross_wage" not in _values(answer)
    assert _unread_line(answer, "3")


def test_an_amount_between_two_lines_belongs_to_none(client: TestClient) -> None:
    texts, lines = sample.certificate({key: text for key, text in FULL.items() if key not in {"4", "5"}})
    texts += [(560, 168 - 14, -9, "8.013"), (569, 168 - 14, 9, "12")]
    answer = _post(client, sample.write_pdf(texts, lines)).json()
    assert {"wage_tax", "solidarity_withheld"}.isdisjoint(_values(answer))
    assert answer["unread"]


@pytest.mark.parametrize(
    ("changed", "lost"),
    [
        ({"23a": "4.767 84"}, {"pension_employer": "22a"}),
        ({"23a": "5.800 00"}, {"pension_employee": "23a"}),
        ({"4": "80.013 12"}, {"wage_tax": "4", "gross_wage": "3"}),
        ({"5": "8.100 00"}, {"solidarity_withheld": "5"}),
        ({"26": "12.303 80"}, {"care_employee": "26"}),
    ],
)
def test_contradicting_amounts_are_reported(
    client: TestClient, changed: dict[str, str], lost: dict[str, str]
) -> None:
    answer = _read(client, FULL | changed)
    assert set(lost).isdisjoint(_values(answer))
    assert any("passen nicht zusammen" in text for text in answer["unread"])


def test_a_higher_employer_share_is_possible(client: TestClient) -> None:
    # Lower wages (§ 20 Abs. 2a SGB IV) and workers in retirement age: the employer pays more.
    answer = _read(client, FULL | {"23a": "4.000 00"})
    assert _values(answer)["pension_employee"] == "4000.00"


def test_number_and_label_have_to_match(client: TestClient) -> None:
    texts, lines = sample.certificate(FULL)
    swapped = [(x, y, s, {"4.": "5.", "5.": "4."}.get(t, t) if x < 320 else t) for x, y, s, t in texts]
    answer = _post(client, sample.write_pdf(swapped, lines)).json()
    assert {"wage_tax", "solidarity_withheld"}.isdisjoint(_values(answer))
    assert _values(answer)["gross_wage"] == "51266.00"


@pytest.mark.parametrize(
    ("printed", "expected"),
    [("1", "1"), ("IV", "4"), ("4 / 0,987", "4f"), ("4/0.987", "4f"), ("7", None), ("4/0,000", None)],
)
def test_tax_class(client: TestClient, printed: str, expected: str | None) -> None:
    answer = _read(client, FULL, tax_class=printed)
    assert _values(answer).get("tax_class") == expected
    assert ("Steuerklasse/Faktor" in answer["unread"]) == (expected is None)


def test_a_second_certificate_in_the_file_is_reported(client: TestClient) -> None:
    pages = [sample.certificate(FULL), sample.certificate(FULL | {"3": "60.000 00"})]
    answer = _post(client, sample.write_pages(pages)).json()
    assert _values(answer)["gross_wage"] == "51266.00"
    assert any("mehrere Bescheinigungen" in text for text in answer["unread"])
    copy = _post(client, sample.write_pages([pages[0], pages[0]])).json()
    assert copy["unread"] == []


def test_a_cancelled_certificate_is_reported(client: TestClient) -> None:
    texts, lines = sample.certificate(FULL)
    texts += [(48, 240, 8.5, "Stornierung:"), (160, 240, 8.5, "15.02.2026")]
    answer = _post(client, sample.write_pdf(texts, lines)).json()
    assert any("storniert" in text for text in answer["unread"])


# -- refused files ---------------------------------------------------------------------------------------


def _refusal(response) -> str:
    assert response.status_code == 422
    return response.json()["detail"]


def test_another_document_is_no_certificate(client: TestClient) -> None:
    texts = [
        (40, 40 + 14 * i, 10, f"{i}. Position der Rechnung mit einem Betrag 1.234,56") for i in range(1, 30)
    ]
    assert _refusal(_post(client, sample.write_pdf(texts))) == "not_a_certificate"
    texts[0] = (40, 40, 10, "Hinweise zur Lohnsteuerbescheinigung 2025")
    assert _refusal(_post(client, sample.write_pdf(texts))) == "not_a_certificate"


def test_limits(client: TestClient) -> None:
    pdf = sample.write_pdf(*sample.certificate(FULL))
    assert _refusal(_post(client, pdf + b"\0" * documents.MAX_BYTES)) == "too_large"
    pages = [sample.certificate(FULL)] * (document_worker.MAX_PAGES + 1)
    assert _refusal(_post(client, sample.write_pages(pages))) == "too_large"


def test_a_picture_with_too_many_pixels_is_not_decoded(client: TestClient) -> None:
    buffer = io.BytesIO()
    Image.new("1", (10_000, 6_000)).save(buffer, "PNG")
    assert _refusal(_post(client, buffer.getvalue(), kind="image/png")) == "too_large"


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (b"", "application/pdf"),
        (b"%PDF-1.4\nnothing behind it", "application/pdf"),
        (b"PK\x03\x04", "application/pdf"),
        (b"\x89PNG\r\n\x1a\nbroken", "image/png"),
        (b"\xff\xd8\xffbroken", "image/jpeg"),
        (b"%PDF-1.4", "image/png"),
        (b"text", "text/plain"),
    ],
)
def test_broken_or_foreign_files(client: TestClient, data: bytes, kind: str) -> None:
    assert _refusal(_post(client, data, kind=kind)) == "unsupported_type"


def test_a_file_with_a_password_is_refused(client: TestClient) -> None:
    objects = [
        part.split(b" obj\n", 1)[1].removesuffix(b"\n")
        for part in sample.write_pdf(*sample.certificate(FULL)).split(b"endobj\n")[:-1]
    ]
    secret = b"<" + b"5a" * 32 + b">"
    lock = b"/Encrypt << /Filter /Standard /V 1 /R 2 /P -4 /O %s /U %s >> /ID [%s %s]"
    locked = sample.assemble(objects, lock % ((secret,) * 4))
    assert _refusal(_post(client, locked)) == "encrypted"


def test_a_file_that_takes_too_long_is_given_up(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "WORKER_SECONDS", 0)
    assert _refusal(_post(client, sample.write_pdf(*sample.certificate(FULL)))) == "too_slow"


def test_a_year_without_catalogue_is_refused(client: TestClient) -> None:
    assert _post(client, b"%PDF-", year=2019).status_code == 422


def test_nothing_of_the_file_is_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        _read(client, FULL)
    assert "51.266" not in caplog.text
    assert "Muster" not in caplog.text


# -- pictures --------------------------------------------------------------------------------------------


def _photo(kind: str = "JPEG") -> bytes:
    buffer = io.BytesIO()
    Image.new("L", (595, 842), 255).save(buffer, kind)
    return buffer.getvalue()


def _tsv(picture: bytes, values: dict[str, str], confidence: str = "95.5") -> str:
    """What tesseract would answer for a clean picture of the sample, in the size of `picture`."""
    width = int(picture.split(b" ", 2)[1])
    names = "level page_num block_num par_num line_num word_num left top width height conf text"
    rows = ["\t".join(names.split()), "\t".join(["1", *["0"] * 9, "-1", ""])]
    with PDFIUM:
        words, _ = document_worker.read_pdf(sample.write_pdf(*sample.certificate(values)))
    for _, *edges, text in words:
        x0, y0, x1, y1 = (edge * width // 5950 for edge in edges)
        box = (str(n) for n in (x0, y0, x1 - x0, y1 - y0))
        rows.append("\t".join(["5", *["1"] * 5, *box, confidence, text]))
    return "\n".join(rows) + "\n"


def test_a_photo_is_read_with_text_recognition(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "_run_ocr", lambda picture, _: _tsv(picture, FULL))
    answer = _post(client, _photo(), kind="image/jpeg").json()
    assert _values(answer)["gross_wage"] == "51266.00"
    assert _values(answer)["pension_employee"] == "4767.74"
    assert answer["employer"] == "Muster GmbH"
    assert answer["unread"] == []


def test_two_readings_of_a_photo_have_to_agree(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def misread(picture: bytes, segmentation: str) -> str:
        return _tsv(picture, FULL | ({"3": "57.266 00"} if segmentation == "11" else {}))

    monkeypatch.setattr(documents, "_run_ocr", misread)
    answer = _post(client, _photo("PNG"), kind="image/png").json()
    assert "gross_wage" not in _values(answer)
    assert _unread_line(answer, "3")
    assert _values(answer)["wage_tax"] == "8013.12"


def test_a_doubtful_line_few_people_have_is_only_counted_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def misread(picture: bytes, segmentation: str) -> str:
        return _tsv(picture, FULL | ({"21": "57,00"} if segmentation == "11" else {}))

    monkeypatch.setattr(documents, "_run_ocr", misread)
    answer = _post(client, _photo("PNG"), kind="image/png").json()
    assert (answer["unread"], answer["unseen"]) == ([], ["21"])
    assert "dhh_reimbursement" not in _values(answer)


def test_doubtful_words_of_a_photo_do_not_count(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "_run_ocr", lambda picture, _: _tsv(picture, FULL, "40"))
    answer = _post(client, _photo(), kind="image/jpeg").json()
    assert answer["values"] == []
    assert _unread_line(answer, "3")


def test_a_missing_line_of_a_photo_is_reported(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def without_line_25(picture: bytes, _: str) -> str:
        header, *rows = _tsv(picture, FULL).splitlines(keepends=True)
        lost = int(next(row for row in rows if row.endswith("\t25.\n")).split("\t")[7])
        return header + "".join(row for row in rows if abs(int(row.split("\t")[7]) - lost) > 12)

    monkeypatch.setattr(documents, "_run_ocr", without_line_25)
    answer = _post(client, _photo(), kind="image/jpeg").json()
    assert "health_employee" not in _values(answer)
    assert answer["unread"] == ["Nr. 25: Krankenversicherung"]
    assert answer["unseen"] == []


def test_a_missing_line_few_people_have_is_only_counted_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def without_line_17(picture: bytes, _: str) -> str:
        header, *rows = _tsv(picture, FULL).splitlines(keepends=True)
        lost = int(next(row for row in rows if row.endswith("\t17.\n")).split("\t")[7])
        return header + "".join(row for row in rows if abs(int(row.split("\t")[7]) - lost) > 12)

    monkeypatch.setattr(documents, "_run_ocr", without_line_17)
    answer = _post(client, _photo(), kind="image/jpeg").json()
    assert (answer["unread"], answer["unseen"]) == ([], ["17"])
    # Not everything was seen, so an empty box is no 0.
    unseen = {"commuting_tax_free_reimbursement", "commuting_flat_taxed_reimbursement"}
    assert not unseen & set(_values(answer))


def test_an_empty_usual_line_of_a_photo_is_mentioned(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = {key: text for key, text in FULL.items() if key != "26"}
    monkeypatch.setattr(documents, "_run_ocr", lambda picture, _: _tsv(picture, values))
    answer = _post(client, _photo(), kind="image/jpeg").json()
    assert answer["unread"] == ["Nr. 26: Pflegeversicherung, vielleicht leer"]


@pytest.mark.parametrize("found", [None, ""])
def test_a_picture_without_readable_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, found: str | None
) -> None:
    # None: tesseract is not installed or failed.
    monkeypatch.setattr(documents, "_run_ocr", lambda *_: found)
    assert _refusal(_post(client, _photo(), kind="image/jpeg")) == "no_text"


def test_a_scanned_pdf_goes_through_text_recognition(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def ocr(picture: bytes, _: str) -> str:
        calls.append(picture)
        return _tsv(picture, FULL)

    monkeypatch.setattr(documents, "_run_ocr", ocr)
    answer = _post(client, sample.write_pdf([], [(50, 50, 500, 50)])).json()
    assert len(calls) == 2
    assert _values(answer)["gross_wage"] == "51266.00"


def test_an_invisible_text_layer_is_not_trusted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "_run_ocr", lambda *_: None)
    pdf = sample.write_pdf(*sample.certificate(FULL)).replace(b"0.5 w", b"3 Tr ")
    assert _refusal(_post(client, pdf)) == "no_text"


def test_tesseract_gets_the_picture_by_stdin_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "tesseract"
    program.write_text(
        '#!/bin/sh\nif [ "$1" = --list-langs ]; then echo deu; exit; fi\necho "$@"\n/usr/bin/wc -c\n',
        encoding="utf-8",
    )
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(tmp_path))
    output = documents._run_ocr(b"P5 1 1 255\nx", "3")
    assert output is not None
    assert output.split() == ["stdin", "stdout", "-l", "deu", "--psm", "3", "tsv", "12"]
    monkeypatch.setenv("PATH", "/nonexistent")
    assert documents._run_ocr(b"P5 1 1 255\nx", "3") is None


def test_a_slanted_picture_is_levelled_and_loses_its_rules() -> None:
    texts, lines = sample.certificate(FULL)
    import pypdfium2 as pdfium

    page = pdfium.PdfDocument(sample.write_pdf(texts, lines))[0]
    slanted = page.render(scale=2, grayscale=True).to_pil().rotate(1, fillcolor=255)
    top, bottom = document_worker._slope(slanted)
    # One degree over the width of the page, rising to the right.
    expected = -slanted.width * 17 // 1000
    assert abs(top - expected) <= 4
    assert abs(bottom - expected) <= 4


def test_digits_above_each_other_are_no_rule() -> None:
    picture = Image.new("L", (400, 400), 255)
    for y in range(10, 400, 46):
        picture.paste(0, (100, y, 104, y + 30))
    picture.paste(0, (300, 0, 303, 400))
    cleaned = document_worker._without_rules(picture)
    assert cleaned.getpixel((101, 25)) < 50
    assert cleaned.getpixel((301, 200)) > 200


def test_the_sample_script_writes_a_readable_file(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out.pdf"
    monkeypatch.setattr("sys.argv", ["sample-certificate.py", str(out), "--year", "2026"])
    sample.main()
    answer = _post(client, out.read_bytes(), 2026).json()
    assert answer["year"] == 2026
    assert answer["unread"] == []
    assert len(answer["values"]) == 11


def test_crowded_pages_are_given_up_quickly() -> None:
    catalogue = load_catalogue(2025)
    glued = [Word(0, 0, 10 * n, 500, 10 * n + 8, "3.a)" + "a)" * 40) for n in range(300)]
    assert max(len(_split(word)) for word in glued) == 3
    places = [(20 * (n % 60), 10 * (n // 60)) for n in range(3_000)]
    crowd = [Word(0, x, y, x + 15, y + 8, "Lohn") for x, y in places]
    started = time.process_time()
    assert read_certificate(catalogue, [glued]) is None
    assert read_certificate(catalogue, [crowd]) is None
    assert read_certificate(catalogue, [crowd[:1_200]]) is None
    assert time.process_time() - started < 20


def test_an_endless_word_is_refused(client: TestClient) -> None:
    page = [(20, 20 + 3 * n, 2, "3.a)" * 60) for n in range(40)]
    assert _refusal(_post(client, sample.write_pdf(page))) == "not_a_certificate"
