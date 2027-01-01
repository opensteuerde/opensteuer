"""Saving taxes: the advice list of a year and what an entry of it is worth in one case.

`catalogue/advice.yaml` holds the entries, `catalogue/de/advice.yaml` the texts. The web app decides which
entries fit a case, with the same conditions as the questions (web/src/advice.ts). What they are worth comes
from the kernel only: the case is computed with changed answers, nothing is stored
(docs/app/e5a-saving-tips.md).
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from steuerkern.engine import Engine, Status
from steuerkern.geld import Euro, geteilt_durch, kaufmaennisch_euro
from steuerkern.model import Assessment, Claim, Fact
from steuerkern.parameters import load_parameters
from steuerkern.yaml_loader import load_file

from opensteuer_app import service
from opensteuer_app.catalogue import (
    Condition,
    _fill,
    _fill_year,
    _rule_file,
    available_years,
)
from opensteuer_app.database import AssessmentRow
from opensteuer_app.rule_data import current, per_data_set
from opensteuer_app.what_if import changed

__all__ = ["Advice", "AdviceText", "Reason", "load_advice", "load_reasons", "saving"]

ZERO = Euro(0)
STEP = Euro(100)  # "of 100 euro more you get back about ..."; a yardstick, not a legal value
# The tax is cut to whole euro, twice for couples: ten steps at once and a tenth of the outcome is closer.
TIMES = 10
CAPITAL_CLAIM = "capital_tariff_check"
_ABOUT = kaufmaennisch_euro("display only: about so many euro")
# A year (`{year-14}`) or a value of the rule files, one lower for "from" (`above` is strict).
_YEAR = re.compile(r"\{year-(\d+)\}")
_VALUE = re.compile(r"\{value:([a-z-]+)\.([a-z0-9_]+?)(-1)?\}")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Check(Condition):
    """A condition on the answers about any person, employer or child of the case, or about the household."""

    of: Literal["taxpayer", "source", "child", "household"]


class Effect(_Model):
    """How the kernel finds out what the advice is worth.

    `work`: costs of an employee, they count above the lump sum. `income`: lowers the income, by `share`
    percent of the costs or by the fixed `amount` (both parameters of the rule files). `own_share`: counts
    above the part people bear themselves. `tax`: more of the answer `key` itself, because it has rules or
    limits of its own."""

    kind: Literal["work", "income", "own_share", "tax"]
    key: str | None = None
    share: str | None = None
    amount: str | None = None
    bound: Literal["exact", "at_least", "up_to"] | None = None


class Advice(_Model):
    id: str
    # `now`: still possible in this return, leads to a tile or question. `later`: for the next one.
    kind: Literal["now", "later"]
    # The longer entry with all sources in `tipps/`.
    tip: str
    worth: Literal["high", "medium", "low"]
    # Section it is about; an entry with a topic belongs to the section of the tile.
    group: str | None = None
    years: tuple[int, ...] = ()
    filing: tuple[Literal["single", "joint", "separate"], ...] = ()
    topic: str | None = None
    question: str | None = None
    with_: tuple[str, ...] = ()
    without: tuple[str, ...] = ()
    when: tuple[Check, ...] = ()
    effect: Effect | None = None
    citation: str
    source: str


class AdviceText(_Model):
    title: str
    text: str
    # What the worth of an entry of kind `now` depends on, if the kernel cannot say it.
    depends: str | None = None


class Reason(_Model):
    """Why an entry probably concerns somebody, from answers already given (`catalogue/suggestions.yaml`)."""

    id: str
    advice: str
    with_: tuple[str, ...] = ()
    without: tuple[str, ...] = ()
    when: tuple[Check, ...] = ()


def _values(value: Any, year: int) -> Any:
    if isinstance(value, dict):
        return {("with_" if key == "with" else key): _values(item, year) for key, item in value.items()}
    if isinstance(value, list):
        return [_values(item, year) for item in value]
    if not isinstance(value, str):
        return value
    text = _YEAR.sub(lambda found: str(year - int(found[1])), value)
    return _VALUE.sub(
        lambda found: str(int(_rule_file(year, found[1])[found[2]]["value"]) - (1 if found[3] else 0)), text
    )


@per_data_set
def load_advice(year: int) -> dict[str, tuple[Advice, AdviceText]]:
    """The entries of a year by id, with the amounts of its rule files in the texts."""
    if year not in available_years():
        raise service.Problem(422, f"No question catalogue for year {year}")
    entries = load_file(current().catalogue.joinpath("advice.yaml"))["advice"]
    texts = load_file(current().catalogue.joinpath("de", "advice.yaml"))
    found: dict[str, tuple[Advice, AdviceText]] = {}
    for item in entries:
        if item.get("years") and year not in item["years"]:
            continue
        entry = Advice(**_values(item, year))
        if entry.id in found:
            raise ValueError(f"Repeated advice {entry.id}")
        found[entry.id] = (entry, AdviceText(**_fill_year(texts[entry.id], year, amounts=True)))
    return found


@per_data_set
def load_reasons(year: int) -> dict[str, list[tuple[Reason, str]]]:
    """The reasons of the year by advice id, each with its sentence, in the order they are tried."""
    advice = load_advice(year)
    texts = load_file(current().catalogue.joinpath("de", "suggestions.yaml"))
    found: dict[str, list[tuple[Reason, str]]] = {}
    for item in load_file(current().catalogue.joinpath("suggestions.yaml"))["suggestions"]:
        reason = Reason(**_values(item, year))
        if reason.advice in advice:
            sentence = _fill_year(texts[reason.id], year, amounts=True)
            found.setdefault(reason.advice, []).append((reason, sentence))
    return found


def as_payload(year: int) -> list[dict[str, Any]]:
    """What the web app needs to choose and show the entries."""
    payload = []
    reasons = load_reasons(year)
    for entry, text in load_advice(year).values():
        view = entry.model_dump(exclude={"tip", "years", "effect", "with_"})
        why = [
            {**reason.model_dump(exclude={"advice", "with_"}), "with": list(reason.with_), "text": sentence}
            for reason, sentence in reasons.get(entry.id, [])
        ]
        effect = entry.effect.kind if entry.effect else None
        payload.append(
            {**view, "with": list(entry.with_), **text.model_dump(), "effect": effect, "reasons": why}
        )
    return payload


class _Case:
    """The stored case with other answers, as often as needed."""

    def __init__(self, session: Session, row: AssessmentRow) -> None:
        self.session = session
        self.row = row
        self.case = service.build_assessment(session, row)
        self.engine = Engine(self.case, trace=False)
        self.work: dict[str, dict[str, str] | None] = {}
        self.income: dict[Euro, Euro | None] = {}

    def balance(self, engine: Engine) -> Euro | None:
        result = engine.value("balance")
        return result.value.total if result.status <= Status.PLACEHOLDER else None

    def amount(self, node: str, entity: str | None = None, engine: Engine | None = None) -> Euro | None:
        result = (engine or self.engine).value(node, entity)
        return result.value if result.status <= Status.PLACEHOLDER else None

    def more(self, key: str, amount: Euro) -> Engine:
        """The case with `amount` more in the answer `key`."""
        fact = self.engine.facts.get(key)
        now = Euro(str(fact.value)) if fact is not None and fact.value is not None else ZERO
        changes: dict[str, object] = {key: (now + amount).betrag}
        return Engine(changed(self.session, self.row, self.case, changes), trace=False)

    def difference(self, key: str, first: Euro, more: Euro) -> Euro | None:
        """What `more` brings on top of `first`: the lower tax to pay or the higher refund."""
        before = self.balance(self.more(key, first) if first > ZERO else self.engine)
        after = self.balance(self.more(key, first + more))
        return None if before is None or after is None else before - after

    def income_effect(self, amount: Euro) -> Euro | None:
        """What `amount` less income brings. Donations serve as the probe: they count in full above a small
        lump sum, as long as their limit is not reached; if it is, nothing is said."""
        if amount not in self.income:
            key = "hh.donations"
            small, large = self.more(key, STEP), self.more(key, STEP + amount)
            counted = [self.amount("donations_deduction", engine=engine) for engine in (small, large)]
            known = None not in counted and counted[1] - counted[0] == amount  # type: ignore[operator]
            before, after = self.balance(small), self.balance(large)
            self.income[amount] = (
                before - after if known and before is not None and after is not None else None
            )
        return self.income[amount]

    def per_step(self, counted: Euro) -> Euro | None:
        """What 100 euro of costs bring if `counted` euro of them lower the income."""
        saves = self.income_effect(_times(counted))
        return None if saves is None else Euro(_about(saves, TIMES))

    def work_costs(self, person: str) -> dict[str, str] | None:
        """How far the work costs of a person are from the lump sum and what 100 euro above it bring."""
        if person not in self.work:
            self.work[person] = self._work_costs(person)
        return self.work[person]

    def _work_costs(self, person: str) -> dict[str, str] | None:
        jobs = self.case.sources_of(person, "employment")
        unions, counted = self.amount("union_fees", person), self.amount("work_expenses", person)
        if (
            not jobs
            or unions is None
            or counted is None
            or self.amount("active_pension_wages", person) != ZERO
        ):
            return None
        parameters = load_parameters(self.row.year)
        lump_sum = Euro(str(parameters.get("employment.employee_lump_sum").value))
        beside = parameters.get("employment.union_fees_beside_lump_sum").value == 1
        key = f"src.{jobs[0]}.other_work_expenses"
        # With the lump sum on top the actual costs are always above it: the kernel says what they add up to.
        raised = self.amount("work_expenses", person, self.more(key, lump_sum))
        if raised is None:
            return None
        actual = raised - lump_sum - (unions if beside else ZERO)
        if counted != max(actual, lump_sum) + (unions if beside else ZERO):
            return None  # another lump sum, e.g. for a part of the year
        gap = max(ZERO, lump_sum - actual)
        saves = self.difference(key, gap, _times(STEP))
        return {
            "actual": str(actual.betrag),
            "lump_sum": str(lump_sum.betrag),
            "gap": str(gap.betrag),
            **({} if saves is None else {"saves": _about(saves, TIMES)}),
        }

    def burden(self) -> dict[str, str] | None:
        """Costs of illness and the like so far, the part people bear themselves, what is missing until they
        count, and what 100 euro above it bring. None without any costs: the share alone is no news."""
        share, costs = self.amount("reasonable_burden"), self.amount("burden_costs")
        if share is None or costs is None or costs == ZERO:
            return None
        saves = self.per_step(STEP)
        return {
            "costs": str(costs.betrag),
            "share": str(share.betrag),
            "gap": str(max(ZERO, share - costs).betrag),
            **({} if saves is None else {"saves": _about(saves)}),
        }

    def special(self) -> dict[str, str] | None:
        """Donations, church tax and the like, as long as they stay below the lump sum everybody gets."""
        lump_sum, now = self.amount("special_expenses_lump_sum"), self.amount("special_expenses")
        if not lump_sum or now is None or lump_sum == ZERO:
            return None
        # With the lump sum on top as a donation the actual expenses count: the kernel says what they are.
        more = self.more("hh.donations", lump_sum)
        counted, raised = (
            self.amount("donations_deduction", engine=more),
            self.amount("special_expenses", engine=more),
        )
        before = self.amount("donations_deduction")
        if counted is None or before is None or raised is None or counted - before != lump_sum:
            return None
        actual = raised - now
        if actual <= ZERO:
            return None
        return {
            "actual": str(actual.betrag),
            "lump_sum": str(lump_sum.betrag),
            "gap": str(max(ZERO, lump_sum - actual).betrag),
        }

    def capital(self) -> dict[str, Any] | None:
        """The comparison of § 32d Abs. 6 EStG: whether it is asked for and what asking for it brings."""
        taxable = self.amount("capital_taxable")
        if taxable is None or taxable == ZERO:
            return None
        claimed = self.case.claim(CAPITAL_CLAIM) is not None
        others = tuple(claim for claim in self.case.claims if claim.kind != CAPITAL_CLAIM)
        claims = others if claimed else (*others, Claim(kind=CAPITAL_CLAIM))
        now = self.balance(self.engine)
        then = self.balance(Engine(self.case.model_copy(update={"claims": claims}), trace=False))
        if now is None or then is None:
            return None
        return {"claimed": claimed, "saves": _about(then - now if claimed else now - then)}

    def key_for(self, pattern: str, owner: str) -> str | None:
        """The answer meant by a key pattern: about the person `owner`, else about the first person."""
        people = self.case.taxpayer_ids()
        person = owner if owner in people else people[0]
        jobs = self.case.sources_of(person, "employment")
        if "{source}" in pattern and not jobs:
            return None
        return _fill(pattern, {"taxpayer": person, **({"source": jobs[0]} if jobs else {})})

    def worth(self, entry: Advice, owner: str) -> dict[str, str | None] | None:
        """`saves` euro of 100 euro (or in total, with `bound`), counting only from `above` euro on."""
        effect = entry.effect
        if effect is None:
            return None
        if effect.kind == "work":
            people = [owner] if owner in self.case.taxpayer_ids() else list(self.case.taxpayer_ids())
            for person in people:
                costs = self.work_costs(person)
                if costs and "saves" in costs:
                    return _worth(Euro(costs["saves"]), above=Euro(costs["gap"]))
            return None
        if effect.kind == "tax":
            key = self.key_for(effect.key or "", owner)
            return _worth(self.difference(key, ZERO, STEP)) if key else None
        if effect.kind == "own_share":
            share, costs_so_far = self.amount("reasonable_burden"), self.amount("burden_costs")
            if share is None or costs_so_far is None:
                return None
            return _worth(self.per_step(STEP), above=max(ZERO, share - costs_so_far))
        if effect.amount:
            return _worth(self.income_effect(self.parameter(effect.amount)), bound=effect.bound)
        return _worth(self.per_step(self.parameter(effect.share) if effect.share else STEP))

    def parameter(self, name: str) -> Euro:
        """An amount of the rule files, `file.name` or `file.name.row`; a share as euro of 100 euro."""
        file, parameter, *row = name.split(".")
        value: Any = load_parameters(self.row.year).get(f"{file}.{parameter}").value
        if not row and isinstance(value, dict):  # two thirds of the costs
            return Euro(_about(Euro(100 * int(value["numerator"])), int(value["denominator"])))
        return Euro(str(value[row[0]] if row else value))


def _times(amount: Euro) -> Euro:
    return Euro(amount.betrag * TIMES)


def _about(amount: Euro, parts: int = 1) -> str:
    return str(Euro.gerundet(geteilt_durch(amount.betrag, parts), _ABOUT).betrag)


def _worth(
    saves: Euro | None, *, above: Euro = ZERO, bound: str | None = None
) -> dict[str, str | None] | None:
    if saves is None or saves < ZERO:
        return None
    return {"saves": _about(saves), "above": _about(above) if above > ZERO else None, "bound": bound}


# Household answers that `hh.separate_expenses_halved` divides between spouses (docs/engine/e3c-family.md).
_HALVED = {
    "hh.church_tax_paid_other",
    "hh.church_tax_refunded",
    "hh.donations",
    "hh.party_donations",
    "hh.illness_costs",
    "hh.craftsmen_labour",
    "hh.household_services",
    "hh.household_minijob",
}
# Answers about a child, and those of them that are the same for both parents: age, child benefit, training.
_CHILD = re.compile(r"(child|link)\.")
_PLAIN_CHILD = re.compile(
    r"child\.[^.]+\.(birth_date|child_benefit_months|training_\w+|first_training_\w+|work_\w+|job_seeking_\w+)$"
    r"|link\.[^.]+\.[^.]+\.other_parent_full_share$"
)


def couple(case: Assessment, joint: Euro) -> dict[str, str | None] | None:
    """One return for both spouses compared with one for each (§ 26, § 26a EStG); None if they are no couple.

    For the separate returns shared costs count by halves, which both have to ask for. Children of both belong
    to each of them with one parent's share. If another answer cannot be given to one of them that way, or one
    of the two cannot be computed, `difference` is None."""
    if case.filing != "joint":
        return None
    unknown: dict[str, str | None] = {"difference": None}
    nothing = (False, "0", "0.00", None)
    shared = {fact.key for fact in case.facts if fact.key.startswith("hh.") and fact.value not in nothing}
    links = {(link.child_id, link.taxpayer_id): link.relation for link in case.child_links}
    of_both = all(
        links.get((child.id, person.id)) == "own" for child in case.children for person in case.taxpayers
    )
    more = any(_CHILD.match(fact.key) and not _PLAIN_CHILD.match(fact.key) for fact in case.facts)
    if case.carryforwards or case.claims or shared - _HALVED or not of_both or more:
        return unknown
    total = ZERO
    for person in case.taxpayers:
        sources = tuple(source for source in case.sources if source.taxpayer_id == person.id)
        prefixes = (f"tp.{person.id}.", "hh.", "child.", *(f"src.{source.id}." for source in sources))
        alone = Assessment(
            year=case.year,
            filing="separate",
            taxpayers=(person,),
            children=case.children,
            child_links=tuple(link for link in case.child_links if link.taxpayer_id == person.id),
            sources=sources,
            facts=(
                *(fact for fact in case.facts if fact.key.startswith(prefixes)),
                # The other parent pays taxes here as well, else there would be no joint return.
                *(
                    Fact(
                        key=f"link.{child.id}.{person.id}.other_parent_full_share", value=False, origin="user"
                    )
                    for child in case.children
                ),
                Fact(key="hh.separate_expenses_halved", value=True, origin="user"),
            ),
        )
        balance = Engine(alone, trace=False).value("balance")
        if balance.status > Status.PLACEHOLDER:
            return unknown
        total = total + balance.value.total
    return {"difference": _about(total - joint)}


def saving(session: Session, row: AssessmentRow, asked: list[tuple[str, str]]) -> dict[str, Any]:
    """What the entries `asked` (advice id and person or "hh") are worth, once the case has a result."""
    case = _Case(session, row)
    balance = case.balance(case.engine)
    if balance is None:
        return {
            "worth": {},
            "work": {},
            "couple": None,
            "rate": None,
            "burden": None,
            "capital": None,
            "special": None,
        }
    advice = load_advice(row.year)
    worth = {f"{name}@{owner}": case.worth(advice[name][0], owner) for name, owner in asked if name in advice}
    work = {person: case.work_costs(person) for person in case.case.taxpayer_ids()}
    rate = case.per_step(STEP)
    return {
        "rate": None if rate is None else _about(rate),
        "burden": case.burden(),
        "capital": case.capital(),
        "special": case.special(),
        "worth": worth,
        "work": {person: costs for person, costs in work.items() if costs},
        "couple": couple(case.case, balance),
    }
