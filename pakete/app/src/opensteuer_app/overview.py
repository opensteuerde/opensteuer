"""Read model of the dashboard: the chain from income to refund, the origin of every amount, amounts per
section and the deadline.

Every amount is an engine value or an exact `Euro` sum or difference of engine values, so the chain adds up
to the cent. The engine keeps its own rounding; where a step rounds or is cut at zero, the difference
is shown as its own line.

`origins` is the derivation as a graph: an amount names its parts, a part is another amount or an answer.
Parts carry a sign only where they really add up to the amount; otherwise they are named without one.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from steuerkern.engine import Engine, Ref, Status
from steuerkern.geld import Euro
from steuerkern.parameters import ParameterMissing, load_parameters

from opensteuer_app.catalogue import Catalogue
from opensteuer_app.filing_duty import UNKNOWN, duty

ZERO = Euro("0")
ROUNDING = "Rundung auf volle Euro"
FLOOR = "Untergrenze 0 €"
OTHER = "Weitere Posten"  # a line the chain does not know yet; never hide it behind the floor

# Inputs a node reads only as a limit or for a comparison; they are not part of the amount.
_LIMITS = {
    "work_expenses": {"wages"},
    "donations_deduction": {"total_income", "loss_deduction", "pension_provisions", "other_provisions"},
    "household_reduction": {
        "tariff_tax",
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
    },
    "energy_reduction": {
        "tariff_tax",
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
        "household_reduction",
    },
    "inheritance_tax_relief": {
        "tariff_tax",
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
        "household_reduction",
        "energy_reduction",
        "sum_of_income",
    },
    "farm_allowance": {"sum_of_income"},
}

# What is set against the tax of the year, in the order of the calculation.
_CREDITS = (
    "withheld_income_tax",
    "withheld_solidarity",
    "withheld_church_tax",
    "prepaid_income_tax",
    "prepaid_solidarity",
    "prepaid_church_tax",
    "mobility_premium",
)

# Inputs that lower the amount of a node. The signs are only shown after they have been checked against it.
_MINUS = {
    "balance": set(_CREDITS),
    "sum_of_income": {"foreign_tax_deduction"},
    "assessed_income_tax": {
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
        "household_reduction",
        "energy_reduction",
        "inheritance_tax_relief",
    },
    "taxable_income": {"child_allowances", "hardship_relief"},
    "income": {
        "loss_deduction",
        "special_expenses",
        "extraordinary_burdens",
        "monument_deduction",
        "riester_deduction",
    },
    "total_income": {"old_age_relief", "single_parent_relief", "farm_allowance"},
    "employment_income": {"work_expenses"},
}

# Legal values worth showing beside an amount. A value with a fact is shown only if that fact was answered.
_RULES: dict[str, tuple[tuple[str, str, str | None], ...]] = {
    "work_expenses": (("employment.employee_lump_sum", "Mindestens angesetzt (Pauschbetrag)", None),),
    "commuting_allowance": (
        ("employment.commuting_allowance_tiers", "Je Kilometer und Arbeitstag", "commuting_km"),
        (
            "employment.commuting_allowance_cap",
            "Höchstbetrag ohne eigenes Auto",
            "public_transport_costs",
        ),
    ),
    "home_office_allowance": (
        ("employment.home_office_daily_rate", "Je Tag", "home_office_days"),
        ("employment.home_office_max_days", "Höchstens Tage im Jahr", "home_office_days"),
    ),
    "pension_provisions": (("provisions.pension_contributions_max", "Höchstbetrag", None),),
    "basic_health_provisions": (
        (
            "provisions.health_insurance_sick_pay_reduction",
            "Kürzung der Krankenversicherung wegen Krankengeld",
            "health_sick_pay",
        ),
    ),
    "donations_deduction": (
        ("special-expenses.donations_cap_rate", "Höchstens vom Gesamtbetrag der Einkünfte", "hh.donations"),
    ),
    "household_reduction": (
        ("reductions.household_reduction_rate", "Anteil der Kosten, der die Steuer senkt", None),
        ("reductions.craftsmen_cap", "Höchstens für Handwerker", "craftsmen_labour"),
        ("reductions.household_services_cap", "Höchstens für Dienstleistungen", "household_services"),
        ("reductions.household_minijob_cap", "Höchstens für Minijobs im Haushalt", "household_minijob"),
    ),
    "childcare_expenses": (("special-expenses.childcare_cap_per_child", "Höchstens je Kind", None),),
    "single_parent_relief": (("children.single_parent_relief", "Entlastungsbetrag mit einem Kind", None),),
}


def _id(node: str, entity: str | None) -> str:
    return f"{node}@{entity}" if entity else node


class _Reader:
    def __init__(self, engine: Engine, catalogue: Catalogue, statute: Any) -> None:
        self.engine = engine
        self.catalogue = catalogue
        self.statute = statute
        self.origins: dict[str, dict[str, Any]] = {}

    def amount(self, node: str, entity: str | None = None) -> Euro | None:
        result = self.engine.value(node, entity)
        if result.status > Status.PLACEHOLDER:
            return None
        value = result.value
        return value if isinstance(value, Euro) else None

    def label(self, node: str) -> str:
        text = self.catalogue.nodes.get(node)
        return text.label if text is not None and text.label else node

    def _meta(self, node: str, entity: str | None) -> dict[str, Any]:
        return {"node": node, "entity": entity, "label": self.label(node)}

    def origin(self, node: str, entity: str | None, value: Euro) -> str | None:
        """Adds the amount and everything it was computed from to `origins` and returns its id."""
        name = _id(node, entity)
        if name in self.origins:
            return name
        step = self.engine.steps.get(Ref(node, entity, "assessment"))
        if step is None:
            return None
        text = self.catalogue.nodes.get(node)
        entry: dict[str, Any] = {
            **self._meta(node, entity),
            "explanation": text.explanation if text is not None else None,
            "citation": self.statute(self.catalogue, node, step.citation),
            "value": str(value.betrag),
        }
        self.origins[name] = entry
        signed: list[tuple[Euro, dict[str, Any]]] = []
        for ref in dict.fromkeys(step.inputs):
            source = self.engine.steps.get(ref)
            if source is None or ref.name in _LIMITS.get(node, ()):
                continue
            if not isinstance(source.value, Euro) or source.value == ZERO:
                continue
            minus = ref.name in _MINUS.get(node, ())
            part = {
                "label": self.label(ref.name),
                "entity": ref.entity_id,
                "kind": "money",
                "value": str(source.value.betrag),
                "ref": self.origin(ref.name, ref.entity_id, source.value),
            }
            signed.append((ZERO - source.value if minus else source.value, part))
        answers: list[dict[str, Any]] = []
        for key, how in dict.fromkeys(step.facts):
            answer = self._answer(key, how)
            if answer is None:
                continue
            if answer["kind"] == "money":
                signed.append((Euro(answer["value"]), answer))
            else:
                answers.append(answer)
        entry["parts"] = self._signed(signed, value) + answers
        entry["rules"] = self._rules(node, step)
        return name

    def _signed(self, signed: list[tuple[Euro, dict[str, Any]]], value: Euro) -> list[dict[str, Any]]:
        total = ZERO
        for amount, _ in signed:
            total = total + amount
        rest = value - total
        if not signed or not -1 < rest.betrag < 1:
            return [{**part, "op": None} for _, part in signed]
        parts = [
            {
                **part,
                "op": "subtract" if amount < ZERO else "add",
                "value": str((ZERO - amount if amount < ZERO else amount).betrag),
            }
            for amount, part in signed
        ]
        if rest != ZERO:
            parts.append(
                {
                    "label": ROUNDING,
                    "entity": None,
                    "kind": "money",
                    "value": str((ZERO - rest if rest < ZERO else rest).betrag),
                    "ref": None,
                    "op": "subtract" if rest < ZERO else "add",
                }
            )
        return parts

    def _answer(self, key: str, how: str) -> dict[str, Any] | None:
        fact = self.engine.facts.get(key)
        if how == "default" or fact is None:
            return None
        question = self.catalogue.question(key)
        kind = {"amount": "money", "number": "number", "yes_no": "yes_no"}.get(str(question.get("type")))
        if kind is None or (kind != "yes_no" and Decimal(str(fact.value)) == 0):
            return None
        value = str(Euro(fact.value).betrag) if kind == "money" else str(fact.value)
        text = question["text"]
        return {
            "label": text["question"],
            "entity": None,
            "kind": kind,
            "value": value.lower() if kind == "yes_no" else value,
            "op": None,
            "key": key,
            "where": text["where_to_find"],
            "form": text["form"],
        }

    def _rules(self, node: str, step: Any) -> list[dict[str, str]]:
        used = {key for key, _, _ in step.parameters}
        answered = [key for key, how in step.facts if how != "default"]
        found = []
        for key, label, fact in _RULES.get(node, ()):
            if key not in used or (fact is not None and not any(k.endswith(fact) for k in answered)):
                continue
            parameter = load_parameters(self.engine.assessment.year).get(key)
            value: Any = parameter.value
            unit = parameter.unit
            if isinstance(value, dict):
                if len(value) != 1:
                    continue  # a table with several steps has no single value to show
                value, unit = next(iter(value.values())), "EUR"
            found.append(
                {
                    "label": label,
                    "value": str(value),
                    "unit": unit,
                    "citation": parameter.citation,
                    "source": parameter.source,
                }
            )
        return found


class _Chain:
    """One block of the calculation: lines that add to or subtract from a running total."""

    def __init__(self, reader: _Reader, block: str) -> None:
        self.reader = reader
        self.block = block
        self.running = ZERO
        self.lines: list[dict[str, Any]] = []

    def add(self, node: str, entity: str | None = None, *, minus: bool = False, keep: bool = False) -> None:
        value = self.reader.amount(node, entity)
        if value is None or (value == ZERO and not keep):
            return
        signed = ZERO - value if minus else value
        self.running = self.running + signed
        self._line(self.reader._meta(node, entity), signed, self.reader.origin(node, entity, value))

    def _line(self, meta: dict[str, Any], signed: Euro, origin: str | None) -> None:
        op = "subtract" if signed < ZERO else "add"
        amount = ZERO - signed if signed < ZERO else signed
        self.lines.append(
            {**meta, "block": self.block, "op": op, "amount": str(amount.betrag), "origin": origin}
        )

    def equals(self, node: str, *, target: Euro | None = None, label: str | None = None) -> None:
        value = target if target is not None else self.reader.amount(node)
        if value is None:
            return
        rest = value - self.running
        if rest != ZERO:
            name = ROUNDING if -1 < rest.betrag < 1 else FLOOR if value == ZERO else OTHER
            self._line({"node": None, "entity": None, "label": name}, rest, None)
        self.running = value
        # A total with a label of its own exists only here, so it has no origin in the engine.
        meta = {"node": None, "entity": None, "label": label} if label else self.reader._meta(node, None)
        origin = None if label else self.reader.origin(node, None, value)
        self.lines.append(
            {**meta, "block": self.block, "op": "equals", "amount": str(value.betrag), "origin": origin}
        )


_INCOME_NODES = (
    "employment_income",
    "business_profit",
    "agriculture_income",
    "other_income",
    "rental_income",
    "capital_tariff_income",
)


def _chain(
    reader: _Reader, taxpayers: tuple[str, ...], balance_total: Euro
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The lines of the calculation and its last step in short: tax of the year, already paid, difference."""
    income = _Chain(reader, "income")
    for tid in taxpayers:
        for node in _INCOME_NODES:
            income.add(node, tid)
        income.add("foreign_tax_deduction", tid, minus=True)
    income.add("capital_income_in_sum")
    income.equals("sum_of_income")
    reliefs_at = len(income.lines)
    for tid in taxpayers:
        income.add("old_age_relief", tid, minus=True)
        income.add("single_parent_relief", tid, minus=True)
    income.add("farm_allowance", minus=True)
    if len(income.lines) > reliefs_at:
        income.equals("total_income")
    income.add("excess_health_refund")
    for node in (
        "loss_deduction",
        "special_expenses",
        "extraordinary_burdens",
        "monument_deduction",
        "riester_deduction",
        "hardship_relief",
        "child_allowances",
    ):
        income.add(node, minus=True)
    income.equals("taxable_income")

    tax = _Chain(reader, "tax")
    tax.add("tariff_tax", keep=True)
    for node in (
        "capital_foreign_tax_credit",
        "income_tax_foreign_credit",
        "trade_tax_reduction",
        "party_donation_reduction",
        "household_reduction",
        "energy_reduction",
        "inheritance_tax_relief",
    ):
        tax.add(node, minus=True)
    tax.add("riester_allowance_addition")
    tax.add("child_benefit_addition")
    tax.add("capital_flat_tax")
    tax.equals("assessed_income_tax")

    due = _Chain(reader, "balance")
    due.add("assessed_income_tax", keep=True)
    due.add("solidarity_surcharge")
    due.add("church_tax")
    owed = due.running
    if len(due.lines) > 1:
        due.equals("balance", target=due.running, label="Steuer für das Jahr")
    for node in _CREDITS:
        due.add(node, minus=True)
    due.equals("balance", target=balance_total)
    settlement = {
        "tax": str(owed.betrag),
        "paid": str((owed - balance_total).betrag),
        "balance": str(balance_total.betrag),
    }
    return income.lines + tax.lines + due.lines, settlement


