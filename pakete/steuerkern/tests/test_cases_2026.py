"""Synthetic families for tax year 2026, end to end through `calculate`.

All persons are invented. Taxes follow the 2026 tariff; where a taxable income appears in the BMF
fixtures (tests/daten/bmf-est/2026.json) the tariff value is that record.
"""

from __future__ import annotations

from builders import bmf_record, couple, salaried, single, single_parent
from steuerkern import calculate
from steuerkern.engine import Status
from steuerkern.geld import Euro


def _fixture_tax(taxable: str, *, joint: bool = False) -> Euro:
    return Euro(str(bmf_record(taxable, joint=joint)["expected"]["income"]))


def test_family_single_employee() -> None:
    # Wage 51,266 - 1,230 lump sum - 36 lump sum = 50,000 taxable; BMF: 10,548. Withheld 10,000.
    result = calculate(single(50000, wage_tax="10000"))
    assert result.status == Status.COMPLETE
    assert result.values["taxable_income"] == Euro("50000")
    assert result.values["assessed_income_tax"] == _fixture_tax("50000") == Euro("10548")
    assert result.values["solidarity_surcharge"] == Euro("0")  # below the exemption limit
    assert result.values["balance"].total == Euro("548")


def test_family_joint_two_earners() -> None:
    # Wages 72,532 + 30,000 - 2,532 = 100,000 taxable; BMF splitting 21,096. Withheld 12,000 + 8,000.
    assessment = couple(72532, 30000, facts={"src.s1.wage_tax": "12000", "src.s2.wage_tax": "8000"})
    result = calculate(assessment)
    assert result.values["assessed_income_tax"] == _fixture_tax("100000", joint=True) == Euro("21096")
    assert result.values["balance"].income_tax == Euro("1096")  # 21,096 - 20,000
    assert result.values["assessment_reason"].kind == "mandatory"  # class V


def test_family_single_parent_benefit_better() -> None:
    # Wage 35,526 - 1,230 = 34,296; relief 4,260 -> 30,036; - 36 = 30,000 taxable (class II).
    # Tax 4,217; with allowance 4,878 only 2,883: saving 1,334 < benefit 1,554 -> no allowance.
    result = calculate(single_parent(35526))
    assert result.values["total_income"] == Euro("30036")
    assert result.values["child_allowances"] == Euro("0")
    assert result.values["assessed_income_tax"] == Euro("4217")


def test_family_single_parent_allowance_better_with_soli() -> None:
    # Income 90,000; tax 26,664; with allowance 4,878: taxable 85,122 -> 24,615; saving 2,049 > 1,554.
    # Assessed 24,615 + benefit 1,554 = 26,169; soli 11.9 % of (24,615 - 20,350) = 507.53 on 24,615.
    result = calculate(single_parent(95526))
    assert result.values["taxable_income"] == Euro("85122")
    assert result.values["assessed_income_tax"] == Euro("26169")
    assert result.values["solidarity_surcharge"] == Euro("507.53")


def test_family_two_children_mixed() -> None:
    # Joint, income 87,676 (BMF 16,900). Older child: saving 3,136 > benefit 3,108 -> allowance.
    # Younger child: saving 2,972 < 3,108 -> child benefit. Assessed 13,764 + 3,108 = 16,872.
    facts: dict = {}
    for cid, birth in (("k1", "2015-05-01"), ("k2", "2018-05-01")):
        facts.update({f"child.{cid}.birth_date": birth, f"child.{cid}.child_benefit_months": 12})
        facts[f"link.{cid}.a.other_parent_full_share"] = False
    assessment = couple(
        60208,
        30000,
        facts={**facts, "src.s1.wage_tax": "9000", "src.s2.wage_tax": "3000"},
        children=("k1", "k2"),
        links=(("k1", "a", "own"), ("k2", "a", "own")),
    )
    result = calculate(assessment)
    assert result.values["income"] == Euro("87676")
    assert _fixture_tax("87676", joint=True) == Euro("16900")
    assert result.values["child_allowances"] == Euro("9756")
    assert result.values["assessed_income_tax"] == Euro("16872")
    assert result.values["balance"].income_tax == Euro("4872")  # 16,872 - 12,000


