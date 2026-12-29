"""Progression clause (§ 32b EStG) and its link to the mandatory assessment (synthetic)."""

from __future__ import annotations

from builders import couple, euro, person, salaried, single, value
from steuerkern.engine import Engine


def test_elterngeld_with_wages_adds_the_full_amount() -> None:
    # Wages use the lump sum 1,230 in full, nothing unused: progression amount = Elterngeld 12,000.
    assessment = single(30000, facts={"tp.a.benefit_parental": "12000"})
    assert euro(assessment, "progression_amount") == 12000


def test_unused_employee_lump_sum_reduces_the_amount() -> None:
    # No wages: the whole lump sum 1,230 is unused: 12,000 - 1,230 = 10,770.
    assessment = person(facts={"tp.a.benefit_parental": "12000"})
    assert euro(assessment, "progression_amount") == 10770


def test_partly_used_lump_sum() -> None:
    # Wages 800: lump sum used 800 (at most the wages), unused 430; Arbeitslosengeld 5,000 -> 4,570.
    assessment = salaried(
        800,
        facts={
            "tp.a.benefit_unemployment": "5000",
            "src.s1.wage_tax": "0",
            "src.s1.tax_class": "1",
            "tp.a.church_member": False,
        },
    )
    assert euro(assessment, "progression_amount") == 4570


def test_small_benefit_is_fully_covered_by_the_lump_sum() -> None:
    assessment = person(facts={"tp.a.benefit_sickness": "1000"})
    assert euro(assessment, "progression_amount") == 0


def test_special_rate_tax() -> None:
    # Taxable 30,000, progression amount 12,000: tariff(42,000) = 7,849; rate 7,849 / 42,000 = 18.6880...%,
    # cut to 18.6880 %; 30,000 x 18.6880 % = 5,606.40, cut to 5,606 (instead of 4,217 without benefit).
    assessment = single(30000, facts={"tp.a.benefit_parental": "12000"})
    assert euro(assessment, "tariff_tax") == 5606


def test_special_rate_official_examples() -> None:
    # EStH 2025 H 32b (splitting): 40,000 + 10,000 benefits: tax on 50,000 = 5,854 = 11.7080 % -> 4,683.
    # 27,000 + 10,000: tax on 37,000 = 2,540 = 6.8648 % -> 1,853.496 -> 1,853.
    def joint(taxable: int):
        return couple(taxable + 1230 + 72, 0, facts={"tp.b.benefit_unemployment": "11230"}, year=2025)

    assert euro(joint(40000), "progression_amount") == 10000
    assert euro(joint(40000), "tariff_tax") == 4683
    assert euro(joint(27000), "tariff_tax") == 1853


def test_no_tax_when_taxable_income_is_zero() -> None:
    assessment = person(facts={"tp.a.benefit_parental": "12000"})
    assert euro(assessment, "tariff_tax") == 0


def test_mandatory_assessment_with_benefits_above_410() -> None:
    above = single(30000, facts={"tp.a.benefit_parental": "411"})
    below = single(30000, facts={"tp.a.benefit_parental": "410"})
    assert value(above, "assessment_reason").value.numbers == ("1",)
    assert value(below, "assessment_reason").value.kind == "application"


def test_negative_benefit_is_not_supported() -> None:
    engine = Engine(single(30000, facts={"tp.a.benefit_parental": "-1"}))
    assert engine.value("progression_amount").status.label == "unsupported"


def test_joint_only_one_spouse_has_benefits() -> None:
    # Spouse b has Elterngeld 5,000 and no wages (unused lump sum 1,230): amount 3,770; spouse a has none.
    assessment = couple(40000, 0, facts={"tp.b.benefit_parental": "5000"})
    assert euro(assessment, "progression_amount") == 3770