# Section of the questionnaire -> the amounts that show what its answers are worth.
_SECTION_NODES: dict[str, tuple[tuple[str, bool], ...]] = {
    "work": (("wages", True), ("work_expenses", True)),
    "family": (("child_allowances", False), ("single_parent_relief", True)),
    "home": (("household_reduction", False), ("energy_reduction", False)),
    "health": (
        ("basic_health_provisions", True),
        ("dependants_health_provisions", False),
        ("extraordinary_burdens", False),
    ),
    "pension": (("pension_provisions", False), ("pension_income", True)),
    "capital": (("capital_taxable", False),),
    "other": (
        ("donations_deduction", False),
        ("business_profit", True),
        ("agriculture_income", True),
        ("rental_income", True),
    ),
}


def _sum(reader: _Reader, node: str, per_taxpayer: bool, taxpayers: tuple[str, ...]) -> Euro | None:
    if not per_taxpayer:
        return reader.amount(node)
    total = ZERO
    for tid in taxpayers:
        value = reader.amount(node, tid)
        if value is None:
            return None
        total = total + value
    return total


def _sections(reader: _Reader, taxpayers: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    sections: dict[str, list[dict[str, Any]]] = {}
    for section, nodes in _SECTION_NODES.items():
        rows = []
        for node, per_taxpayer in nodes:
            value = _sum(reader, node, per_taxpayer, taxpayers) if taxpayers else None
            if value is not None and value != ZERO:
                rows.append({"node": node, "label": reader.label(node), "amount": str(value.betrag)})
        sections[section] = rows
    return sections


def _deductions(reader: _Reader, taxpayers: tuple[str, ...]) -> list[dict[str, Any]]:
    """Everything that lowers the income or the tax, largest first."""
    wanted: list[tuple[str, str | None, str]] = [("work_expenses", tid, "income") for tid in taxpayers] + [
        (node, tid, "income") for tid in taxpayers for node in ("old_age_relief", "single_parent_relief")
    ]
    wanted += [
        (node, None, "income")
        for node in (
            "loss_deduction",
            "farm_allowance",
            "special_expenses",
            "extraordinary_burdens",
            "monument_deduction",
            "child_allowances",
        )
    ]
    wanted += [
        (node, None, "tax")
        for node in (
            "party_donation_reduction",
            "household_reduction",
            "energy_reduction",
            "inheritance_tax_relief",
        )
    ]
    found = []
    for node, entity, effect in wanted:
        value = reader.amount(node, entity)
        if value is not None and value > ZERO:
            origin = reader.origin(node, entity, value)
            found.append((value, {**reader._meta(node, entity), "effect": effect, "origin": origin}))
    found.sort(key=lambda item: item[0].betrag, reverse=True)
    return [{**meta, "amount": str(value.betrag)} for value, meta in found]


def next_working_day(day: date) -> date:
    # § 108 Abs. 3 AO. Around the deadlines used here the only nationwide holiday is 1 January.
    while day.weekday() >= 5 or (day.month, day.day) == (1, 1):
        day += timedelta(days=1)
    return day


def _months_after(year: int, months: int) -> date:
    """Last day of the month this many months after the end of the year, or the next working day."""
    over, month = divmod(months - 1, 12)
    end = date(year + 1 + over, month + 1, 1)
    return next_working_day(end.replace(day=calendar.monthrange(end.year, end.month)[1]))


def filing_deadline(year: int) -> dict[str, str] | None:
    """Deadlines of an income tax return, or None for a year whose rule file does not give them."""
    try:
        parameters = load_parameters(year)
        months = parameters.get("filing.mandatory_months")
        advised = parameters.get("filing.adviser_months")
        years = parameters.get("filing.voluntary_years")
    except ParameterMissing:
        return None
    voluntary = date(year + int(years.value), 12, 31)  # type: ignore[arg-type]
    return {
        "mandatory": _months_after(year, int(months.value)).isoformat(),  # type: ignore[arg-type]
        "mandatory_citation": months.citation,
        "adviser": _months_after(year, int(advised.value)).isoformat(),  # type: ignore[arg-type]
        "adviser_citation": advised.citation,
        "voluntary": next_working_day(voluntary).isoformat(),
        "voluntary_citation": years.citation,
    }


def filing_state(year: int, today: date) -> dict[str, Any] | None:
    """The last days to file a year and whether they are over; `running` until the year itself has ended."""
    deadline = filing_deadline(year)
    if deadline is None:
        return None
    day = today.isoformat()
    return {
        "mandatory": deadline["mandatory"],
        "mandatory_over": day > deadline["mandatory"],
        "adviser": deadline["adviser"],
        "voluntary": deadline["voluntary"],
        "voluntary_over": day > deadline["voluntary"],
        "running": today.year <= year,
    }


def usual_year(years: Sequence[int], today: date) -> int:
    """The tax year most people file now: the one that ended last. Years still running come later, and the
    years before it only have the deadline with an adviser or the voluntary one left."""
    over = [year for year in years if year < today.year]
    return max(over) if over else min(years)


def build_overview(engine: Engine, catalogue: Catalogue, statute: Any) -> dict[str, Any]:
    """`statute` turns an engine citation into the statute references shown to people."""
    reader = _Reader(engine, catalogue, statute)
    taxpayers = tuple(engine.assessment.taxpayer_ids())
    balance = engine.value("balance")
    steps: list[dict[str, Any]] = []
    settlement: dict[str, str] | None = None
    if taxpayers and balance.status <= Status.PLACEHOLDER:
        steps, settlement = _chain(reader, taxpayers, balance.value.total)
    obliged = duty(engine)
    deductions = _deductions(reader, taxpayers)
    return {
        "year": engine.assessment.year,
        "steps": steps,
        "settlement": settlement,
        "sections": _sections(reader, taxpayers),
        "deductions": deductions,
        "origins": reader.origins,
        "filing_kind": {"must": "mandatory", "need_not": "application"}.get(obliged["state"]),
        "duty": obliged,
        "deadline": filing_deadline(engine.assessment.year),
    }


def empty_overview(year: int) -> dict[str, Any]:
    """For a case that cannot be calculated at all yet."""
    return {
        "year": year,
        "steps": [],
        "settlement": None,
        "sections": {section: [] for section in _SECTION_NODES},
        "deductions": [],
        "origins": {},
        "filing_kind": None,
        "duty": dict(UNKNOWN),
        "deadline": filing_deadline(year),
    }
