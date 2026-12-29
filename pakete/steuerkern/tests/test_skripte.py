"""Die Prüfskripte müssen Verstöße tatsächlich melden."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

SKRIPTE = Path(__file__).resolve().parents[3] / "scripts"


def _lade(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SKRIPTE / f"{name}.py")
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_geldpruefung_meldet_float_round_und_decimal_aus_float() -> None:
    geld = _lade("pruefe-geld")
    quelle = "\n".join(
        [
            "from decimal import Decimal",
            "a = 0.5 * 3",
            "b = float('1')",
            "c = round(a)",
            "d = Decimal(0.1)",
            "e = Decimal(float(2))",
            "f = Decimal('0.1') + 1",
        ]
    )
    funde = geld.pruefe_quelle(quelle, "x.py")
    zeilen = {int(f.split(":")[1]) for f in funde}
    assert {2, 3, 4, 5, 6} <= zeilen
    assert 7 not in zeilen


def test_geldpruefung_akzeptiert_sauberen_code() -> None:
    geld = _lade("pruefe-geld")
    assert geld.pruefe_quelle("from decimal import Decimal\nx = Decimal('0.1') * 3\n", "x.py") == []


def test_platzhalterpruefung_meldet_leere_testkoerper() -> None:
    platzhalter = _lade("pruefe-platzhalter")
    quelle = "\n".join(
        [
            "def test_a():",
            "    pass",
            "def test_b():",
            '    """Nur Doku."""',
            "def test_c():",
            "    ...",
            "def test_d():",
            "    assert 1 == 1",
            "def test_e():",
            "    return",
            "def test_f():",
            "    return None",
        ]
    )
    funde = platzhalter.leere_testkoerper(quelle, "t.py")
    assert [f.split(":")[1] for f in funde] == ["1", "3", "5", "9", "11"]


def test_platzhalterpruefung_erkennt_markierungen() -> None:
    platzhalter = _lade("pruefe-platzhalter")
    zeilen = [
        "# TO" + "DO später",
        "# to" + "do: später",
        "x = 1  # FIX" + "ME",
        "# fix" + "me",
        "# x" + "xx",
        "pytest." + "skip('x')",
        "pytest." + "importor" + "skip('x')",
        "@unittest." + "skip('x')",
        "raise NotImple" + "mentedError",
        "ok = 1",
        "def todos_fertig(): pass",
    ]
    treffer = [any(m.search(z) for m, _ in platzhalter.MUSTER) for z in zeilen]
    assert treffer == [True] * 9 + [False, False]


def test_geldpruefung_meldet_division_import_und_json(tmp_path: Path) -> None:
    geld = _lade("pruefe-geld")
    quelle = "\n".join(
        [
            "import math",
            "import fractions",
            "from fractions import Fraction",
            "import json",
            "a = 1 / 2",
            "b = 3",
            "b /= 2",
            "c = json.loads('{}')",
            "d = json.load(open('x'))",
            "from decimal import Decimal",
            "e = json.loads('{}', parse_float=Decimal)",
            "f = 7 // 2",
        ]
    )
    datei = tmp_path / "pakete" / "x" / "src" / "x" / "modul.py"
    datei.parent.mkdir(parents=True)
    datei.write_text(quelle, encoding="utf-8")
    funde = geld.pruefe_quelle(datei.read_text(encoding="utf-8"), "pakete/x/src/x/modul.py")
    zeilen = sorted(int(f.split(":")[1]) for f in funde)
    assert zeilen == [1, 2, 3, 5, 7, 8, 9]


def test_geldpruefung_erlaubt_division_nur_in_geld_py() -> None:
    geld = _lade("pruefe-geld")
    quelle = "x = 1 / 2\n"
    assert geld.pruefe_quelle(quelle, "pakete/steuerkern/src/steuerkern/geld.py") == []
    assert geld.pruefe_quelle(quelle, "pakete/steuerkern/src/steuerkern/tarif.py") != []
