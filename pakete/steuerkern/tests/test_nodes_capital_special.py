"""Insurance payouts, fund units bought before 2009 and capital income of a community (E3j, synthetic)."""

from __future__ import annotations

from typing import Any

import pytest
from builders import build, euro, status, value

POLICY = {
    "items": 1,
    "1_contract_date": "2010-03-01",
    "1_payment_date": "2026-06-01",
    "1_payout": "60000",
    "1_premiums": "40000",
    "1_low_death_cover": False,
}


def _policy(birth: str = "1960-01-01", year: int = 2026, **facts: Any) -> Any:
    policy = {**POLICY, **{key.removeprefix("p_"): val for key, val in facts.items() if key[:2] == "p_"}}
    other = {f"tp.a.{key}": val for key, val in facts.items() if key[:2] != "p_"}
    own = {f"tp.a.insurance_{key}": val for key, val in policy.items()}
    return build(facts={"tp.a.birth_date": birth, **own, **other}, year=year)


def test_half_of_the_gain_at_the_tariff_after_the_saver_allowance() -> None:
    # Gain 20,000, half 10,000, saver allowance 1,000 used here first: 9,000 at the tariff.
    case = _policy(cap_other="500")
    assert euro(case, "capital_tariff_income", "a") == 9000
    assert euro(case, "saver_allowance_used") == 0
    assert euro(case, "capital_taxable") == 500


@pytest.mark.parametrize(
    ("facts", "tariff", "flat"),
    [
        ({"birth": "1970-01-01"}, 0, 20000),  # 56 years old
        # Contracts from 2012: age 62.
        ({"birth": "1964-06-01", "p_1_contract_date": "2013-05-01"}, 10000, 0),
        ({"birth": "1964-06-02", "p_1_contract_date": "2013-05-01"}, 0, 20000),
        ({"birth": "1964-06-02", "p_1_contract_date": "2011-12-31"}, 10000, 0),
        # Twelve years must be over.
        ({"p_1_contract_date": "2014-06-01"}, 0, 20000),
        ({"p_1_contract_date": "2014-05-31"}, 10000, 0),
        ({"p_1_low_death_cover": True}, 0, 20000),
        # 20,000 - 15 % of 8,000
        ({"birth": "1970-01-01", "p_1_fund_part": "8000"}, 0, 18800),
        # A surrender with a loss is an ordinary capital loss.
        ({"birth": "1970-01-01", "p_1_payout": "39000"}, 0, -1000),
        ({"p_1_contract_date": "2004-12-31", "p_1_old_tax_free": True}, 0, 0),
        (
            {"p_1_contract_date": "2004-12-31", "p_1_old_tax_free": False, "p_1_old_interest": "3000"},
            0,
            3000,
        ),
    ],
)
def test_insurance_variants(facts: dict[str, Any], tariff: int, flat: int) -> None:
    result = value(_policy(**facts), "insurance_income", "a").value
    assert (result.tariff.betrag, result.flat.betrag) == (tariff, flat)


@pytest.mark.parametrize(
    "facts",
    [
        {"p_1_bought_or_managed": True},
        {"p_1_fund_part": "8000"},
        {"p_1_payout": "39000"},
        {"p_1_payment_date": "2025-12-30"},
    ],
)
def test_insurance_refused_cases(facts: dict[str, Any]) -> None:
    assert status(_policy(**facts), "insurance_income", "a") == "unsupported"


def test_joint_saver_allowance_for_policies() -> None:
    def case(premiums_a: str, premiums_b: str) -> Any:
        facts: dict[str, Any] = {"tp.a.birth_date": "1960-01-01", "tp.b.birth_date": "1961-01-01"}
        for tid, premiums in (("a", premiums_a), ("b", premiums_b)):
            facts |= {f"tp.{tid}.insurance_{key}": val for key, val in POLICY.items()}
            facts[f"tp.{tid}.insurance_1_premiums"] = premiums
        return build(filing="joint", taxpayers=("a", "b"), facts=facts)

    # Halves 10,000 and 0: the whole 2,000 goes to a.
    assert euro(case("40000", "60000"), "capital_tariff_income", "a") == 8000
    # Halves 1,500 and 900: a uses 1,000 + 100 left by b.
    assert euro(case("57000", "58200"), "capital_tariff_income", "a") == 400
    assert euro(case("57000", "58200"), "capital_tariff_income", "b") == 0


def test_old_fund_units() -> None:
    def case(**facts: Any) -> Any:
        return build(facts={"tp.a.cap_other": "30000", **{f"tp.a.{k}": v for k, v in facts.items()}})

    # 30,000 - 25,000 - 1,000 = 4,000; with 10,000 left 19,000.
    assert euro(case(old_fund_gains="25000", old_fund_allowance_left="100000"), "capital_taxable") == 4000
    assert euro(case(old_fund_gains="25000", old_fund_allowance_left="10000"), "capital_taxable") == 19000
    assert status(case(old_fund_gains="25000"), "capital_taxable") == "incomplete"
    assert status(case(old_fund_gains="-1"), "capital_taxable") == "unsupported"
    too_high = case(old_fund_gains="1", old_fund_allowance_left="100001")
    assert status(too_high, "capital_taxable") == "unsupported"


def test_capital_income_of_a_community() -> None:
    # Interest 3,000 - 1,000 = 2,000; the loss from shares only goes into its pot.
    facts = {"tp.a.cap_community_other": "3000", "tp.a.cap_community_shares": "-500"}
    case = build(facts=facts)
    assert euro(case, "capital_taxable") == 2000
    assert euro(case, "capital_loss_shares_closing", "a") == 500
