"""What the answers of a person brought: the case is calculated again without its deductions, one topic after
the other. Nothing is stored (docs/app/e8-rewards.md)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session
from steuerkern.engine import Engine, Status
from steuerkern.geld import Euro
from steuerkern.model import Assessment

from opensteuer_app import service
from opensteuer_app.database import AssessmentRow

__all__ = ["earned"]

ZERO = Euro(0)
# Topics that only lower the tax. Income, benefits and tax already paid are no achievement.
_DEDUCTIONS = {
    "job": ("commute", "home_office", "work_costs", "travel", "double_household"),
    "family": (
        "childcare",
        "child_education",
        "child_disability",
        "child_transfer",
        "maintenance_ex",
        "support",
        "first_training",
    ),
    "home": ("craftsmen", "services", "energy", "moving_costs", "monument"),
    "health": (
        "disability",
        "care",
        "illness",
        "other_burdens",
        "private_health",
        "other_insurance",
        "own_health",
    ),
    "provision": (
        "donations",
        "church_other",
        "riester",
        "basis_pension",
        "retirement_savings",
        "foundation_spread",
    ),
    "special": ("insured_others",),
}
# Tax paid in advance comes back in any case; without the last one there is no result at all.
_NOT_BY_ANSWER = ("prepaid_income_tax", "prepaid_church_tax", "prepaid_solidarity", "health_cost_support")


def _balance(case: Assessment) -> Euro | None:
    balance = Engine(case, trace=False).value("balance")
    return balance.value.total if balance.status <= Status.PLACEHOLDER else None


def earned(session: Session, row: AssessmentRow) -> dict[str, Any]:
    """The difference per area of life. Each step starts where the last one ended: the areas add up."""
    case = service.build_assessment(session, row)
    catalogue = service.catalogue_of(row.year)
    now = _balance(case)
    if now is None:
        return {"total": None, "parts": []}
    jobs = {source.id for source in case.sources if source.kind == "employment"}
    by_topic: dict[str, set[str]] = {}
    for fact in case.facts:
        found = catalogue.match(fact.key)
        if found is None or found.entry.topic is None or fact.key.endswith(_NOT_BY_ANSWER):
            continue
        source = found.groups.get("source")
        if source is None or source in jobs:
            by_topic.setdefault(found.entry.topic, set()).add(fact.key)
    parts = []
    total = ZERO
    for group, topics in _DEDUCTIONS.items():
        amount, named = ZERO, []
        for topic in topics:
            keys = by_topic.get(topic)
            if not keys:
                continue
            without = case.model_copy(update={"facts": tuple(f for f in case.facts if f.key not in keys)})
            balance = _balance(without)
            # An answer that others depend on, or one that costs: it stays in for the next steps.
            if balance is None or balance < now:
                continue
            amount = amount + (balance - now)
            named.append(topic)
            case, now = without, balance
        if amount > ZERO:
            parts.append({"group": group, "topics": named, "amount": str(amount.betrag)})
            total = total + amount
    return {"total": str(total.betrag), "parts": parts}
