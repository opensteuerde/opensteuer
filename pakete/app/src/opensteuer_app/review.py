"""The few values worth a second look before filing (docs/app/e5d-filing.md, "The second look").

No calculation notices a number that was typed or read wrong. So the values that decide most, came from
somewhere else or look unusual are named here, each with its origin. What was confirmed is kept by the web
page in the interview state (`checked`: key to value) and counts only while the value stays the same.

The thresholds below decide which question is asked, never an amount. Values of the law come from `regeln/`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session
from steuerkern.engine import Engine
from steuerkern.geld import Euro, ab_euro, prozent
from steuerkern.parameters import load_parameters
from steuerkern.regeln import lade_regeljahr
from steuerkern.tarif import einkommensteuer_splitting, einkommensteuer_tarif

from opensteuer_app import bank_book, crypto_book, trip_book
from opensteuer_app.catalogue import Catalogue
from opensteuer_app.database import AssessmentRow
from opensteuer_app.submission import nationwide_holidays

__all__ = ["review_of"]

# Decide most of the result and stand on a paper.
_CORE = {
    "gross_wage",
    "wage_tax",
    "health_employee",
    "pension_annual",
    "pension_exempt_amount",
    "pension_start_year",
    "service_pension_gross",
    "statutory_health_paid",
    "private_basic_health",
    "capital_income",
    "capital_tax_withheld",
    "profit",
    "eur_revenue",
    "rental_rent",
}
# Lines of the certificate that follow from the wage: compared with it, and asked only if they do not fit.
_FOLLOWS_WAGE = {"pension_employee", "pension_employer", "care_employee", "unemployment_employee"}
_ONE_WAY = {"commuting_km", "eur_commute_km"}
_DAYS = {"commuting_days", "home_office_days", "eur_commute_days"}
# Not the word of the person: entered, guessed or taken over by somebody else.
_FOREIGN = {"assistant", "prefill", "kontor", "document", "assessment_notice", "previous_year"}

# A look takes some ten seconds, and the whole should take less than two minutes.
_MOST = 8
_MOST_UNUSUAL = 12
_THRESHOLD = ab_euro("threshold of a question, no amount of the return")
_LARGE = Decimal("1000")
_SMALL = Decimal("100")
_FAR_KM = Decimal("100")
_HALF = Decimal("0.5")


@dataclass
class _Value:
    key: str
    name: str
    unit: str
    type: str
    amount: Decimal
    origin: str
    via: str | None
    screen: str
    place: int
    reasons: list[dict[str, Any]] = field(default_factory=list)


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _workdays(year: int) -> int:
    """Monday to Friday without the holidays of the whole country."""
    days = (date(year, 1, 1) + timedelta(days=n) for n in range(366))
    return sum(d.year == year and d.weekday() < 5 and d not in nationwide_holidays(year) for d in days)


class _Review:
    def __init__(self, session: Session, row: AssessmentRow, engine: Engine, catalogue: Catalogue) -> None:
        self.row = row
        self.engine = engine
        self.interview: dict[str, Any] = json.loads(row.interview or "{}", parse_float=Decimal)
        previous = json.loads(row.previous, parse_float=Decimal) if row.previous else {}
        self.previous: dict[str, Any] = previous.get("values") or {}
        self.previous_year: int | None = previous.get("year")
        self.bank = bank_book.load_book(session, row.id).totals
        self.crypto = {
            f"tp.{person}.{name}": Decimal(taken.total)
            for person in engine.assessment.taxpayer_ids()
            for name, taken in crypto_book.load_book(session, row.id, person).taken.items()
        }
        self.trips = {ref for ref, way in trip_book.ways_of(session, row.id).items() if way == "trips"}
        self.values = {value.key: value for value in self._used(catalogue)}

    def _via(self, key: str, value: Decimal) -> str | None:
        """The paper, file or helper the value came from, as long as nobody changed it since."""
        if _decimal((self.interview.get("read") or {}).get(key)) == value:
            return "certificate"
        if _decimal(self.bank.get(key)) == value:
            return "bank"
        if self.crypto.get(key) == value:
            return "crypto"
        _, unit, name = key.rsplit(".", 2) if key.count(".") > 1 else ("", "hh", key.partition(".")[2])
        return "trips" if unit in self.trips and trip_book.is_own(name) else None

    def _used(self, catalogue: Catalogue) -> Iterator[_Value]:
        """Amounts and numbers the calculation of this case reads; zero says that there was nothing."""
        read = {
            key
            for ref, step in self.engine.steps.items()
            if ref.context == "assessment"
            for key, origin in step.facts
            if origin != "default"
        }
        places = {entry.key: at for at, entry in enumerate(catalogue.entries)}
        for key in sorted(read):
            fact, found = self.engine.facts[key], catalogue.match(key)
            value = _decimal(fact.value)
            if found is None or found.entry.type not in {"amount", "number"} or not value:
                continue
            yield _Value(
                key=key,
                name=key.rpartition(".")[2],
                unit=key.rpartition(".")[0],
                type=found.entry.type,
                amount=value,
                origin=fact.origin or "",
                via=self._via(key, value),
                screen=found.entry.screen,
                place=places[found.entry.key],
            )

    # -- what looks unusual ---------------------------------------------------------------------------------

    def _wages(self) -> None:
        """The lines of a wage tax certificate compared with each other."""
        year = self.row.year
        rules, parameters = lade_regeljahr(year), load_parameters(year)
        ceiling = parameters.get("provisions.pension_assessment_ceiling").value
        bounded = [zone for zone in rules.einkommensteuer.zonen if zone.bis is not None]
        # The rate below the last zone: nobody pays more of a whole wage.
        highest = max(zone.satz for zone in bounded if zone.satz is not None)
        church = max(Decimal(rate) for rate in parameters.get("church-tax.church_tax_rates").value.values())
        half_pension = prozent(parameters.get("provisions.pension_contribution_rate").value) * _HALF
        # Share of the wage that is usual at most and at least, far enough apart for all ordinary cases.
        usual = {
            "pension_employee": (half_pension * Decimal("1.3"), half_pension * Decimal("0.4")),
            "pension_employer": (half_pension * Decimal("2.2"), half_pension * Decimal("0.4")),
            "health_employee": (Decimal("0.25"), Decimal("0.02")),
            "care_employee": (Decimal("0.06"), Decimal("0.003")),
            "unemployment_employee": (Decimal("0.04"), Decimal("0.003")),
        }
        for gross in [value for value in self.values.values() if value.name == "gross_wage"]:
            wage = gross.amount
            at = {value.name: value for value in self.values.values() if value.unit == gross.unit}
            tax = at.get("wage_tax")
            paid = tax.amount if tax else Decimal(0)
            fact = self.engine.facts.get(f"{gross.unit}.tax_class")
            tariff = einkommensteuer_splitting if fact and fact.value == "3" else einkommensteuer_tarif
            # Two thirds of the wage are taxed even with every usual allowance.
            taxed = Euro.gerundet(wage * Decimal("0.65"), _THRESHOLD)
            least = tariff(taxed, rules).betrag * _HALF
            if paid > wage * highest or paid < least:
                for value in (gross, tax):
                    if value:
                        value.reasons.append({"code": "wage_and_tax"})
            for name, percent in (
                ("solidarity_withheld", rules.solidaritaetszuschlag.satz_prozent),
                ("church_tax_withheld", church),
            ):
                part = at.get(name)
                if part and part.amount > paid * prozent(percent) + 1:
                    part.reasons.append({"code": "above_tax"})
            for name, (most, lowest) in usual.items():
                part = at.get(name)
                if part and (part.amount > wage * most or part.amount < min(wage, ceiling * _HALF) * lowest):
                    part.reasons.append({"code": "contribution"})

    def _days(self) -> None:
        workdays = _workdays(self.row.year)
        for value in self.values.values():
            if value.name in _DAYS and value.amount > workdays:
                value.reasons.append({"code": "days", "workdays": workdays})
            elif value.name == "commuting_days":
                home = self.values.get(f"{value.unit}.home_office_days")
                if home and home.amount <= workdays < value.amount + home.amount:
                    total = str(value.amount + home.amount)
                    value.reasons.append({"code": "days_sum", "workdays": workdays, "total": total})
            elif value.name in _ONE_WAY and value.amount > _FAR_KM:
                value.reasons.append({"code": "one_way"})

    def _last_year(self) -> None:
        for value in self.values.values():
            before = _decimal(self.previous.get(value.key))
            if not before or value.name in _DAYS:
                continue
            now = value.amount
            core = value.name in _CORE
            least, most = (Decimal("0.6"), Decimal("1.6")) if core else (Decimal("0.25"), Decimal("4"))
            if before * least <= now <= before * most or abs(now - before) < _SMALL * (5 if core else 1):
                continue
            digit = before * 8 <= now <= before * 12 or now * 8 <= before <= now * 12
            value.reasons.append({"code": "digit" if digit else "last_year"})

    def _twice(self) -> None:
        """The same certificate entered for two employers."""
        seen: dict[Decimal, _Value] = {}
        for value in sorted(self.values.values(), key=lambda v: v.key):
            if value.name not in {"gross_wage", "pension_annual"}:
                continue
            other = seen.setdefault(value.amount, value)
            if other is not value:
                value.reasons.append({"code": "twice", "other": other.unit.split(".")[1]})

    # -- the choice -----------------------------------------------------------------------------------------

    def choice(self) -> dict[str, Any]:
        checks: tuple[Callable[[], None], ...] = (self._wages, self._days, self._last_year, self._twice)
        for check in checks:
            check()

        def rank(value: _Value) -> int | None:
            if value.reasons:
                return 0
            foreign = value.origin in _FOREIGN or value.via is not None
            if value.name in _CORE:
                return 2
            if value.origin == "estimate" or (value.origin == "assistant" and abs(value.amount) >= _SMALL):
                return 1 if value.origin == "estimate" else 3
            if value.name in _FOLLOWS_WAGE:
                return None
            if value.type == "amount" and abs(value.amount) >= _LARGE:
                return 4 if foreign else 5
            return None

        ranked = [(at, value) for value in self.values.values() if (at := rank(value)) is not None]
        ranked.sort(key=lambda pair: (pair[0], -abs(pair[1].amount), pair[1].key))
        unusual = sum(at == 0 for at, _ in ranked)
        chosen = [value for _, value in ranked[: max(_MOST, min(unusual, _MOST_UNUSUAL))]]
        # What stands on one paper comes together: by person or source, then in the order of the questions.
        units = [
            *(f"tp.{ref}" for ref in self.engine.assessment.taxpayer_ids()),
            *(f"src.{source.id}" for source in self.engine.assessment.sources),
        ]
        order = {unit: at for at, unit in enumerate(units)}
        chosen.sort(key=lambda value: (order.get(value.unit, len(order)), value.place, value.key))
        shown = {value.key for value in chosen}
        return {
            "items": [self._view(value) for value in chosen],
            "previous_year": self.previous_year,
            # Said openly: who did not type everything should know that not all of it was shown.
            "others": sum(
                value.origin in {"assistant", "estimate"} and value.key not in shown
                for value in self.values.values()
            ),
        }

    def _view(self, value: _Value) -> dict[str, Any]:
        walls = (self.interview.get("picks") or {}).items()
        before = _decimal(self.previous.get(value.key))
        return {
            "key": value.key,
            "value": str(value.amount),
            "origin": value.origin,
            "via": value.via,
            # A sum of several entries is corrected where they stand.
            "sum": value.via in {"bank", "crypto", "trips"}
            or any(picks and wall.partition(":")[0] == value.screen for wall, picks in walls),
            "reasons": value.reasons,
            "previous": None if before is None else str(before),
        }


def review_of(session: Session, row: AssessmentRow, engine: Engine, catalogue: Catalogue) -> dict[str, Any]:
    """`engine` has calculated the case already; its steps say which answers were used."""
    return _Review(session, row, engine, catalogue).choice()
