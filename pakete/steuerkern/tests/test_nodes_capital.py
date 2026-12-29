"""Capital income (Anlage KAP / KAP-INV): netting, saver allowance, flat tax, tariff option (synthetic)."""

from __future__ import annotations

from decimal import Decimal

from builders import euro, person, single, status, value, with_carryforwards
from steuerkern import calculate
from steuerkern.model import Claim


def _cap(**facts: object):
    return person(facts={f"tp.a.{key}": val for key, val in facts.items()})


def test_interest_above_allowance_is_taxed_at_25_percent() -> None:
    # 3,000 interest - 1,000 saver allowance = 2,000 taxable; 25 % = 500.
    assessment = _cap(cap_other="3000")
    assert euro(assessment, "capital_taxable") == 2000
    assert euro(assessment, "capital_flat_tax") == 500


def test_interest_below_allowance_is_free() -> None:
    # 800 < 1,000: allowance used 800, taxable 0.
    assessment = _cap(cap_other="800")
    assert euro(assessment, "saver_allowance_used") == 800
    assert euro(assessment, "capital_flat_tax") == 0


def test_joint_allowance_is_doubled() -> None:
    # Joint: 2,000 allowance; 2,500 - 2,000 = 500 taxable.
    assessment = person(
        filing="joint",
        taxpayers=("a", "b"),
        facts={
            "tp.a.cap_other": "2500",
            "tp.b.birth_date": "1990-01-01",
            "tp.b.church_member": False,
            "tp.b.health_cost_support": False,
        },
    )
    assert euro(assessment, "capital_taxable") == 500


def test_fund_partial_exemption_per_fund_type() -> None:
    # equity 2,000 x 70 % = 1,400; mixed 1,000 x 85 % = 850; real estate 500 x 40 % = 200;
    # foreign real estate 100 x 20 % = 20; other fund 50 x 100 % = 50. Sum 2,520 - 1,000 = 1,520.
    assessment = _cap(
        cap_fund_equity="2000",
        cap_fund_mixed="1000",
        cap_fund_real_estate="500",
        cap_fund_foreign_real_estate="100",
        cap_fund_other="50",
    )
    assert euro(assessment, "capital_taxable") == 1520
    assert euro(assessment, "capital_flat_tax") == 380  # 25 % of 1,520


def test_fund_loss_is_reduced_too_and_lowers_other_income() -> None:
    # Equity fund loss -1,000 x 70 % = -700 offsets interest 3,000 -> 2,300 - 1,000 = 1,300.
    assessment = _cap(cap_fund_equity="-1000", cap_other="3000")
    assert euro(assessment, "capital_taxable") == 1300


def test_share_loss_only_offsets_share_gains() -> None:
    # Shares -3,000, interest 2,000: the loss stays in its pot (Satz 4), 2,000 - 1,000 = 1,000 taxable.
    assessment = _cap(cap_shares="-3000", cap_other="2000")
    assert euro(assessment, "capital_taxable") == 1000
    assert euro(assessment, "capital_loss_shares_closing", "a") == 3000


def test_other_loss_offsets_share_gains_too() -> None:
    # Other -1,500 and shares +4,000: 2,500 left, allowance 1,000 -> 1,500; no loss in any pot.
    assessment = _cap(cap_shares="4000", cap_other="-1500")
    assert euro(assessment, "capital_taxable") == 1500
    assert euro(assessment, "capital_loss_other_closing", "a") == 0


def test_other_loss_carried_forward_when_no_income() -> None:
    # Other -1,500 alone: taxable 0, pot other 1,500.
    assessment = _cap(cap_other="-1500")
    assert euro(assessment, "capital_taxable") == 0
    assert euro(assessment, "capital_loss_other_closing", "a") == 1500


def test_opening_other_pot_is_used_before_the_allowance() -> None:
    # Pot 1,500 against interest 2,000: 500 left, allowance 500 -> taxable 0, pot 0.
    assessment = with_carryforwards(_cap(cap_other="2000"), ("a", "capital_loss_other", 1500))
    assert euro(assessment, "capital_taxable") == 0
    assert euro(assessment, "saver_allowance_used") == 500
    assert euro(assessment, "capital_loss_other_closing", "a") == 0


def test_opening_shares_pot_used_only_against_share_gains() -> None:
    # Shares pot 800, shares +1,000 and interest 1,500: shares 200 + 1,500 = 1,700 - 1,000 = 700; pot 0.
    assessment = with_carryforwards(
        _cap(cap_shares="1000", cap_other="1500"), ("a", "capital_loss_shares", 800)
    )
    assert euro(assessment, "capital_taxable") == 700
    assert euro(assessment, "capital_loss_shares_closing", "a") == 0


def test_opening_shares_pot_not_used_against_interest() -> None:
    # Pot 800 stays: interest 3,000 - 1,000 = 2,000 taxable, pot unchanged.
    assessment = with_carryforwards(_cap(cap_other="3000"), ("a", "capital_loss_shares", 800))
    assert euro(assessment, "capital_taxable") == 2000
    assert euro(assessment, "capital_loss_shares_closing", "a") == 800


