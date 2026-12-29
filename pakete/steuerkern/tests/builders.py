"""Concise builders for assessments in tests."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import steuerkern.nodes  # noqa: F401  (registers the nodes)
from steuerkern.engine import Engine, Evaluated
from steuerkern.model import Assessment, Child, ChildLink, Claim, Fact, IncomeSource, Taxpayer


def build(
    *,
    filing: str = "single",
    year: int = 2026,
    taxpayers: tuple[str, ...] = ("a",),
    children: tuple[str, ...] = (),
    links: tuple[tuple[str, str, str], ...] = (),
    sources: tuple[tuple[str, str], ...] = (),
    other_sources: tuple[tuple[str, str, str], ...] = (),
    facts: dict[str, Any] | None = None,
    origins: dict[str, str] | None = None,
    claims: tuple[Claim, ...] = (),
    health_support: bool = True,
    single_parent: bool = False,
) -> Assessment:
    """`links` are (child, taxpayer, relation); `sources` are (id, taxpayer) of employment;
    `other_sources` are (id, taxpayer, kind) of business or self-employed income; `facts` maps key to value.

    With `health_support` every taxpayer with a source gets `tp.<id>.health_cost_support` = True unless
    given in `facts` (the fact decides the cap of the other provisions); pass False to leave it out.
    Unless filing jointly or with `single_parent`, every taxpayer linked to a child gets
    `tp.<id>.single_parent_months` = 0 (not claimed) unless given in `facts`.
    """
    origins = origins or {}
    facts = dict(facts or {})
    if health_support:
        for _, owner in sources:
            facts.setdefault(f"tp.{owner}.health_cost_support", True)
    if filing != "joint" and not single_parent:
        for _, owner, _ in links:
            facts.setdefault(f"tp.{owner}.single_parent_months", 0)
    return Assessment(
        year=year,
        filing=filing,  # type: ignore[arg-type]
        taxpayers=tuple(Taxpayer(id=t) for t in taxpayers),
        children=tuple(Child(id=c) for c in children),
        child_links=tuple(ChildLink(child_id=c, taxpayer_id=t, relation=r) for c, t, r in links),  # type: ignore[arg-type]
        sources=tuple(IncomeSource(id=s, taxpayer_id=t, kind="employment") for s, t in sources)
        + tuple(IncomeSource(id=s, taxpayer_id=t, kind=k) for s, t, k in other_sources),  # type: ignore[arg-type]
        facts=tuple(Fact(key=k, value=v, origin=origins.get(k, "user")) for k, v in (facts or {}).items()),  # type: ignore[arg-type]
        claims=claims,
    )


def value(assessment: Assessment, name: str, entity_id: str | None = None) -> Evaluated:
    return Engine(assessment).value(name, entity_id)


def euro(assessment: Assessment, name: str, entity_id: str | None = None) -> Decimal:
    """Result as Decimal; fails the test if the node is not complete."""
    result = value(assessment, name, entity_id)
    assert result.status == 0, f"{name}: {result.status.label} {result.missing} {result.reason}"
    return result.value.betrag


def salaried(wages: str | int, *, facts: dict[str, Any] | None = None, **kwargs: Any) -> Assessment:
    """Taxpayer `a` with one employment source `s1` of the given gross wage; `facts` are added."""
    merged = {"tp.a.birth_date": "1990-01-01", "src.s1.gross_wage": str(wages), **(facts or {})}
    kwargs.setdefault("sources", (("s1", "a"),))
    return build(facts=merged, **kwargs)


def child_facts(child: str, birth: str, **extra: Any) -> dict[str, Any]:
    """Facts of one child with the required keys; `extra` keys are relative to `child.<id>.`.

    Defaults: no training from 18 on (`training_all_year` False) and no first training finished.
    """
    base: dict[str, Any] = {
        f"child.{child}.birth_date": birth,
        f"child.{child}.child_benefit_months": 12,
        f"child.{child}.training_all_year": False,
        f"child.{child}.first_training_done": False,
    }
    base.update({f"child.{child}.{key}": val for key, val in extra.items()})
    return base


def link_fact(child: str, taxpayer: str, **extra: Any) -> dict[str, Any]:
    """Link facts `link.<child>.<taxpayer>.<key>`.

    Defaults: `other_parent_full_share` = False, `disability_allowance_transfer` = True.
    """
    values = {"other_parent_full_share": False, "disability_allowance_transfer": True, **extra}
    return {f"link.{child}.{taxpayer}.{key}": val for key, val in values.items()}


def status(assessment: Assessment, name: str, entity_id: str | None = None) -> str:
    return value(assessment, name, entity_id).status.label


# Gross wage minus the employee lump sum (1,230) and the special-expenses lump sum (36) of a single
# taxpayer without any other deduction: taxable income = wage - 1,266.
SINGLE_BASELINE = 1266


def single(
    taxable: int | str,
    *,
    facts: dict[str, Any] | None = None,
    wage_tax: str = "0",
    tax_class: str = "1",
    church: tuple[bool, str] = (False, ""),
    **kwargs: Any,
) -> Assessment:
    """Single taxpayer `a` whose wage is chosen so that the taxable income equals `taxable`.

    Only holds while there are no other deductions: wage = taxable + 1,266 (lump sums of § 9a, § 10c).
    """
    member, state = church
    merged: dict[str, Any] = {
        "src.s1.wage_tax": wage_tax,
        "src.s1.tax_class": tax_class,
        "tp.a.church_member": member,
        **({"tp.a.state": state} if member else {}),
        **(facts or {}),
    }
    return salaried(int(taxable) + SINGLE_BASELINE, facts=merged, **kwargs)


def bmf_record(taxable: str, *, joint: bool = False, year: int = 2026) -> dict[str, Any]:
    """The BMF calculator record for a taxable income (fixtures in tests/daten/bmf-est)."""
    from hilfen import bmf_datensaetze

    for record in bmf_datensaetze(year):
        if record["input"]["split"] == joint and Decimal(record["input"]["taxable"]) == Decimal(taxable):
            return record
    raise LookupError(f"No BMF record for {taxable}")


# Baseline of two employees assessed jointly: two employee lump sums (2 x 1,230) and the doubled
# special-expenses lump sum (72): taxable income = wages - 2,532.
JOINT_BASELINE = 2532


def couple(
    wage_a: int | str,
    wage_b: int | str,
    *,
    classes: tuple[str, str] = ("3", "5"),
    church: tuple[bool, str] = (False, ""),
    facts: dict[str, Any] | None = None,
    **kwargs: Any,
) -> Assessment:
    """Spouses `a` and `b` assessed jointly, each with one employment source (`s1`, `s2`)."""
    member, state = church
    merged: dict[str, Any] = {
        "tp.a.birth_date": "1985-01-01",
        "tp.b.birth_date": "1986-01-01",
        "src.s1.gross_wage": str(wage_a),
        "src.s2.gross_wage": str(wage_b),
        "src.s1.wage_tax": "0",
        "src.s2.wage_tax": "0",
        "src.s1.tax_class": classes[0],
        "src.s2.tax_class": classes[1],
        "tp.a.church_member": member,
        "tp.b.church_member": member,
        **({"tp.a.state": state, "tp.b.state": state} if member else {}),
        **(facts or {}),
    }
    return build(
        filing="joint",
        taxpayers=("a", "b"),
        sources=(("s1", "a"), ("s2", "b")),
        facts=merged,
        **kwargs,
    )


def single_parent(
    wage: int | str,
    *,
    other_parent_full_share: bool = False,
    church: tuple[bool, str] = (False, ""),
    facts: dict[str, Any] | None = None,
) -> Assessment:
    """Taxpayer `a`, class II, child `k` (born 2015-05-01, benefit 12 months), single parent 12 months."""
    member, state = church
    merged: dict[str, Any] = {
        "tp.a.birth_date": "1990-01-01",
        "src.s1.gross_wage": str(wage),
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "2",
        "tp.a.church_member": member,
        "tp.a.single_parent_months": 12,
        **({"tp.a.state": state} if member else {}),
        **child_facts("k", "2015-05-01"),
        **link_fact("k", "a", other_parent_full_share=other_parent_full_share),
        **(facts or {}),
    }
    return build(children=("k",), links=(("k", "a", "own"),), sources=(("s1", "a"),), facts=merged)


def with_carryforwards(
    assessment: Assessment, *entries: tuple[str, str, str | int], origin: str = "user"
) -> Assessment:
    """Adds opening carry-forwards given as (taxpayer, pot, amount)."""
    from steuerkern.model import Carryforward

    items = tuple(
        Carryforward(taxpayer_id=t, pot=p, amount=Decimal(str(a)), origin=origin)  # type: ignore[arg-type]
        for t, p, a in entries
    )
    return assessment.model_copy(update={"carryforwards": assessment.carryforwards + items})


def with_facts(assessment: Assessment, facts: dict[str, Any], origin: str = "user") -> Assessment:
    return assessment.model_copy(
        update={
            "facts": assessment.facts + tuple(Fact(key=k, value=v, origin=origin) for k, v in facts.items())  # type: ignore[arg-type]
        }
    )


def employee_year(
    year: int, wages: int, *, expenses: int = 0, carried_back: int | None = None, **kwargs: Any
) -> Assessment:
    """Single employee `a` of the given year with complete facts; `expenses` are actual work expenses.

    Expenses above the wages make a loss. `carried_back` is the fact `tp.a.loss_carried_back`.
    """
    facts: dict[str, Any] = {
        "src.s1.wage_tax": "0",
        "src.s1.tax_class": "1",
        "tp.a.church_member": False,
        "src.s1.other_work_expenses": str(expenses),
    }
    if carried_back is not None:
        facts["tp.a.loss_carried_back"] = str(carried_back)
    return salaried(wages, facts={**facts, **kwargs.pop("facts", {})}, year=year, **kwargs)


def person(
    *,
    facts: dict[str, Any] | None = None,
    birth: str = "1990-01-01",
    church: tuple[bool, str] = (False, ""),
    **kwargs: Any,
) -> Assessment:
    """Single taxpayer `a` without wages (investor, pensioner, benefit recipient); `facts` are added.

    `other_sources` of kind "pension" are accepted like the other kinds.
    """
    member, state = church
    merged: dict[str, Any] = {
        "tp.a.birth_date": birth,
        "tp.a.church_member": member,
        "tp.a.health_cost_support": False,
        **({"tp.a.state": state} if member else {}),
        **(facts or {}),
    }
    return build(facts=merged, **kwargs)
