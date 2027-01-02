""" "Einfach erklärt": tax words and result lines in plain words, with the amounts of the year.

The texts stand in `catalogue/de/explanations.yaml` (docs/app/e6a-explanations.md). No amount of the law is
written there: a placeholder names the rule value or the sum of an example, and is filled in here. The engine
and the tariff calculate the pictures (`figures`) and the invented people behind them.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from steuerkern.engine import Engine, Status
from steuerkern.geld import Euro, geteilt_durch, kaufmaennisch_euro
from steuerkern.model import Assessment, Fact, IncomeSource, Taxpayer
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr
from steuerkern.tarif import einkommensteuer_splitting, einkommensteuer_tarif
from steuerkern.yaml_loader import load_file

from opensteuer_app import service
from opensteuer_app.overview import filing_deadline
from opensteuer_app.rule_data import current, per_data_set

__all__ = [
    "Term",
    "amount_text",
    "create_router",
    "explanations_of",
    "filled",
    "raw_terms",
    "references_of",
    "value_of",
]

_PLACEHOLDER = re.compile(r"\{(?:param:(?P<value>[^{}|]+)|=(?P<sum>[^{}|]+))(?:\|(?P<unit>[€%]))?\}")
_REFERENCE = re.compile(r"[a-z][a-z-]*(?:\.[A-Za-z0-9_]+)+")
_WHOLE_PERCENT = kaufmaennisch_euro("shown as a full percentage, only to compare")
# The figures move in these steps.
_INCOMES = range(10_000, 100_001, 2_000)
_SPENDINGS = range(0, 2_501, 50)
_HUNDRED = Euro(100)
_TENTH = Decimal("0.1")
_ABOUT = kaufmaennisch_euro("shown as about so many euros")
_NOTHING = Euro(0)


class Term(BaseModel):
    """One explanation as it is written, before the amounts are filled in."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    term: str
    plain: str
    what: str
    example: str
    you: str
    law: str
    also: str = ""
    words: tuple[str, ...] | None = None
    nodes: tuple[str, ...] = ()
    asks: tuple[str, ...] = ()
    figure: Literal["steps", "hundred", "flat"] | None = None


@per_data_set
def _file() -> dict[str, Any]:
    data: dict[str, Any] = load_file(current().catalogue.joinpath("de", "explanations.yaml"))
    return data


@per_data_set
def raw_terms() -> dict[str, Term]:
    return {name: Term(**text) for name, text in _file()["terms"].items()}


def references_of(text: str) -> set[str]:
    """Every rule value a text uses."""
    found: set[str] = set()
    for match in _PLACEHOLDER.finditer(text):
        found |= set(_REFERENCE.findall(match["value"] or match["sum"]))
    return found


# -- invented people -----------------------------------------------------------------------------------------


@per_data_set
def _case(year: int, name: str) -> dict[str, Decimal]:
    """The lines of the calculation for one invented employee, single, without children and church."""
    facts: dict[str, object] = {
        "tp.a.birth_date": "1990-01-01",
        "tp.a.church_member": False,
        "tp.a.health_cost_support": True,
        "src.s.tax_class": "1",
        "src.s.wage_tax": "0",
        "src.s.solidarity_withheld": "0",
        "src.s.health_sick_pay": True,
        "src.s.employer_subsidy": False,
    }
    for key, value in _file()["cases"][name].items():
        facts[f"{'tp.a' if key.startswith('benefit_') else 'src.s'}.{key}"] = value
        if key == "pension_employee":
            facts["src.s.pension_employer"] = value
    engine = Engine(
        Assessment(
            year=year,
            filing="single",
            taxpayers=(Taxpayer(id="a"),),
            sources=(IncomeSource(id="s", taxpayer_id="a", kind="employment"),),
            facts=tuple(Fact(key=key, value=value, origin="user") for key, value in facts.items()),
        ),
        trace=False,
    )
    lines = {}
    for node, entity in (
        ("wages", "a"),
        ("work_expenses", "a"),
        ("special_expenses", None),
        ("taxable_income", None),
        ("tariff_tax", None),
    ):
        result = engine.value(node, entity)
        if result.status > Status.PLACEHOLDER or not isinstance(result.value, Euro):
            raise ValueError(f"The example {name} of {year} has no {node}")
        lines[node] = result.value.betrag
    return lines


