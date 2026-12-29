"""Every refusal of the engine has a German text, and no text is left over."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import steuerkern
from opensteuer_app.catalogue import available_years, load_catalogue
from opensteuer_app.refusals import load_refusal_texts, refusal_view, refusal_views
from steuerkern.engine import Refusal

ENGINE = Path(steuerkern.__file__).resolve().parent
_ID = re.compile(r"^(sid|tid|cid|n|child_id|spouse|taxpayer_id)$|\.(id|entity_id|taxpayer_id|number)$|\[0\]$")


def _calls() -> list[tuple[str, ast.Call]]:
    calls = []
    for path in sorted(ENGINE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", None))
                if name in ("unsupported", "NotSupported"):
                    calls.append((f"{path.name}:{node.lineno}", node))
    return calls


def _codes() -> set[str]:
    codes = set()
    for place, call in _calls():
        code = call.args[0]
        if isinstance(code, ast.Name) and place.startswith("engine.py"):
            continue  # `Calc.unsupported` passes the code of its caller on
        assert isinstance(code, ast.Constant) and isinstance(code.value, str), f"{place}: code is no literal"
        codes.add(code.value)
    return codes


def test_every_code_has_a_text_and_no_text_is_unused() -> None:
    codes = _codes()
    assert len(codes) > 100
    assert codes == set(load_refusal_texts().refusals)


def _sample_key(fact: ast.expr) -> str | None:
    """`f"src.{sid}.eur_asset_{n}_kind"` as `src.1.eur_asset_1_kind`; None if a variable is no id."""
    if isinstance(fact, ast.Constant):
        return str(fact.value)
    if not isinstance(fact, ast.JoinedStr):
        return None
    parts = []
    for part in fact.values:
        if isinstance(part, ast.Constant):
            parts.append(str(part.value))
        elif isinstance(part, ast.FormattedValue) and _ID.search(ast.unparse(part.value)):
            parts.append("1")
        else:
            return None
    return "".join(parts)


def test_every_literal_fact_key_has_a_question() -> None:
    checked = 0
    for place, call in _calls():
        key = _sample_key(call.args[2]) if len(call.args) > 2 else None
        if key is None:
            continue
        checked += 1
        # Some questions exist in one year only.
        assert any(load_catalogue(year).match(key) for year in available_years()), f"{place}: {key}"
    assert checked > 150


def test_texts_are_short_plain_german() -> None:
    texts = load_refusal_texts()
    for code, text in {**texts.refusals, "fallback": texts.fallback}.items():
        assert len(text.title) <= 75, code
        assert len(text.text) <= 260 and len(text.action) <= 200, code
        for part in (text.text, text.action):
            assert part.endswith("."), code
        shown = f"{text.title} {text.text} {text.action}"
        assert not re.search(r"§|!|EStG|\bnot\b|\bthe\b", shown), code


def test_unknown_code_falls_back_to_neutral_german() -> None:
    view = refusal_view(load_catalogue(2026), Refusal("no_such_code", "English detail", "hh.nope", "s1"))
    assert view["title"] == load_refusal_texts().fallback.title
    assert view["key"] is None
    assert "English" not in str(view)


def test_the_same_refusal_appears_once() -> None:
    refusals = [Refusal("holdings", "one"), Refusal("holdings", "two")]
    assert len(refusal_views(load_catalogue(2026), refusals)) == 1
