"""The PDF "Meine Steuererklärung": every line of the official forms, big, to print and tick.

Typst sets the page (no browser, no network). It gets the values as data, never as markup, and prints them
exactly as `forms.build_forms` gives them; nothing is calculated here.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from functools import cache
from importlib.resources import as_file, files
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import typst

from opensteuer_app.disclaimer import disclaimer_text

__all__ = ["render_guide"]


@cache
def _fonts() -> typst.Fonts:
    # Imported on first use: the browser loads this large library only for the PDF (browser.py).
    import typst

    with as_file(files("opensteuer_app").joinpath("filing_guide")) as folder:
        return typst.Fonts(include_system_fonts=False, font_paths=[str(folder)])


def _money(amount: str, *, minus: bool = False) -> str:
    value = Decimal(amount)
    text = f"{abs(value):,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return f"{'\N{MINUS SIGN}' if minus or value < 0 else ''}{text} €"


def _day(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d.%m.%Y}"


def _deadline(texts: Mapping[str, Any], iso: str, must: bool) -> str:
    when = "deadline_over" if date.fromisoformat(iso) < date.today() else "deadline"
    text: str = texts[when if must else f"{when}_if"]
    return text.format(date=_day(iso))


def _line(texts: Mapping[str, Any], line: Mapping[str, Any]) -> dict[str, Any]:
    place = [
        line["person"],
        texts["kz"].format(kz=line["kz"]) if line["kz"] else None,
        texts["edata"] if line["edata"] else None,
    ]
    more = [" · ".join(part for part in place if part), line["note"]]
    problem = line["problem"]
    if problem is not None:
        missing = problem["kind"] == "missing"
        more.append(texts["missing_answer"].format(text=problem["text"]) if missing else problem["text"])
    return {
        "line": line["line"] or "",
        "label": line["label"],
        "value": line["value"],
        "more": [part for part in more if part],
    }


def _steps(texts: Mapping[str, Any], route: str, year: int, both: bool, attachments: bool) -> list[str]:
    signature = texts["signature_both" if both else "signature_one"]
    return [
        step.format(year=year, signature=signature, attachments=texts["attachments"])
        for step in texts[f"steps_{route}"]
        if attachments or step != "{attachments}"
    ]


def _documents(documents: Sequence[Mapping[str, Any]], action: str) -> list[dict[str, Any]]:
    return [
        {"label": item["label"], "more": [part for part in (item["when"], item["citation"]) if part]}
        for item in documents
        if item["action"] == action
    ]


def render_guide(
    *,
    texts: Mapping[str, Any],
    year: int,
    people: Sequence[str],
    route: str,
    balance: str | None,
    deadline: Mapping[str, str] | None,
    must: bool,
    forms: Sequence[Mapping[str, Any]],
    documents: Sequence[Mapping[str, Any]],
    steps: Sequence[Mapping[str, Any]],
    labels: Mapping[str, str | None],
) -> bytes:
    """`forms`, `documents` and `steps` are the views of the API; a missing `balance` prints no amount."""
    import typst

    total = None if balance is None else Decimal(balance)
    if total is None:
        result, amount = texts["no_result"], None
    elif total == 0:
        result, amount = texts["even"], None
    else:
        result, amount = texts["refund" if total < 0 else "payment"], _money(str(abs(total)))
    pages = []
    for index, form in enumerate(forms, 1):
        count = len(form["lines"])
        pages.append(
            {
                "title": ", ".join(part for part in (form["name"], form["instance"]) if part),
                "position": texts["form_position"].format(index=index, count=len(forms)),
                "count": texts["lines_one"] if count == 1 else texts["lines"].format(count=count),
                "lines": [_line(texts, line) for line in form["lines"]],
                "edata": any(line["edata"] for line in form["lines"]),
                # Name, tax number and account stand on the main form; the app never asks for them.
                "own": texts["own"] if form["id"].startswith("est1") else [],
            }
        )
    blocks = []
    for block, title in texts["blocks"].items():
        rows = [
            {
                "label": ", ".join(
                    part for part in (step["label"], labels.get(step["entity"] or "")) if part
                ),
                "amount": _money(step["amount"], minus=step["op"] == "subtract"),
                "total": step["op"] == "equals",
            }
            for step in steps
            if step["block"] == block
        ]
        if block == "balance" and rows and amount is not None:
            # The sign of the last line says little; the words of the cover do.
            rows[-1].update(label=result, amount=amount)
        if rows:
            blocks.append({"title": title, "rows": rows})
    send = _documents(documents, "send")
    data = {
        "texts": texts,
        "disclaimer": disclaimer_text(),
        "title": texts["title"].format(year=year),
        "author": " und ".join(name for name in people if name),
        "result_label": result,
        "amount": amount,
        "deadline": None if deadline is None else _deadline(texts, deadline["mandatory"], must),
        "steps": _steps(texts, route, year, len(people) > 1, bool(send)),
        "forms": pages,
        "send": send,
        "keep": _documents(documents, "keep"),
        "blocks": blocks,
    }
    source = files("opensteuer_app").joinpath("filing_guide", "guide.typ").read_bytes()
    return typst.compile(
        source,
        font_paths=_fonts(),
        sys_inputs={"data": json.dumps(data, ensure_ascii=False)},
        pdf_standards=["ua-1"],
    )
