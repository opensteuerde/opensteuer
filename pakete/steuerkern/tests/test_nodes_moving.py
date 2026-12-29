"""Moving costs of employees (E3j, synthetic)."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest
from builders import couple, euro, salaried, status

MOVE = {"moving": True, "moving_date": "2026-05-10", "moving_own_dwelling": True}


def _case(year: int = 2026, **facts: Any) -> Any:
    own = {f"src.s1.{key}": val for key, val in {**MOVE, **facts}.items()}
    return salaried(50000, facts=own, year=year)


def test_moving_costs_with_the_lump_sum() -> None:
    # 1,500 + 120 + 900 + tuition min(1,500; 1,286) + 964 + 2 x 643 - 500 = 5,556
    case = _case(
        moving_transport="1500",
        moving_travel="120",
        moving_double_rent="900",
        moving_tuition_children=1,
        moving_child_1_tuition="1500",
        moving_other_persons=2,
        moving_reimbursement="500",
    )
    assert euro(case, "moving_expenses", "a") == 5556
    assert euro(case, "work_expenses", "a") == 5556


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({}, "964"),
        ({"moving_own_dwelling": False, "moving_other_persons": 2}, "193"),
        # (964 + 643) x 1.5 = 2,410.50
        ({"moving_other_persons": 1, "moving_again_within_five_years": True}, "2410.50"),
        ({"moving_other_costs": "1100"}, "1100"),
        ({"moving_other_costs": "300"}, "964"),
        # No lump sum for the end of a double household, only the proven costs.
        ({"moving_double_household": True, "moving_other_costs": "300"}, "300"),
        # Bills paid in the year after the move: the lump sum belongs to 2025.
        ({"moving_date": "2025-12-15", "moving_transport": "700"}, "700"),
        ({"moving_reimbursement": "2000"}, "0"),
        ({"moving": False}, "0"),
    ],
)
def test_lump_sum_variants(facts: dict[str, Any], expected: str) -> None:
    assert euro(_case(**facts), "moving_expenses", "a") == D(expected)


def test_lump_sum_2025() -> None:
    assert euro(_case(2025, moving_date="2025-02-01"), "moving_expenses", "a") == 964


def test_lump_sum_2024_depends_on_the_day_of_the_move() -> None:
    # BMF 21.07.2021: 886 from 1 April 2022 on; BMF 28.12.2023: 964 from 1 March 2024 on.
    assert euro(_case(2024, moving_date="2024-02-29"), "moving_expenses", "a") == 886
    assert euro(_case(2024, moving_date="2024-03-01"), "moving_expenses", "a") == 964


@pytest.mark.parametrize("facts", [{"moving_abroad": True}, {"moving_date": "2024-02-28"}])
def test_refused_moves(facts: dict[str, Any]) -> None:
    assert status(_case(**facts), "moving_expenses", "a") == "unsupported"


def test_each_person_counts_once() -> None:
    both = {f"src.{sid}.{key}": val for sid in ("s1", "s2") for key, val in MOVE.items()}
    assert euro(couple(50000, 40000, facts=both), "moving_expenses", "b") == 964
    counted_twice = couple(50000, 40000, facts={**both, "src.s1.moving_other_persons": 1})
    assert status(counted_twice, "moving_expenses", "a") == "unsupported"


def test_move_in_a_year_with_a_residence_abroad() -> None:
    # The move to Germany itself crosses a border; a second move inside Germany is computed as usual.
    def moved(**facts: Any) -> Any:
        own = {f"src.s1.{key}": val for key, val in {**MOVE, **facts}.items()}
        return salaried(50000, facts={"tp.a.part_year_residence": True, **own})

    assert status(moved(), "moving_expenses", "a") == "incomplete"
    assert status(moved(moving_abroad=True), "moving_expenses", "a") == "unsupported"
    assert euro(moved(moving_abroad=False), "moving_expenses", "a") == 964