# -- placeholders --------------------------------------------------------------------------------------------


def _tariff(year: int, name: str) -> tuple[Decimal, str]:
    rules = lade_regeljahr(year)
    surcharge = rules.solidaritaetszuschlag
    basic = rules.einkommensteuer.zonen[0].bis
    assert basic is not None
    return {
        "basic": (basic, "EUR"),
        "soli_limit": (surcharge.freigrenze, "EUR"),
        "soli_limit_joint": (surcharge.freigrenze_zusammen, "EUR"),
        "soli_rate": (surcharge.satz_prozent, "percent"),
    }[name]


def value_of(year: int, reference: str) -> tuple[Any, str]:
    """A rule value and its unit; a row of a table keeps the unit `table`."""
    file, name, *rows = reference.split(".")
    if file == "tariff":
        return _tariff(year, name)
    if file == "case":
        return _case(year, name)[rows[0]], "EUR"
    parameter = load_parameters(year).get(f"{file}.{name}")
    if not parameter.checked:
        raise ValueError(f"{reference} was not checked against the law")
    value: Any = parameter.value
    for row in rows:
        value = value[int(row)] if isinstance(value, Sequence) else value[row]
    return value, parameter.unit


def _number(year: int, reference: str) -> Decimal:
    value, unit = value_of(year, reference)
    if isinstance(value, Mapping) and set(value) == {"numerator", "denominator"}:
        return geteilt_durch(Decimal(value["numerator"]), Decimal(value["denominator"]))
    number = Decimal(value)
    return geteilt_durch(number, 100) if unit == "percent" else number


def _calculate(year: int, formula: str) -> Decimal:
    names: list[str] = []

    def named(found: re.Match[str]) -> str:
        names.append(found[0])
        return f"_{len(names) - 1}"

    tree = ast.parse(_REFERENCE.sub(named, formula).strip(), mode="eval")
    rules = lade_regeljahr(year)
    functions = {"tax": einkommensteuer_tarif, "split": einkommensteuer_splitting}

    def walk(node: ast.expr) -> Decimal:
        match node:
            case ast.Constant(value=int(value)):
                return Decimal(value)
            case ast.Name(id=name) if name.startswith("_"):
                return _number(year, names[int(name[1:])])
            case ast.BinOp(left=left, op=ast.Add(), right=right):
                return walk(left) + walk(right)
            case ast.BinOp(left=left, op=ast.Sub(), right=right):
                return walk(left) - walk(right)
            case ast.BinOp(left=left, op=ast.Mult(), right=right):
                return walk(left) * walk(right)
            case ast.BinOp(left=left, op=ast.Div(), right=right):
                return geteilt_durch(walk(left), walk(right))
            case ast.Call(func=ast.Name(id=name), args=[argument]) if name in functions:
                return functions[name](Euro(walk(argument)), rules).betrag
        raise ValueError(f"Cannot calculate {formula}")

    return walk(tree.body)


def amount_text(value: Decimal) -> str:
    text = f"{value:,.0f}" if value == value.to_integral_value() else f"{value:,.2f}"
    return text.replace(",", " ").replace(".", ",").replace(" ", ".") + "\u00a0€"


def _plain_number(value: Decimal) -> str:
    return f"{value.normalize():f}".replace(".", ",")


