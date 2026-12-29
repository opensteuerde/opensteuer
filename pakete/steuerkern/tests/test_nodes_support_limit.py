"""Sacrifice limit and share per head for maintenance (§ 33a Abs. 1 EStG), BMF letter of 15.10.2025."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from builders import build, child_facts, couple, euro, link_fact, person, salaried, status, value
from steuerkern.model import Claim

D = Decimal
JOB = {"src.s1.wage_tax": "0", "src.s1.tax_class": "1", "tp.a.church_member": False}
NO_TAX = {"hh.support_tax_paid": "0", "hh.support_tax_refunds": "0", "hh.support_former_spouse": False}


def _persons(*persons: dict[str, Any]) -> dict[str, Any]:
    facts: dict[str, Any] = {
        "hh.support_persons": len(persons),
        "hh.support_paid": str(sum(D(p["paid"]) for p in persons)),
    }
    for number, fields in enumerate(persons, start=1):
        fields = {"months": 12, "conditions_met": True, "relation": "other"} | fields
        facts |= {f"hh.support_{number}_{name}": val for name, val in fields.items()}
    return facts


def test_example_1_of_the_letter_self_employed_payer() -> None:
    # 30,000 average profit - 5,000 loss + 1,000 refund - 6,000 insurance - 5,000 prepayments = 15,000 net;
    # 15,000 / 500 = 30 percent, 30 % x 15,000 = 4,500. The profits of the years differ: (33,000 + 27,000 +
    # 30,000) / 3 = 30,000. The loss of the example is from letting; any income counts alike.
    case = person(
        year=2025,
        other_sources=(("b1", "a", "business"),),
        facts={
            "src.b1.profit": "33000",
            "hh.support_profit_previous_1": "27000",
            "hh.support_profit_previous_2": "30000",
            "tp.a.cap_tariff_taxed": "-5000",
            "tp.a.private_basic_health": "6000",
            **NO_TAX,
            "hh.support_tax_paid": "5000",
            "hh.support_tax_refunds": "1000",
            **_persons({"paid": "13296", "insurance": "1200"}),
        },
    )
    assert euro(case, "support_net_income") == D("15000")
    assert euro(case, "support_deduction") == D("4500")


def test_example_2_of_the_letter_partner_in_the_household() -> None:
    # 40,000 - 1,230 - 5,000 + 1,000 - 8,000 - 6,300 = 20,470; two heads: 10,235.
    case = salaried(
        40000,
        year=2025,
        claims=(Claim(kind="waive_loss_carryback"),),
        facts={
            **JOB,
            "src.s1.wage_tax": "6300",
            "src.s1.pension_employee": "8000",
            "tp.a.private_sales_losses": "5000",
            "hh.support_tax_paid": "0",
            "hh.support_tax_refunds": "1000",
            **_persons({"paid": "13296", "insurance": "1200", "relation": "household", "net_income": "0"}),
        },
    )
    assert euro(case, "support_net_income") == D("20470")
    assert euro(case, "support_deduction") == D("10235")


def _with_children(relation: str, **facts: Any):
    return salaried(
        40000,
        year=2025,
        children=("x", "y"),
        links=(("x", "a", "own"), ("y", "a", "own")),
        facts={
            **JOB,
            "src.s1.wage_tax": "6300",
            "src.s1.pension_employee": "7900",
            "tp.a.cap_tariff_taxed": "1000",
            "hh.support_tax_paid": "6000",
            "hh.support_tax_refunds": "0",
            **child_facts("x", "2019-06-10", support_household=relation),
            **child_facts("y", "2010-06-10", support_household=relation),
            **link_fact("x", "a"),
            **link_fact("y", "a"),
            **_persons({"paid": "13296", "insurance": "1200", "relation": "household", "net_income": "0"}),
            **facts,
        },
    )


def test_example_3_of_the_letter_own_children_in_the_household() -> None:
    # 38,770 - 7,900 - 6,300 + 1,000 - 6,000 = 19,570; half of the child benefit 255 x 24 / 2 = 3,060: 22,630.
    # Minimum maintenance: X 5 x 482 + 7 x 554 = 6,288, Y 12 x 649 = 7,788, half of both 7,038.
    # (22,630 - 7,038) / 2 = 7,796.
    assert euro(_with_children("own"), "support_deduction") == D("7796")


def test_children_of_both_partners_count_in_full() -> None:
    # 19,570 + 6,120 - 14,076 = 11,614, half of it 5,807 (Rn. 25).
    assert euro(_with_children("common"), "support_deduction") == D("5807")


def test_children_outside_the_community_do_not_count() -> None:
    # 19,570 / 2 = 9,785.
    assert euro(_with_children("none"), "support_deduction") == D("9785")


def _example_13(**facts: Any):
    # Wages 22,000 + refunds 2,940 + child benefit 3,060 = 28,000 as in the example.
    return salaried(
        22000,
        year=2025,
        children=("k",),
        links=(("k", "a", "own"),),
        facts={
            **JOB,
            "src.s1.wage_tax": "2500",
            "src.s1.pension_employee": "4800",
            "src.s1.other_work_expenses": "4250",
            "hh.support_tax_paid": "0",
            "hh.support_tax_refunds": "2940",
            "hh.support_child_benefit": "3060",
            **child_facts("k", "2015-03-01"),
            **link_fact("k", "a"),
            **_persons({"paid": "2100", "relation": "spouse"}, {"paid": "2100"}, {"paid": "2100"}),
            **facts,
        },
    )


def test_example_13_of_the_letter_on_support_abroad() -> None:
    # 28,000 - 2,500 - 4,800 - 4,250 = 16,450: 32 percent - 5 (wife) - 5 (child) = 22: 3,619 for the parents
    # in law (4,200 paid), the wife without limit: 2,100 + 3,619 = 5,719.
    assert euro(_example_13(), "support_deduction") == D("5719")


def test_a_child_counts_by_month() -> None:
    # Child born in September: 4 months, reduction 5 + 5 x 4/12. (32 - 5 - 1.6667) % x 16,450 = 25.3333 % =
    # 4,167.33 (cut), below the 4,200 paid: 2,100 + 4,167.33.
    case = _example_13(**child_facts("k", "2025-09-15"))
    assert euro(case, "support_deduction") == D("6267.33")


@pytest.mark.parametrize(
    ("net", "former_spouse", "expected"),
    [
        ("499", False, "0"),  # not one full step
        ("20000", False, "8000"),  # 40 percent
        ("20499", False, "8199.60"),  # still 40 percent
        ("30000", False, "12348"),  # 50 percent = 15,000, above the maximum of 12,348 for 2026
        ("20000", True, "7000"),  # 35 percent
    ],
)
def test_limit_by_net_income(net: str, former_spouse: bool, expected: str) -> None:
    case = salaried(
        int(net) + 1230,
        facts={**JOB, **NO_TAX, "hh.support_former_spouse": former_spouse, **_persons({"paid": "20000"})},
    )
    if net == "499":  # wages of 1,729 leave 499
        assert euro(case, "support_net_income") == D("499")
    assert euro(case, "support_deduction") == D(expected)


def test_spouses_count_together_with_capital_income_and_benefits() -> None:
    # 2026: 20,000 - 1,230 + 10,000 - 1,230 = 27,540; capital income 3,000 without the saver allowance,
    # parental allowance 4,000, housing benefit 460 = 35,000; wage tax 1,000, insurance 9,000: 25,000 net.
    # 50 percent - 5 for the spouse = 45: 11,250.
    case = couple(
        20000,
        10000,
        facts={
            "tp.a.cap_other": "3000",
            "tp.b.benefit_parental": "4000",
            "hh.support_own_social_benefits": "460",
            "src.s1.wage_tax": "1000",
            "src.s1.pension_employee": "9000",
            "hh.support_tax_paid": "0",
            "hh.support_tax_refunds": "0",
            **_persons({"paid": "12000"}),
        },
    )
    assert euro(case, "support_net_income") == D("25000")
    assert euro(case, "support_deduction") == D("11250")


def test_tax_free_part_of_a_pension_counts() -> None:
    # Pension 20,000 since 2026: 84 % taxable = 16,800 - 102; tax-free 3,200: net 19,898,
    # 39 percent of it 7,760.22.
    case = person(
        birth="1960-01-01",
        other_sources=(("p1", "a", "pension"),),
        facts={
            "src.p1.pension_kind": "statutory",
            "src.p1.pension_annual": "20000",
            "src.p1.pension_start_year": 2026,
            **NO_TAX,
            **_persons({"paid": "12000"}),
        },
    )
    assert euro(case, "support_net_income") == D("19898")
    assert euro(case, "support_deduction") == D("7760.22")


def test_the_limit_does_not_depend_on_the_assessed_tax() -> None:
    # The assessment itself runs through: the limit reads withheld and paid taxes only.
    assert value(_example_13(), "balance").status.label == "complete"


@pytest.mark.parametrize(
    ("persons", "code"),
    [
        (
            ({"paid": "3000"}, {"paid": "3000", "relation": "household", "net_income": "0"}),
            "support_relations_mixed",
        ),
        (
            ({"paid": "7000", "relation": "household", "net_income": "0", "months": 7},),
            "support_household_part_year",
        ),
    ],
)
def test_refused_cases(persons: tuple[dict[str, Any], ...], code: str) -> None:
    # Net 20,000, per head 10,000; for 7 months at least 5,833.33, which is below the 7,000 paid.
    case = salaried(21230, facts={**JOB, **NO_TAX, **_persons(*persons)})
    result = value(case, "support_deduction")
    assert result.refusal is not None and result.refusal.code == code


def test_part_year_in_the_household_below_the_limit() -> None:
    persons = _persons({"paid": "5000", "relation": "household", "net_income": "0", "months": 7})
    assert euro(salaried(21230, facts={**JOB, **NO_TAX, **persons}), "support_deduction") == D("5000")


def test_missing_answers_are_named() -> None:
    result = value(salaried(30000, facts={**JOB, **_persons({"paid": "3000"})}), "support_deduction")
    assert "hh.support_tax_paid" in result.missing
    case = build(
        taxpayers=("a",),
        other_sources=(("b1", "a", "business"),),
        facts={
            "tp.a.birth_date": "1980-01-01",
            "src.b1.profit": "9000",
            **NO_TAX,
            **_persons({"paid": "3000"}),
        },
    )
    assert status(case, "support_deduction") == "incomplete"
    assert "hh.support_profit_previous_1" in value(case, "support_deduction").missing
