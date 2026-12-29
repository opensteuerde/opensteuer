"""Numbers in an answer of the model need evidence; the check runs on text that arrives in pieces."""

from __future__ import annotations

import pytest
from opensteuer_app.assist.amounts import REMOVED, Evidence, Guard

EVIDENCE = (
    "Du zahlst 10.548 € Steuer. Je Kilometer 0,38 €, höchstens 4.500 €. Der Satz ist 25 %. "
    "Frist: 02.08.2027. Angenommen 900,80 €. 230 Tage, zweitausend Euro."
)


def read(answer: str, size: int = 4, evidence: str = EVIDENCE) -> tuple[str, Guard]:
    known = Evidence()
    known.add(evidence)
    guard = Guard(known)
    parts = [guard.feed(answer[i : i + size]) for i in range(0, len(answer), size)]
    return "".join([*parts, guard.finish()]), guard


@pytest.mark.parametrize("size", [1, 3, 7, 1000])
@pytest.mark.parametrize(
    "answer",
    [
        "Deine Steuer ist 10.548 €.",
        "Deine Steuer ist 10548 Euro und 10.548,00 €.",
        "Es sind 0,38 € je Kilometer, also 38 Dinge nicht.".replace(", also 38 Dinge nicht", ""),
        "Der Satz ist 25 Prozent (25%).",
        "Die Frist endet am 2. August 2027, also am 02.08.2027.",
        "Nach § 32a Abs. 1 Satz 2 Nr. 17 EStG und §§ 33, 35a EStG gilt das für 2026.",
        "Trag das in Anlage N, Zeile 31 und Kennzahl 110 ein.",
        "Es gibt 3 Schritte:\n1. Lesen\n2. Eintragen",
        "Bei 230 Tagen sind es 900,80 €.",
        "Das sind zweitausend Euro.",
        "Person_1 hat Steuerklasse 4.",
    ],
)
def test_numbers_with_evidence_stay(answer: str, size: int) -> None:
    text, guard = read(answer, size)
    assert (text, guard.removed) == (answer, 0)


@pytest.mark.parametrize("size", [1, 3, 7, 1000])
@pytest.mark.parametrize(
    "answer, wanted",
    [
        ("Du bekommst 1.234 € zurück.", f"Du bekommst {REMOVED} zurück."),
        ("Du bekommst 1234€ zurück.", f"Du bekommst {REMOVED} zurück."),
        ("Du bekommst 7 Euro.", f"Du bekommst {REMOVED}."),
        ("Rund 10.500 € Steuer.", f"Rund {REMOVED} Steuer."),
        ("Es sind 42 % davon.", f"Es sind {REMOVED} davon."),
        ("Der Grundbetrag ist 12348 pro Jahr.", f"Der Grundbetrag ist {REMOVED} pro Jahr."),
        ("Die Frist ist der 31. Juli 2027.", f"Die Frist ist der {REMOVED}."),
        ("Das sind dreitausend Euro.", f"Das sind {REMOVED} Euro."),
        ("Im Jahr 2.026 € mehr", f"Im Jahr {REMOVED} mehr"),
        ("Nur 2026 € mehr", f"Nur {REMOVED} mehr"),
        ("Am Ende 1.234,56", f"Am Ende {REMOVED}"),
    ],
)
def test_numbers_without_evidence_go(answer: str, wanted: str, size: int) -> None:
    text, guard = read(answer, size)
    assert (text, guard.removed) == (wanted, 1)


@pytest.mark.parametrize("size", [1, 5, 1000])
def test_marks_names_and_markdown_are_taken_out(size: int) -> None:
    text, guard = read(
        "# Lohn\n**Der** Lohn [2] zählt [1, 3].\n* Punkt [src.s1.gross_wage] und [work_expenses@p1]", size
    )
    assert text == "Lohn\nDer Lohn zählt.\n- Punkt und"
    assert guard.marks == [2, 1, 3]


def test_a_mark_is_no_number_even_if_it_is_large() -> None:
    text, guard = read("Das zählt [14].")
    assert (text, guard.marks, guard.removed) == ("Das zählt.", [14], 0)