def test_family_high_income_with_soli_and_church() -> None:
    # Taxable 116,603: BMF tax 37,837, soli 2,080.95; church tax NW 9 % of 37,837 = 3,405.33.
    # Withheld: 37,000 tax, 2,000 soli, 3,400 church tax. The 3,400 church tax is a special expense that
    # replaces the 36 lump sum: wage 121,233 - 1,230 - 3,400 = 116,603.
    facts = {
        "src.s1.solidarity_withheld": "2000",
        "src.s1.church_tax_withheld": "3400",
    }
    result = calculate(single(119967, wage_tax="37000", church=(True, "NW"), facts=facts))
    assert result.values["assessed_income_tax"] == Euro("37837")
    assert result.values["solidarity_surcharge"] == Euro("2080.95")
    assert result.values["church_tax"] == Euro("3405.33")
    balance = result.values["balance"]
    assert (balance.income_tax, balance.solidarity, balance.church_tax) == (
        Euro("837"),
        Euro("80.95"),
        Euro("5.33"),
    )


def test_family_church_tax_bw_versus_nrw() -> None:
    # Tax 10,548: BW 8 % = 843.84; NW 9 % = 949.32.
    bw = calculate(single(50000, church=(True, "BW")))
    nw = calculate(single(50000, church=(True, "NW")))
    assert bw.values["church_tax"] == Euro("843.84")
    assert nw.values["church_tax"] == Euro("949.32")


def test_family_household_services() -> None:
    # 20 % of 2,000 (minijob 1,000 -> 200; services 2,000 -> 400; craftsmen 3,000 -> 600) = 1,200.
    facts = {"hh.household_minijob": "1000", "hh.household_services": "2000", "hh.craftsmen_labour": "3000"}
    result = calculate(single(50000, facts=facts))
    assert result.values["household_reduction"] == Euro("1200")
    assert result.values["assessed_income_tax"] == Euro("9348")  # 10,548 - 1,200


def test_family_disability() -> None:
    # GdB 50: lump sum 1,140 (§ 33b). Wage 52,406 - 1,230 - 36 - 1,140 = 50,000 taxable; tax 10,548.
    facts = {"tp.a.disability_degree": "50"}
    result = calculate(
        salaried(
            52406,
            facts={**facts, "src.s1.tax_class": "1", "src.s1.wage_tax": "0", "tp.a.church_member": False},
        )
    )
    assert result.values["extraordinary_burdens"] == Euro("1140")
    assert result.values["taxable_income"] == Euro("50000")
    assert result.values["assessed_income_tax"] == Euro("10548")


def test_family_incomplete_without_wage_tax() -> None:
    result = calculate(salaried(51266, facts={"src.s1.tax_class": "1", "tp.a.church_member": False}))
    assert result.status == Status.INCOMPLETE
    assert result.missing == ("src.s1.wage_tax",)
    assert result.values["assessed_income_tax"] == Euro("10548")  # the tax itself is known
    assert "balance" not in result.values


def test_family_placeholder_from_estimate() -> None:
    result = calculate(single(50000, wage_tax="10000", origins={"src.s1.gross_wage": "estimate"}))
    assert result.status == Status.PLACEHOLDER
    assert result.values["balance"].income_tax == Euro("548")


def test_family_unsupported_foreign_tax() -> None:
    result = calculate(single(50000, facts={"hh.foreign_tax_paid": "100"}))
    assert result.status == Status.UNSUPPORTED
    assert result.unsupported


def test_family_party_donations_with_excess() -> None:
    # Party donations 5,000: 50 % of 3,300 = 1,650 reduction; 1,700 excess is a special expense.
    # Wage 52,930 - 1,230 = 51,700; special expenses 1,700 (> 36) -> taxable 50,000; tax 10,548 - 1,650.
    result = calculate(
        salaried(
            52930,
            facts={
                "src.s1.tax_class": "1",
                "src.s1.wage_tax": "0",
                "tp.a.church_member": False,
                "hh.party_donations": "5000",
            },
        )
    )
    assert result.values["taxable_income"] == Euro("50000")
    assert result.values["party_donation_reduction"] == Euro("1650")
    assert result.values["assessed_income_tax"] == Euro("8898")