def test_church_tax_reduces_the_flat_tax() -> None:
    # e = 10,000 - 1,000 = 9,000; k = 8 % (BY); ESt = 9,000 x 25 % / (1 + 0.25 x 0.08) = 2,250 / 1.02.
    assessment = person(facts={"tp.a.cap_other": "10000"}, church=(True, "BY"))
    assert euro(assessment, "capital_flat_tax") == Decimal("2205.88")
    # church tax 8 % of 2,205.88 = 176.4704 -> 176.47
    assert euro(assessment, "church_tax") == Decimal("176.47")


def test_withheld_tax_is_credited() -> None:
    # Tax 25 % of 2,000 = 500; the bank withheld 500 + soli 27.50; church 0. Balance 0 / soli: see below.
    assessment = _cap(cap_other="3000", capital_tax_withheld="500", capital_soli_withheld="27.50")
    result = calculate(assessment)
    assert result.values["withheld_income_tax"].betrag == 500
    assert result.values["balance"].income_tax.betrag == 0
    # soli on the flat tax is always 5.5 % (§ 3 Abs. 3 Satz 2, § 4 Satz 2 SolZG): 500 x 5.5 % = 27.50;
    # the tariff part is 0 (no other income). The bank withheld 27.50: balance 0.
    assert result.values["solidarity_surcharge"].betrag == Decimal("27.50")
    assert result.values["balance"].solidarity.betrag == 0


def test_negative_withheld_amount_is_not_supported() -> None:
    assert status(_cap(cap_other="100", capital_tax_withheld="-1"), "balance") != "complete"


def test_church_withheld_for_non_member_contradicts() -> None:
    assert status(_cap(cap_other="100", capital_church_tax_withheld="5"), "church_tax") == "unsupported"


def test_tariff_option_is_cheaper_with_low_income() -> None:
    # Employment taxable 10,734 + capital 2,000 (3,000 - 1,000) = 12,734: tariff tax far below 25 % = 500.
    base = single(10734, facts={"tp.a.cap_other": "3000"})
    flat = calculate(base)
    option = calculate(base.model_copy(update={"claims": (Claim(kind="capital_tariff_check"),)}))
    assert flat.values["capital_tax_option"] == "flat"
    assert option.values["capital_tax_option"] == "tariff"
    assert option.values["capital_flat_tax"].betrag == 0
    assert option.values["taxable_income"].betrag == 12734
    assert option.values["assessed_income_tax"] < flat.values["assessed_income_tax"]


def test_tariff_option_keeps_flat_tax_when_it_is_cheaper() -> None:
    # Employment taxable 80,000: marginal rate above 25 %, so the flat tax stays.
    base = single(80000, facts={"tp.a.cap_other": "3000"})
    claim = Claim(kind="capital_tariff_check")
    result = calculate(base.model_copy(update={"claims": (claim,)}))
    assert result.values["capital_tax_option"] == "flat"
    assert result.values["taxable_income"].betrag == 80000


def test_result_is_the_same_node_in_all_contexts() -> None:
    # Without a claim the option is always flat.
    assert value(_cap(cap_other="3000"), "capital_tax_option").value == "flat"


def test_flat_tax_soli_is_due_while_tariff_soli_is_zero() -> None:
    # Low earner: wage taxable 20,000 (tariff tax 1,570, below the Freigrenze 20,350: soli 0). Interest
    # 41,000 - 1,000 = 40,000 -> flat tax 10,000, soli 5.5 % = 550 although the sum 11,570 is below 20,350.
    result = calculate(single(20000, facts={"tp.a.cap_other": "41000"}))
    assert result.values["assessed_income_tax"].betrag == 11570
    assert result.values["solidarity_surcharge"].betrag == 550


def test_church_tax_on_flat_tax_is_rate_times_flat_tax() -> None:
    # Flat tax with church (BY 8 %): 2,205.88; church tax 8 % of it, no allowance or other adjustment.
    assessment = person(facts={"tp.a.cap_other": "10000"}, church=(True, "BY"))
    assert euro(assessment, "church_tax") == Decimal("176.47")


def test_saver_allowance_edges() -> None:
    assert euro(_cap(cap_other="1000"), "capital_taxable") == 0  # exactly the allowance
    assert euro(_cap(cap_other="1000.01"), "capital_taxable") == Decimal("0.01")
    assessment = person(
        filing="joint",
        taxpayers=("a", "b"),
        facts={
            "tp.a.cap_other": "2000",
            "tp.b.birth_date": "1990-01-01",
            "tp.b.church_member": False,
            "tp.b.health_cost_support": False,
        },
    )
    assert euro(assessment, "capital_taxable") == 0  # joint exactly 2,000


def test_both_spouses_with_share_loss_are_not_supported() -> None:
    assessment = person(
        filing="joint",
        taxpayers=("a", "b"),
        facts={
            "tp.a.cap_shares": "-500",
            "tp.b.cap_shares": "-300",
            "tp.b.birth_date": "1990-01-01",
            "tp.b.church_member": False,
            "tp.b.health_cost_support": False,
        },
    )
    assert status(assessment, "capital_loss_shares_closing", "a") == "unsupported"
