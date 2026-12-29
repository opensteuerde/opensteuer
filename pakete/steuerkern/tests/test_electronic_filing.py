"""Duty to send the return electronically: § 25 Abs. 4 EStG, § 60 Abs. 4 EStDV, § 13a Abs. 3 Satz 4 EStG."""

from __future__ import annotations

from typing import Any

import pytest
from builders import build, salaried, value


def duty(kind: str | None, wages: int | None, **facts: Any) -> bool:
    given = {"tp.a.birth_date": "1990-01-01", **facts}
    other = (("b1", "a", kind),) if kind else ()
    if wages is None:
        case = build(facts=given, other_sources=other)
    else:
        case = salaried(wages, facts={"src.s1.tax_class": "1", **given}, other_sources=other)
    result = value(case, "electronic_filing")
    assert result.status == 0, result.missing
    return result.value


@pytest.mark.parametrize(
    ("kind", "wages", "facts", "expected"),
    [
        (None, 40000, {}, False),
        # Self-employed alone, also with a loss.
        ("self_employed", None, {"src.b1.profit": "30000"}, True),
        ("business", None, {"src.b1.profit": "-500"}, True),
        # Beside wages above 410 EUR: § 46 Abs. 2 Nr. 1, which is not among Nr. 2 to 8.
        ("self_employed", 40000, {"src.b1.profit": "5000"}, True),
        # Beside wages up to 410 EUR: an application, Nr. 8.
        ("self_employed", 40000, {"src.b1.profit": "300"}, False),
        # Class VI: Nr. 2, whatever the profit is.
        ("self_employed", 40000, {"src.b1.profit": "5000", "src.s1.tax_class": "6"}, False),
        # The cash accounting has a duty of its own.
        ("self_employed", 40000, {"src.b1.cash_accounting": True}, True),
        ("agriculture", 40000, {"src.b1.farm_average_rate": True}, True),
    ],
)
def test_duty(kind: str | None, wages: int | None, facts: dict[str, Any], expected: bool) -> None:
    assert duty(kind, wages, **facts) is expected


def test_a_missing_tax_class_leaves_the_duty_open() -> None:
    case = salaried(
        40000,
        facts={"src.b1.profit": "5000"},
        other_sources=(("b1", "a", "self_employed"),),
    )
    result = value(case, "electronic_filing")
    assert result.status.label == "incomplete"
    assert "src.s1.tax_class" in result.missing
