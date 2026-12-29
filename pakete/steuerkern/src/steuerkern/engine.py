"""Calculation graph (ADR-0001).

A node is a pure function registered with `@node`. It reads other nodes, facts and parameters through
the `Calc` handle it receives; the engine records every read, so the derivation (Herleitung) of each
value lists its inputs, facts with origin, parameters with review state, the citation and the version.

Nodes belong to an entity kind ("assessment", "taxpayer", "child", "source") and are evaluated once per
entity and calculation context. A context (e.g. "surcharge" for § 51a Abs. 2 EStG or
"without_child_allowance" for the § 31 comparison) is passed down to every node read below it, unless a
node asks for another context explicitly. Results are memoised per (node, entity, context).

Every result has a status: complete, placeholder (an estimate went in), incomplete (a fact is missing or
conflicting) or unsupported (the case needs a rule this version does not have). The worst status of all
inputs wins. A missing fact is never silently 0: a node must say `default=` when the law gives one.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import IntEnum
from typing import Any

from steuerkern.geld import Euro
from steuerkern.model import Assessment, FactValue, ResolvedFact, resolve_facts
from steuerkern.parameters import Parameter, Parameters, ParameterValue, load_parameters
from steuerkern.regeln import RegelJahr, lade_regeljahr

__all__ = [
    "CONTEXTS",
    "Calc",
    "Engine",
    "Evaluated",
    "NodeDef",
    "NotSupported",
    "Refusal",
    "Registry",
    "Status",
    "Step",
    "node",
    "registry",
]

ENTITY_KINDS = ("assessment", "taxpayer", "child", "source")

CONTEXTS = {
    "assessment": "Tax assessment (Festsetzung)",
    "surcharge": "Base for surcharges, § 51a Abs. 2 EStG (always with child allowances)",
    "without_child_allowance": "Comparison without child allowances, § 31 EStG",
    "capital_flat": "Variant with capital income at the special rate, § 32d Abs. 1 EStG (Günstigerprüfung)",
    "capital_flat_surcharge": "Surcharge base of the variant capital_flat",
    "capital_tariff": "Variant with capital income at the tariff, § 32d Abs. 6 EStG (Günstigerprüfung)",
    "capital_tariff_surcharge": "Surcharge base of the variant capital_tariff",
}


class Status(IntEnum):
    """Ordered: a higher value is worse and wins when inputs are combined."""

    COMPLETE = 0
    PLACEHOLDER = 1
    INCOMPLETE = 2
    UNSUPPORTED = 3

    @property
    def label(self) -> str:
        return self.name.lower()


@dataclass(frozen=True, slots=True)
class Refusal:
    """Why a case is refused (docs/app/refusal-reasons.md).

    `code` is stable, the app has a German text for each. `detail` is English, for developers and logs; it
    names keys and entity ids, never values of the person. `fact` is the key of the answer that caused the
    refusal, if the engine knows it, and `entity` the id of the person, child or source it is about.
    """

    code: str
    detail: str
    fact: str | None = None
    entity: str | None = None


class NotSupported(Exception):
    """The case needs a rule this version does not implement; raised inside a node."""

    def __init__(self, code: str, detail: str, fact: str | None = None, entity: str | None = None) -> None:
        super().__init__(detail)
        self.refusal = Refusal(code, detail, fact, entity)


class _Stop(Exception):
    """Internal: a read failed (missing fact, conflict, incomplete or unsupported input)."""

    def __init__(self, status: Status, missing: Iterable[str] = (), refusal: Refusal | None = None) -> None:
        super().__init__(refusal.detail if refusal else ", ".join(missing))
        self.status = status
        self.missing = tuple(missing)
        self.refusal = refusal


@dataclass(frozen=True, slots=True)
class NodeDef:
    name: str
    func: Callable[[Calc], Any]
    entity: str
    citation: str
    since: int | None
    until: int | None
    doc: str

    def valid_for(self, year: int) -> bool:
        return (self.since is None or year >= self.since) and (self.until is None or year <= self.until)


class Registry:
    def __init__(self) -> None:
        self._nodes: dict[str, list[NodeDef]] = {}

    def add(self, definition: NodeDef) -> None:
        versions = self._nodes.setdefault(definition.name, [])
        for other in versions:
            if other.entity != definition.entity:
                raise ValueError(f"Node {definition.name}: all versions need the same entity kind")
            lower = max(other.since or 0, definition.since or 0)
            upper = min(other.until or 9999, definition.until or 9999)
            if lower <= upper:
                raise ValueError(f"Node {definition.name}: versions overlap")
        versions.append(definition)

    def resolve(self, name: str, year: int) -> NodeDef:
        versions = self._nodes.get(name)
        if not versions:
            raise KeyError(f"Unknown node {name}")
        for definition in versions:
            if definition.valid_for(year):
                return definition
        raise NotSupported("year_without_rule", f"Node {name} has no version for {year}")

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._nodes))


registry = Registry()


def node(
    name: str,
    *,
    citation: str,
    entity: str = "assessment",
    since: int | None = None,
    until: int | None = None,
    target: Registry | None = None,
) -> Callable[[Callable[[Calc], Any]], Callable[[Calc], Any]]:
    """Registers a node function. `since`/`until` bound the assessment years of this version."""
    if entity not in ENTITY_KINDS:
        raise ValueError(f"Unknown entity kind {entity}")

    def register(func: Callable[[Calc], Any]) -> Callable[[Calc], Any]:
        (target or registry).add(
            NodeDef(name, func, entity, citation, since, until, (func.__doc__ or "").strip())
        )
        return func

    return register


@dataclass(frozen=True, slots=True)
class Ref:
    name: str
    entity_id: str | None
    context: str

    def __str__(self) -> str:
        where = f"[{self.entity_id}]" if self.entity_id else ""
        suffix = "" if self.context == "assessment" else f"@{self.context}"
        return f"{self.name}{where}{suffix}"


@dataclass(frozen=True, slots=True)
class Evaluated:
    value: Any
    status: Status
    missing: tuple[str, ...] = ()
    refusal: Refusal | None = None

    @property
    def reason(self) -> str | None:
        """English detail of the refusal."""
        return self.refusal.detail if self.refusal else None


@dataclass(slots=True)
class Step:
    """Derivation of one node value."""

    ref: Ref
    value: Any
    status: Status
    citation: str
    since: int | None
    inputs: list[Ref] = field(default_factory=list)
    facts: list[tuple[str, str]] = field(default_factory=list)
    parameters: list[tuple[str, str, bool]] = field(default_factory=list)
    missing: tuple[str, ...] = ()
    refusal: Refusal | None = None


_NO_DEFAULT: Any = object()


class Calc:
    """Handle passed to a node function: entity, year, context and recorded reads."""

    def __init__(self, engine: Engine, ref: Ref, definition: NodeDef) -> None:
        self._engine = engine
        self.ref = ref
        self.definition = definition
        self.status = Status.COMPLETE
        self.inputs: list[Ref] = []
        self.facts: list[tuple[str, str]] = []
        self.parameters: list[tuple[str, str, bool]] = []

    # -- position -------------------------------------------------------------------------------------
    @property
    def year(self) -> int:
        return self._engine.assessment.year

    @property
    def entity_id(self) -> str:
        if self.ref.entity_id is None:
            raise ValueError(f"Node {self.ref.name} has no entity")
        return self.ref.entity_id

    @property
    def context(self) -> str:
        return self.ref.context

    @property
    def assessment(self) -> Assessment:
        return self._engine.assessment

    @property
    def tariff(self) -> RegelJahr:
        return self._engine.tariff

    def _worsen(self, status: Status) -> None:
        self.status = max(self.status, status)

    # -- reads ----------------------------------------------------------------------------------------
    def get(self, name: str, entity_id: str | None = None, context: str | None = None) -> Any:
        """Value of another node. Same-kind entity defaults to the current one."""
        target_kind = self._engine.registry.resolve(name, self.year).entity
        if target_kind == "assessment":
            entity_id = None
        elif entity_id is None:
            if target_kind != self.definition.entity:
                raise ValueError(f"{self.ref.name} reads {name} ({target_kind}) without an entity id")
            entity_id = self.ref.entity_id
        ref = Ref(name, entity_id, context or self.ref.context)
        self.inputs.append(ref)
        result = self._engine.evaluate(ref)
        if result.status >= Status.INCOMPLETE:
            raise _Stop(result.status, result.missing, result.refusal)
        self._worsen(result.status)
        return result.value

    def _fact(self, key: str, default: Any) -> FactValue | None:
        resolved: ResolvedFact | None = self._engine.facts.get(key)
        if resolved is None:
            if default is _NO_DEFAULT:
                raise _Stop(Status.INCOMPLETE, (key,))
            self.facts.append((key, "default"))
            return default
        if resolved.conflict:
            raise _Stop(Status.INCOMPLETE, (f"{key} (conflicting values)",))
        self.facts.append((key, resolved.origin or ""))
        if resolved.origin == "estimate":
            self._worsen(Status.PLACEHOLDER)
        return resolved.value

    def amount(self, key: str, default: Euro | None = _NO_DEFAULT) -> Euro:
        value = self._fact(key, default)
        if isinstance(value, Euro):
            return value
        if isinstance(value, bool) or not isinstance(value, str | Decimal):
            raise _Stop(Status.INCOMPLETE, (f"{key} (not an amount)",))
        return Euro(value)

    def number(self, key: str, default: Decimal | None = _NO_DEFAULT) -> Decimal:
        value = self._fact(key, default)
        if isinstance(value, bool) or not isinstance(value, str | Decimal | int):
            raise _Stop(Status.INCOMPLETE, (f"{key} (not a number)",))
        return Decimal(value)

    def flag(self, key: str, default: bool | None = _NO_DEFAULT) -> bool:
        value = self._fact(key, default)
        if not isinstance(value, bool):
            raise _Stop(Status.INCOMPLETE, (f"{key} (not yes/no)",))
        return value

    def text(self, key: str, default: str | None = _NO_DEFAULT) -> str:
        value = self._fact(key, default)
        if not isinstance(value, str):
            raise _Stop(Status.INCOMPLETE, (f"{key} (not a text)",))
        return value

    def day(self, key: str, default: date | None = _NO_DEFAULT) -> date:
        value = self._fact(key, default)
        if isinstance(value, str):
            try:
                value = date.fromisoformat(value)
            except ValueError:
                raise _Stop(Status.INCOMPLETE, (f"{key} (not a date)",)) from None
        if not isinstance(value, date):
            raise _Stop(Status.INCOMPLETE, (f"{key} (not a date)",))
        return value

    def has_fact(self, key: str) -> bool:
        return key in self._engine.facts

    def param(self, key: str) -> ParameterValue:
        """Statutory parameter `<topic>.<name>` of the assessment year."""
        parameter: Parameter = self._engine.parameters.get(key)
        self.parameters.append((key, str(parameter.value), parameter.checked))
        self._engine.parameters_used[key] = parameter.checked
        return parameter.value

    def param_amount(self, key: str) -> Euro:
        value = self.param(key)
        if not isinstance(value, Decimal):
            raise TypeError(f"Parameter {key} is not a single amount")
        return Euro(value)

    def param_number(self, key: str) -> Decimal:
        value = self.param(key)
        if not isinstance(value, Decimal):
            raise TypeError(f"Parameter {key} is not a single number")
        return value

    def unsupported(self, code: str, detail: str, fact: str | None = None) -> NotSupported:
        """Use as `raise c.unsupported("some_code", "English detail", "key.of.the_answer")`, see `Refusal`."""
        return NotSupported(code, detail, fact, self.ref.entity_id)


class Engine:
    """Evaluates nodes for one assessment; one instance per calculation."""

    def __init__(
        self,
        assessment: Assessment,
        *,
        parameters: Parameters | None = None,
        tariff: RegelJahr | None = None,
        trace: bool = True,
        nodes: Registry | None = None,
    ) -> None:
        self.assessment = assessment
        self.parameters = parameters if parameters is not None else load_parameters(assessment.year)
        self.tariff = tariff if tariff is not None else lade_regeljahr(assessment.year)
        if self.parameters.year != assessment.year or self.tariff.jahr != assessment.year:
            raise ValueError("Parameters and tariff must belong to the assessment year")
        self.registry = nodes or registry
        self.facts = resolve_facts(assessment.facts)
        self.trace = trace
        self.steps: dict[Ref, Step] = {}
        self.parameters_used: dict[str, bool] = {}
        self._memo: dict[Ref, Evaluated] = {}
        self._stack: list[Ref] = []

    def _check_entity(self, ref: Ref, kind: str) -> None:
        known = {
            "assessment": {None},
            "taxpayer": set(self.assessment.taxpayer_ids()),
            "child": set(self.assessment.child_ids()),
            "source": {s.id for s in self.assessment.sources},
        }[kind]
        if ref.entity_id not in known:
            raise ValueError(f"{ref}: entity {ref.entity_id!r} is not a {kind} of this assessment")
        if ref.context not in CONTEXTS:
            raise ValueError(f"{ref}: unknown context {ref.context}")

    def evaluate(self, ref: Ref) -> Evaluated:
        if ref in self._memo:
            return self._memo[ref]
        if ref in self._stack:
            cycle = " -> ".join(str(r) for r in [*self._stack, ref])
            raise RuntimeError(f"Cycle in the calculation graph: {cycle}")
        try:
            definition = self.registry.resolve(ref.name, self.assessment.year)
        except NotSupported as error:
            result = Evaluated(None, Status.UNSUPPORTED, refusal=error.refusal)
            self._memo[ref] = result
            return result
        self._check_entity(ref, definition.entity)
        calc = Calc(self, ref, definition)
        self._stack.append(ref)
        try:
            value = definition.func(calc)
            result = Evaluated(value, calc.status)
        except _Stop as stop:
            result = Evaluated(None, stop.status, stop.missing, stop.refusal)
        except NotSupported as error:
            result = Evaluated(None, Status.UNSUPPORTED, refusal=error.refusal)
        finally:
            self._stack.pop()
        self._memo[ref] = result
        if self.trace:
            self.steps[ref] = Step(
                ref=ref,
                value=result.value,
                status=result.status,
                citation=definition.citation,
                since=definition.since,
                inputs=calc.inputs,
                facts=calc.facts,
                parameters=calc.parameters,
                missing=result.missing,
                refusal=result.refusal,
            )
        return result

    def value(self, name: str, entity_id: str | None = None, context: str = "assessment") -> Evaluated:
        return self.evaluate(Ref(name, entity_id, context))

    def derivation(self, name: str, entity_id: str | None = None, context: str = "assessment") -> list[Step]:
        """All steps below one node, depth first, each once."""
        seen: set[Ref] = set()
        ordered: list[Step] = []

        def walk(ref: Ref) -> None:
            if ref in seen or ref not in self.steps:
                return
            seen.add(ref)
            step = self.steps[ref]
            for child in step.inputs:
                walk(child)
            ordered.append(step)

        self.value(name, entity_id, context)
        walk(Ref(name, entity_id, context))
        return ordered
