"""Synthetic families with capital income, private sales, pensions and benefits, end to end (2026).

All persons are invented. Tariff values: 12,734 -> 55; 30,000 -> 4,217; 30,036 - 36 ... see each case.
The multi-year family uses synthetic years 2027 and 2028 (copies of 2026, NOT LAW), like tests/test_years.py.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from builders import build, person, single
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro
from steuerkern.model import Claim
from steuerkern.regeln import regelverzeichnis
from steuerkern.years import calculate_years


def test_family_saver_with_funds() -> None:
    # Wage 31,266 -> taxable 30,000, tax 4,217 (withheld 4,217). Capital: equity fund 4,000 x 70 % = 2,800
    # plus interest 700 = 3,500 - 1,000 allowance = 2,500 x 25 % = 625 flat tax (withheld by the bank,
    # with soli 34.37). Assessed 4,217 + 625 = 4,842; wage tax and bank tax cover it: income tax balance 0.
    assessment = single(
        30000,
        wage_tax="4217",
        facts={
            "tp.a.cap_fund_equity": "4000",
            "tp.a.cap_other": "700",
            "tp.a.capital_tax_withheld": "625",
            "tp.a.capital_soli_withheld": "34.37",
        },
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["capital_flat_tax"] == Euro("625")
    assert result.values["assessed_income_tax"] == Euro("4842")
    assert result.values["balance"].income_tax == Euro("0")
    # Soli: the tariff part 4,217 is below the Freigrenze (0), but the flat tax always bears 5.5 % (§ 3 Abs. 3
    # Satz 2, § 4 Satz 2 SolZG): 625 x 5.5 % = 34.375 -> 34.37; the bank withheld 34.37, balance 0.
    assert result.values["solidarity_surcharge"] == Euro("34.37")
    assert result.values["balance"].solidarity == Euro("0")


@pytest.mark.parametrize(
    ("gain", "taxable", "tax", "balance", "reason"),
    [
        # 999 < 1,000: free; taxable stays 30,000, tax 4,217.
        ("999", "30000", "4217", "0", "application"),
        # 1,500 >= 1,000: taxable 30,000 + 1,500 = 31,500 (sum 31,536 - 36); tax 4,643; balance 426;
        # income without wage tax above 410: mandatory assessment, Nr. 1.
        ("1500", "31500", "4643", "426", "mandatory"),
    ],
)
def test_family_crypto_trader_around_the_limit(
    gain: str, taxable: str, tax: str, balance: str, reason: str
) -> None:
    result = calculate(single(30000, wage_tax="4217", facts={"tp.a.private_sales_gains": gain}))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro(taxable)
    assert result.values["assessed_income_tax"] == Euro(tax)
    assert result.values["balance"].income_tax == Euro(balance)
    assert result.values["assessment_reason"].kind == reason


def test_family_pensioner_couple() -> None:
    # a: statutory since 2018 (76 %), reference annual 33,000 -> exempt 33,000 - 25,080 = 7,920; annual 36,000
    #    -> taxable 28,080 - 102 = 27,978. b: annuity from age 65 (18 %): 6,000 x 18 % = 1,080 - 102 = 978.
    # Sum 28,956; special-expenses lump sum 72 (joint); taxable 28,884; splitting tax 666.
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        other_sources=(("p1", "a", "pension"), ("p2", "b", "pension")),
        facts={
            "tp.a.birth_date": "1955-03-03",
            "tp.b.birth_date": "1957-02-02",
            "tp.a.church_member": False,
            "tp.b.church_member": False,
            "tp.a.health_cost_support": False,
            "tp.b.health_cost_support": False,
            "src.p1.pension_kind": "statutory",
            "src.p1.pension_annual": "36000",
            "src.p1.pension_start_year": 2018,
            "src.p1.pension_reference_annual": "33000",
            "src.p2.pension_kind": "annuity",
            "src.p2.pension_annual": "6000",
            "src.p2.pension_start_age": 65,
        },
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["sum_of_income"] == Euro("28956")
    assert result.values["taxable_income"] == Euro("28884")
    assert result.values["assessed_income_tax"] == Euro("666")
    assert result.values["balance"].income_tax == Euro("666")


def test_family_parent_with_elterngeld() -> None:
    # a: wages 52,000, class 3, wage tax 7,000. b: Elterngeld 14,000, no wages (lump sum unused 1,230).
    # Progression amount 14,000 - 1,230 = 12,770. Sum 50,770 (wages 52,000 - 1,230); special exp 72;
    # taxable 50,698. Tax on 63,468: half 31,734, z = 1.3935: 4,711.22 -> 4,711, doubled 9,422.
    # Rate 9,422 / 63,468 = 14.8452 % (cut); x 50,698 = 7,526.22 -> 7,526 in full euros (H 32b EStH).
    # Balance 7,526 - 7,000 = 526.
    assessment = build(
        filing="joint",
        taxpayers=("a", "b"),
        sources=(("s1", "a"),),
        facts={
            "tp.a.birth_date": "1988-01-01",
            "tp.b.birth_date": "1989-01-01",
            "src.s1.gross_wage": "52000",
            "src.s1.wage_tax": "7000",
            "src.s1.tax_class": "3",
            "tp.a.church_member": False,
            "tp.b.church_member": False,
            "tp.b.health_cost_support": False,
            "tp.b.benefit_parental": "14000",
        },
    )
    result = calculate(assessment)
    assert result.status == Status.COMPLETE
    assert result.values["progression_amount"] == Euro("12770")
    assert result.values["taxable_income"] == Euro("50698")
    assert result.values["tariff_tax"] == Euro("7526")
    assert result.values["balance"].income_tax == Euro("526")


def test_family_tariff_better_than_flat_tax() -> None:
    # Wage taxable 10,734 + interest 3,000 - 1,000 = 2,000 capital: tariff taxable 12,734 -> tax 55;
    # flat tax would be 500 (withheld). With the application the 500 are refunded: 55 - 500 = -445.
    claim = Claim(kind="capital_tariff_check")
    facts = {"tp.a.cap_other": "3000", "tp.a.capital_tax_withheld": "500"}
    with_claim = calculate(single(10734, facts=facts).model_copy(update={"claims": (claim,)}))
    without = calculate(single(10734, facts=facts))
    assert with_claim.values["capital_tax_option"] == "tariff"
    assert with_claim.values["assessed_income_tax"] == Euro("55")
    assert with_claim.values["balance"].income_tax == Euro("-445")
    assert without.values["balance"].income_tax == Euro("0")  # 500 flat tax - 500 withheld


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    """Rule directory with the synthetic years 2027 and 2028, copied from 2026."""
    source = regelverzeichnis()
    shutil.copytree(source / "schema", tmp_path / "schema")
    for year in (2027, 2028):
        target = tmp_path / str(year)
        shutil.copytree(source / "2026", target)
        for file in target.glob("*.yaml"):
            text = file.read_text(encoding="utf-8")
            file.write_text(
                text.replace("year: 2026", f"year: {year}").replace("jahr: 2026", f"jahr: {year}"),
                encoding="utf-8",
            )
    return tmp_path


def test_family_capital_loss_carried_forward_over_years(rules: Path) -> None:
    # 2027: share loss 3,000, no other capital income: taxable 0; pot capital_loss_shares closes at 3,000.
    # 2028: share gain 5,000: 5,000 - 3,000 = 2,000; allowance 1,000 -> taxable 1,000; flat tax 250; pot 0.
    first = person(year=2027, facts={"tp.a.cap_shares": "-3000"})
    second = person(year=2028, facts={"tp.a.cap_shares": "5000"})
    result = calculate_years([first, second], rules_directory=rules)
    year1, year2 = result.results
    assert year1.values["capital_flat_tax"] == Euro("0")
    assert [(c.pot, c.amount) for c in year1.carryforwards or ()] == [("capital_loss_shares", 3000)]
    assert year2.values["capital_taxable"] == Euro("1000")
    assert year2.values["capital_flat_tax"] == Euro("250")
    assert year2.carryforwards == ()