def filled(year: int, text: str) -> str:
    def fill(found: re.Match[str]) -> str:
        unit = found["unit"]
        if found["sum"]:
            number = _calculate(year, found["sum"])
            if number < 0:
                raise ValueError(f"The example comes to less than nothing in {year}: {found[0]}")
            if unit == "%":
                percent = _WHOLE_PERCENT.anwenden(number)
                return f"{percent}\u00a0%"
            return amount_text(Euro(number).betrag)
        value, own = value_of(year, found["value"])
        if isinstance(value, Mapping) and set(value) == {"numerator", "denominator"}:
            percent, rest = divmod(100 * int(value["numerator"]), int(value["denominator"]))
            return f"{value['numerator']}/{value['denominator']}" if rest else f"{percent}\u00a0%"
        if not isinstance(value, Decimal) or (own == "table") != (unit is not None):
            raise ValueError(f"A row of a table, and only that, needs its unit: {found[0]}")
        if unit == "€" or own == "EUR":
            return amount_text(value)
        return _plain_number(value) + ("\u00a0%" if unit == "%" or own == "percent" else "")

    done = _PLACEHOLDER.sub(fill, text).replace("{year}", str(year))
    if "deadline}" in done:
        days = filing_deadline(year)
        if days is None:
            raise ValueError(f"No deadline for {year}")
        for name, key in (("{deadline}", "mandatory"), ("{voluntary_deadline}", "voluntary")):
            done = done.replace(name, ".".join(reversed(days[key].split("-"))))
    if "{" in done or "}" in done:
        raise ValueError(f"Unknown placeholder in: {done}")
    return done


# -- figures -------------------------------------------------------------------------------------------------


def _figures(year: int) -> dict[str, Any]:
    rules = lade_regeljahr(year)
    basic = Euro(_tariff(year, "basic")[0])
    flat = Euro(load_parameters(year).get("employment.employee_lump_sum").value)  # type: ignore[arg-type]

    def tax(income: int) -> Euro:
        return einkommensteuer_tarif(Euro(income), rules)

    def back(income: int) -> Euro:
        """Of 100 euros, taken from 1,000: the tax is cut to full euros, so 100 alone would jump about."""
        return (tax(income) - tax(income - 1_000)).mal(_TENTH, _ABOUT)

    return {
        # From the wage to the tax, for three invented people.
        "steps": {
            "basic": str(basic.betrag),
            "cases": [
                {node: str(value) for node, value in _case(year, name).items()}
                for name in ("low", "middle", "high")
            ],
        },
        # What 100 euros of expenses take off the tax, by taxable income, in about full euros.
        "hundred": [
            {
                "income": str(Euro(income).betrag),
                "back": str(back(income).betrag),
                "rest": str((_HUNDRED - back(income)).betrag),
            }
            for income in _INCOMES
        ],
        # What expenses for the job add to the flat amount that counts anyway.
        "flat": {
            "amount": str(flat.betrag),
            "points": [
                {
                    "spent": str(Euro(spent).betrag),
                    "extra": str(max(Euro(spent) - flat, _NOTHING).betrag),
                    "missing": str(max(flat - Euro(spent), _NOTHING).betrag),
                }
                for spent in _SPENDINGS
            ],
        },
    }


@per_data_set
def explanations_of(year: int) -> dict[str, Any]:
    """All explanations and figures of a year, ready to show."""
    terms = [
        {
            "id": name,
            "term": raw.term,
            "plain": raw.plain,
            "also": raw.also,
            "words": list(raw.words if raw.words is not None else (raw.term,)),
            "what": filled(year, raw.what),
            "example": filled(year, raw.example),
            "you": filled(year, raw.you),
            "law": raw.law,
            "nodes": list(raw.nodes),
            "asks": list(raw.asks),
            "figure": raw.figure,
        }
        for name, raw in raw_terms().items()
    ]
    return {"year": year, "terms": terms, "figures": _figures(year)}


def create_router() -> APIRouter:
    router = APIRouter()

    @router.get("/explanations/{year}")
    def explanations(year: int) -> dict[str, Any]:
        service.catalogue_of(year)
        return explanations_of(year)

    return router
