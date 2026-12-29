"""Engine mechanics with a private registry (no real tax nodes)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from builders import build
from steuerkern.engine import Calc, Engine, NodeDef, NotSupported, Registry, Status, node
from steuerkern.geld import Euro
from steuerkern.model import Fact


def _engine(registry: Registry, **kwargs) -> Engine:
    return Engine(build(**kwargs), nodes=registry)


def test_missing_fact_is_incomplete_and_propagates() -> None:
    registry = Registry()

    @node("base", entity="taxpayer", citation="test", target=registry)
    def base(c: Calc) -> Euro:
        return c.amount("tp.a.wage")

    @node("derived", citation="test", target=registry)
    def derived(c: Calc) -> Euro:
        return c.get("base", "a") + Euro(1)

    result = _engine(registry).value("derived")
    assert result.status == Status.INCOMPLETE
    assert result.missing == ("tp.a.wage",)
    assert result.value is None


def test_default_is_recorded_and_complete() -> None:
    registry = Registry()

    @node("opt", citation="test", target=registry)
    def opt(c: Calc) -> Euro:
        return c.amount("hh.donations", Euro(0))

    engine = _engine(registry)
    assert engine.value("opt").status == Status.COMPLETE
    assert engine.steps[next(iter(engine.steps))].facts == [("hh.donations", "default")]


def test_estimate_origin_gives_placeholder_that_propagates() -> None:
    registry = Registry()

    @node("base", citation="test", target=registry)
    def base(c: Calc) -> Euro:
        return c.amount("hh.donations")

    @node("derived", citation="test", target=registry)
    def derived(c: Calc) -> Euro:
        return c.get("base")

    result = _engine(registry, facts={"hh.donations": "10"}, origins={"hh.donations": "estimate"}).value(
        "derived"
    )
    assert result.status == Status.PLACEHOLDER
    assert result.value == Euro(10)


def test_conflicting_facts_are_incomplete() -> None:
    registry = Registry()

    @node("base", citation="test", target=registry)
    def base(c: Calc) -> Euro:
        return c.amount("hh.donations")

    assessment = build().model_copy(
        update={
            "facts": (
                Fact(key="hh.donations", value="10", origin="user"),
                Fact(key="hh.donations", value="20", origin="user"),
            )
        }
    )
    result = Engine(assessment, nodes=registry).value("base")
    assert result.status == Status.INCOMPLETE
    assert "conflicting" in result.missing[0]


def test_higher_priority_origin_wins_without_conflict() -> None:
    registry = Registry()

    @node("base", citation="test", target=registry)
    def base(c: Calc) -> Euro:
        return c.amount("hh.donations")

    assessment = build().model_copy(
        update={
            "facts": (
                Fact(key="hh.donations", value="99", origin="estimate"),
                Fact(key="hh.donations", value="10", origin="user"),
            )
        }
    )
    result = Engine(assessment, nodes=registry).value("base")
    assert (result.status, result.value) == (Status.COMPLETE, Euro(10))


def test_not_supported_propagates_as_unsupported_with_reason() -> None:
    registry = Registry()

    @node("hard", citation="test", target=registry)
    def hard(c: Calc) -> Euro:
        raise c.unsupported("some_code", "too hard")

    @node("derived", citation="test", target=registry)
    def derived(c: Calc) -> Euro:
        return c.get("hard")

    result = _engine(registry).value("derived")
    assert result.status == Status.UNSUPPORTED
    assert result.reason == "too hard"


def test_memo_computes_once_per_context() -> None:
    registry = Registry()
    calls: list[str] = []

    @node("shared", citation="test", target=registry)
    def shared(c: Calc) -> Euro:
        calls.append(c.context)
        return Euro(1)

    @node("left", citation="test", target=registry)
    def left(c: Calc) -> Euro:
        return c.get("shared")

    @node("right", citation="test", target=registry)
    def right(c: Calc) -> Euro:
        return c.get("shared") + c.get("shared", context="surcharge")

    @node("top", citation="test", target=registry)
    def top(c: Calc) -> Euro:
        return c.get("left") + c.get("right")

    engine = _engine(registry)
    assert engine.value("top").value == Euro(3)
    assert sorted(calls) == ["assessment", "surcharge"]


def test_context_is_passed_down_to_nested_reads() -> None:
    registry = Registry()

    @node("leaf", citation="test", target=registry)
    def leaf(c: Calc) -> Euro:
        return Euro(7) if c.context == "without_child_allowance" else Euro(1)

    @node("middle", citation="test", target=registry)
    def middle(c: Calc) -> Euro:
        return c.get("leaf")

    engine = _engine(registry)
    assert engine.value("middle").value == Euro(1)
    assert engine.value("middle", context="without_child_allowance").value == Euro(7)


def test_cycle_raises_runtime_error() -> None:
    registry = Registry()

    @node("one", citation="test", target=registry)
    def one(c: Calc) -> Euro:
        return c.get("two")

    @node("two", citation="test", target=registry)
    def two(c: Calc) -> Euro:
        return c.get("one")

    with pytest.raises(RuntimeError, match="Cycle"):
        _engine(registry).value("one")


def test_version_selection_by_year() -> None:
    registry = Registry()

    @node("rate", citation="old", until=2025, target=registry)
    def old(c: Calc) -> Euro:
        return Euro(1)

    @node("rate", citation="new", since=2026, target=registry)
    def new(c: Calc) -> Euro:
        return Euro(2)

    assert _engine(registry, year=2026).value("rate").value == Euro(2)
    assert _engine(registry, year=2025).value("rate").value == Euro(1)
    assert registry.resolve("rate", 2026).citation == "new"


def test_year_without_version_is_unsupported() -> None:
    registry = Registry()

    @node("rate", citation="old", until=2025, target=registry)
    def old(c: Calc) -> Euro:
        return Euro(1)

    result = _engine(registry, year=2026).value("rate")
    assert result.status == Status.UNSUPPORTED
    assert "no version for 2026" in (result.reason or "")


def test_overlapping_versions_and_changed_entity_are_rejected() -> None:
    registry = Registry()
    definition = NodeDef("rate", lambda c: Euro(1), "assessment", "t", None, 2026, "")
    registry.add(definition)
    with pytest.raises(ValueError, match="overlap"):
        registry.add(NodeDef("rate", lambda c: Euro(1), "assessment", "t", 2026, None, ""))
    with pytest.raises(ValueError, match="entity kind"):
        registry.add(NodeDef("rate", lambda c: Euro(1), "taxpayer", "t", 2027, None, ""))


def test_parameter_recording_with_checked_flag() -> None:
    registry = Registry()

    @node("lump", citation="test", target=registry)
    def lump(c: Calc) -> Euro:
        return c.param_amount("employment.employee_lump_sum")

    engine = _engine(registry)
    assert engine.value("lump").value == Euro(1230)
    assert engine.steps[next(iter(engine.steps))].parameters == [
        ("employment.employee_lump_sum", "1230", True)
    ]


def test_unchecked_parameter_is_recorded_as_unchecked() -> None:
    registry = Registry()
    engine = _engine(registry)
    original = engine.parameters.items["employment.employee_lump_sum"]
    engine.parameters.items["employment.employee_lump_sum"] = type(original)(
        key=original.key,
        value=original.value,
        unit=original.unit,
        citation=original.citation,
        source=original.source,
        checked=False,
    )

    @node("lump", citation="test", target=registry)
    def lump(c: Calc) -> Euro:
        return c.param_amount("employment.employee_lump_sum")

    engine.value("lump")
    assert engine.steps[next(iter(engine.steps))].parameters[0][2] is False


def test_unknown_entity_id_and_context_raise() -> None:
    registry = Registry()

    @node("base", entity="taxpayer", citation="test", target=registry)
    def base(c: Calc) -> Euro:
        return Euro(1)

    engine = _engine(registry)
    with pytest.raises(ValueError, match="not a taxpayer"):
        engine.value("base", "nobody")
    with pytest.raises(ValueError, match="unknown context"):
        engine.value("base", "a", context="nonsense")


def test_derivation_lists_inputs_before_results() -> None:
    registry = Registry()

    @node("leaf", citation="leaf", target=registry)
    def leaf(c: Calc) -> Euro:
        return Euro(1)

    @node("top", citation="top", target=registry)
    def top(c: Calc) -> Euro:
        return c.get("leaf")

    steps = _engine(registry).derivation("top")
    assert [s.citation for s in steps] == ["leaf", "top"]


def test_node_raising_not_supported_directly_is_caught() -> None:
    registry = Registry()

    @node("raw", citation="test", target=registry)
    def raw(c: Calc) -> Decimal:
        raise NotSupported("some_code", "raw")

    assert _engine(registry).value("raw").status == Status.UNSUPPORTED
