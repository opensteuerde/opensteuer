"""Church tax special cases (E3j): one member, cap, special fee, part of the year (synthetic, VZ 2026)."""

from __future__ import annotations

from decimal import Decimal as D
from typing import Any

import pytest
from builders import couple, euro, single, status

# Couple with wages 60,000 and 42,532: income 58,770 and 41,302, taxable 100,072 - 72 = 100,000, tax 21,096.
# Basic tariff 2026: 58,770: z = 4.0971; (173.10 z + 2397) z + 1034.87 = 13,761.31 -> 13,761;
# 41,302: z = 2.3503: 7,624.72 -> 7,624. Sum 21,385.


def _one_member(state: str, church: str, *, wages: tuple[int, int] = (60000, 42532), **facts: Any) -> Any:
    own = {"tp.a.church_member": True, "tp.a.state": state, "tp.a.church_denomination": church}
    return couple(*wages, facts={**own, **{key.replace("__", "."): val for key, val in facts.items()}})


def _single(state: str, church: str | None = None, taxable: int = 200000, **facts: Any) -> Any:
    own = {f"tp.a.{key}": val for key, val in facts.items()}
    if church:
        own["tp.a.church_denomination"] = church
    return single(taxable, church=(True, state), facts=own)


def test_one_member_pays_on_the_share_of_the_joint_tax() -> None:
    # 21,096 x 13,761 / 21,385 = 13,575.03; 9 % = 1,221.75. Special fee for 100,000 is 540: lower.
    assert euro(_one_member("SN", "ev"), "church_tax") == D("1221.75")
    assert euro(_one_member("NW", "rk"), "church_tax") == D("1221.75")


def test_one_member_in_bavaria_splits_by_the_income() -> None:
    # 21,096 x 58,770 / 100,072 = 12,389.19; 8 % = 991.13.
    assert euro(_one_member("BY", "rk"), "church_tax") == D("991.13")


def test_one_member_without_income_pays_the_special_fee() -> None:
    # Wages of the member 1,230: income 0, no church tax on it. Joint taxable 100,000: fee 540.
    def case(state: str, church: str, **facts: Any) -> Any:
        return _one_member(state, church, wages=(1230, 101302), **facts)

    assert euro(case("SN", "rk", hh__church_fee_special_case=False), "church_tax") == 540
    # Member for 6 months: 540 x 6 / 12 = 270.
    half = {"hh__church_fee_special_case": False, "tp__a__church_months": "6"}
    assert euro(case("SN", "rk", **half), "church_tax") == 270
    assert status(case("SN", "rk"), "church_tax") == "incomplete"
    assert status(case("SN", "rk", hh__church_fee_special_case=True), "church_tax") == "unsupported"
    # The Catholic dioceses in North Rhine-Westphalia levy no such fee.
    assert euro(case("NW", "rk"), "church_tax") == 0


@pytest.mark.parametrize(("state", "church"), [("HE", "ev"), ("HB", "ev"), ("TH", "rk"), ("SN", "other")])
def test_one_member_without_a_source_is_refused(state: str, church: str) -> None:
    assert status(_one_member(state, church), "church_tax") == "unsupported"


def test_one_member_needs_the_denomination() -> None:
    case = couple(60000, 42532, facts={"tp.a.church_member": True, "tp.a.state": "SN"})
    assert status(case, "church_tax") == "incomplete"


def test_one_member_with_capital_income() -> None:
    # Capital 5,000 (a) and 500 (b): allowance of a 1,000 + unused 500 of b, taxable 3,500 for a, 0 for b.
    # Flat tax 875 / (1 + 25 % x 9 %) = 855.74, church tax on it 77.01; plus 1,221.75 = 1,298.76.
    case = _one_member("SN", "ev", tp__a__cap_other="5000", tp__b__cap_other="500")
    assert euro(case, "capital_flat_tax") == D("855.74")
    assert euro(case, "church_tax") == D("1298.76")
    # Income of the spouse without church is taxed at 25 % flat: 4,500 (b) - 2,000 = 2,500: 625.
    other = _one_member("SN", "ev", tp__b__cap_other="4500")
    assert euro(other, "capital_flat_tax") == 625
    assert euro(other, "church_tax") == D("1221.75")
    loss = _one_member("SN", "ev", tp__a__cap_other="5000", tp__b__cap_other="-500")
    assert status(loss, "church_tax") == "unsupported"


def test_automatic_cap() -> None:
    # Taxable 200,000: tax 0.42 x 200,000 - 11,135.63 = 72,864; 9 % = 6,557.76. Cap 3 % = 6,000 (BB),
    # 3.5 % = 7,000 (SN, no effect). In Hesse a cap needs an application to the church.
    assert euro(_single("BB", "ev"), "church_tax") == 6000
    assert euro(_single("SN", "ev"), "church_tax") == D("6557.76")
    assert euro(_single("HE", "rk"), "church_tax") == D("6557.76")


def test_cap_without_a_source_is_refused_only_for_high_incomes() -> None:
    assert status(_single("HB", "ev"), "church_tax") == "unsupported"
    assert status(_single("TH", "rk"), "church_tax") == "unsupported"
    assert status(_single("HB"), "church_tax") == "incomplete"
    # Taxable 100,000: tax 30,864, 9 % = 2,777.76, below 3 % of 100,000: the cap does not matter.
    assert euro(_single("HB", taxable=100000), "church_tax") == D("2777.76")


def test_part_of_the_year() -> None:
    # Taxable 50,000: tax 10,548; 9 % = 949.32. Left the church: 5 months x 1/12 = 395.55.
    assert euro(_single("NW", taxable=50000, church_months="5"), "church_tax") == D("395.55")
    # Moved from NW (4 months, 949.32) to BW (8 months, 843.84): 316.44 + 562.56 = 879.00.
    moved = {"church_months": "8", "church_months_previous_state": "4", "church_previous_state": "NW"}
    assert euro(_single("BW", taxable=50000, **moved), "church_tax") == 879
    too_many = {**moved, "church_months": "9"}
    assert status(_single("BW", taxable=50000, **too_many), "church_tax") == "unsupported"
    with_capital = _single("NW", taxable=50000, church_months="5", cap_other="3000")
    assert status(with_capital, "church_tax") == "unsupported"


def test_couples_of_two_members() -> None:
    # Different churches: each half of 21,096 at 9 %, together 1,898.64; the same for two states with 9 %.
    facts = {"tp.a.church_denomination": "ev", "tp.b.church_denomination": "rk"}
    assert euro(couple(60000, 42532, church=(True, "NW"), facts=facts), "church_tax") == D("1898.64")
    states = couple(60000, 42532, church=(True, "NW"), facts={"tp.b.state": "HE"})
    assert euro(states, "church_tax") == D("1898.64")
    months = couple(60000, 42532, church=(True, "NW"), facts={"tp.b.church_months": "3"})
    assert status(months, "church_tax") == "unsupported"


def test_special_parish_is_refused() -> None:
    assert status(_single("BW", taxable=50000, church_area_special=True), "church_tax") == "unsupported"
