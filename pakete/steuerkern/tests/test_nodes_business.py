"""Business and self-employed income (Anlage G and S) and the § 35 trade tax reduction. Synthetic cases."""

from __future__ import annotations

from decimal import Decimal as D

from builders import build, euro, salaried, status
from steuerkern.calculation import calculate
from steuerkern.model import Claim

PROFIT = {"src.b1.profit": "30000"}


def business(profit: str | int, *, kind: str = "business", wages: int | None = None, **facts: object):
    base = {
        "tp.a.birth_date": "1990-01-01",
        "tp.a.health_cost_support": False,
        "src.b1.profit": str(profit),
        **facts,
    }
    if wages is None:
        return build(other_sources=(("b1", "a", kind),), facts=base)
    return salaried(wages, facts=base, other_sources=(("b1", "a", kind),))


def test_profit_feeds_the_sum_of_income() -> None:
    # self-employed alone: 50,000
    assert euro(business(50000, kind="self_employed"), "sum_of_income") == D("50000")
    # wages 20,000 - lump sum 1,230 = 18,770 + profit 12,000 = 30,770
    assert euro(business(12000, wages=20000), "sum_of_income") == D("30770")


def test_loss_of_a_business_flows_into_the_loss_nodes() -> None:
    # profit -8,000 alone: loss 8,000 (E1c)
    assert euro(business(-8000), "loss_arising", "a") == D("8000")
    # wages 18,770 net minus a loss of 8,000: no loss, sum 10,770
    assert euro(business(-8000, wages=20000), "sum_of_income") == D("10770")


def test_two_businesses_of_one_taxpayer_add_up() -> None:
    a = build(
        other_sources=(("b1", "a", "business"), ("s1", "a", "self_employed")),
        facts={
            "src.b1.profit": "10000",
            "src.s1.profit": "-2500",
            "src.b1.trade_tax_base_amount": "0",
            "src.b1.trade_tax_payable": "0",
        },
    )
    assert euro(a, "business_profit", "a") == D("7500")


def test_retained_profit_claim_is_not_supported() -> None:
    a = business(30000, **{"src.b1.trade_tax_base_amount": "0", "src.b1.trade_tax_payable": "0"})
    a = a.model_copy(update={"claims": (Claim(kind="retained_profit_34a"),)})
    assert status(a, "business_profit", "a") == "unsupported"


def test_trade_tax_facts_are_required_for_a_positive_profit() -> None:
    assert status(business(30000), "trade_tax_reduction") == "incomplete"
    # a loss business needs no trade tax facts and gets no reduction
    assert euro(business(-100), "trade_tax_reduction") == D("0")


def test_self_employed_with_trade_tax_facts_is_not_supported() -> None:
    a = business(30000, kind="self_employed", **{"src.b1.trade_tax_base_amount": "100"})
    assert status(a, "trade_tax_reduction") == "unsupported"


def _check_limit(reduction: D, tariff: D, numerator: int, denominator: int) -> None:
    # reduction = tariff x numerator / denominator cut to the cent: check by cross multiplication
    assert reduction * denominator <= tariff * numerator < (reduction + D("0.01")) * denominator


def test_reduction_is_four_times_the_base_amount_when_the_cap_is_not_reached() -> None:
    # business profit 30,000 (Messbetrag 500, payable 2,500): 4 x 500 = 2,000 < payable 2,500
    a = business(30000, **{"src.b1.trade_tax_base_amount": "500", "src.b1.trade_tax_payable": "2500"})
    assert euro(a, "trade_tax_reduction") == D("2000")


def test_reduction_is_capped_at_the_trade_tax_payable() -> None:
    # 4 x 600 = 2,400 but only 1,800 are payable
    a = business(30000, **{"src.b1.trade_tax_base_amount": "600", "src.b1.trade_tax_payable": "1800"})
    assert euro(a, "trade_tax_reduction") == D("1800")


def test_reduction_is_capped_at_the_share_of_the_tariff_tax() -> None:
    # wages 20,000 (income 18,770) and business 30,000: share 30,000 / 48,770 of the tariff tax;
    # 4 x 5,000 = 20,000 and 20,000 payable would exceed the share, so the share applies
    a = business(
        30000, wages=20000, **{"src.b1.trade_tax_base_amount": "5000", "src.b1.trade_tax_payable": "20000"}
    )
    reduction, tariff = euro(a, "trade_tax_reduction"), euro(a, "tariff_tax")
    assert 0 < reduction < D("20000")
    _check_limit(reduction, tariff, 30000, 48770)


def test_two_businesses_add_their_capped_reductions() -> None:
    # b1: min(4 x 300, 1,000) = 1,000; b2: min(4 x 200, 700) = 700 -> 1,700 (below the tariff share)
    a = build(
        other_sources=(("b1", "a", "business"), ("b2", "a", "business")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "tp.a.health_cost_support": False,
            "src.b1.profit": "20000",
            "src.b1.trade_tax_base_amount": "300",
            "src.b1.trade_tax_payable": "1000",
            "src.b2.profit": "20000",
            "src.b2.trade_tax_base_amount": "200",
            "src.b2.trade_tax_payable": "700",
        },
    )
    assert euro(a, "trade_tax_reduction") == D("1700")


def test_partnership_share_is_an_input_fact_like_a_single_business() -> None:
    # profit share 25,000, Messbetrag share 400 (1,600), trade tax share 1,500 -> 1,500
    a = business(25000, **{"src.b1.trade_tax_base_amount": "400", "src.b1.trade_tax_payable": "1500"})
    assert euro(a, "trade_tax_reduction") == D("1500")


def test_reduction_lowers_the_assessed_tax_before_the_other_reductions() -> None:
    a = business(
        30000,
        **{
            "src.b1.trade_tax_base_amount": "500",
            "src.b1.trade_tax_payable": "2500",
            "tp.a.church_member": False,
        },
    )
    result = calculate(a)
    tariff = result.values["tariff_tax"].betrag
    assert result.values["trade_tax_reduction"].betrag == D("2000")
    assert result.values["assessed_income_tax"].betrag == tariff - D("2000")


def test_positive_profit_of_an_employee_is_side_income() -> None:
    # profit 500 > 410: mandatory assessment under § 46 Abs. 2 Nr. 1
    a = business(
        500,
        wages=20000,
        **{
            "src.b1.trade_tax_base_amount": "0",
            "src.b1.trade_tax_payable": "0",
            "src.s1.tax_class": "1",
            "src.s1.wage_tax": "0",
        },
    )
    assert euro(a, "side_income", "a") == D("500")
    assert "1" in value_numbers(a)


def value_numbers(a):  # type: ignore[no-untyped-def]
    from builders import value

    return value(a, "assessment_reason").value.numbers


def test_self_employed_alone_needs_no_wage_tax_certificate_facts() -> None:
    a = business(40000, kind="self_employed", **{"tp.a.church_member": False})
    result = calculate(a)
    assert "withheld_income_tax" in result.values
    assert result.values["total_income"].betrag == D("40000")


def test_losses_and_gains_of_one_kind_are_netted_per_person() -> None:
    # BMF 03.11.2016, Rn. 16. Businesses 60,000 - 10,000 = 50,000 beside 50,000 self-employed: ratio 1/2.
    # zvE 99,964: 0.42 x 99,964 - 11,135.63 = 30,849.25 -> 30,849; limit 15,424.50 below 4 x 5,000.
    a = build(
        other_sources=(("b1", "a", "business"), ("b2", "a", "business"), ("s1", "a", "self_employed")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "tp.a.health_cost_support": False,
            "src.b1.profit": "60000",
            "src.b1.trade_tax_base_amount": "5000",
            "src.b1.trade_tax_payable": "20000",
            "src.b2.profit": "-10000",
            "src.s1.profit": "50000",
        },
    )
    assert euro(a, "trade_tax_reduction") == D("15424.5")


def test_a_loss_of_the_spouse_is_not_netted() -> None:
    # Husband +60,000, wife -40,000 plus 30,000 self-employed: 60,000 / (60,000 + 30,000), her base amount of
    # 1,000 does not count: 4 x 900 = 3,600. zvE 50,000 - 72 = 49,928, half 24,964: tax 2,841 x 2 = 5,682;
    # limit 5,682 x 60 / 90 = 3,788.
    a = build(
        filing="joint",
        taxpayers=("a", "b"),
        other_sources=(("b1", "a", "business"), ("b2", "b", "business"), ("s1", "b", "self_employed")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "tp.b.birth_date": "1990-01-01",
            "tp.a.health_cost_support": False,
            "tp.b.health_cost_support": False,
            "src.b1.profit": "60000",
            "src.b1.trade_tax_base_amount": "900",
            "src.b1.trade_tax_payable": "9000",
            "src.b2.profit": "-40000",
            "src.b2.trade_tax_base_amount": "1000",
            "src.b2.trade_tax_payable": "9000",
            "src.s1.profit": "30000",
        },
    )
    assert euro(a, "trade_tax_reduction") == D("3600")


def test_mixed_signs_without_trade_tax_base_give_zero_reduction() -> None:
    # +20,000 and -5,000 businesses, no trade tax measure amounts: reduction 0, no sign check needed
    a = build(
        other_sources=(("b1", "a", "business"), ("b2", "a", "business")),
        facts={
            "tp.a.birth_date": "1990-01-01",
            "tp.a.health_cost_support": False,
            "src.b1.profit": "20000",
            "src.b1.trade_tax_base_amount": "0",
            "src.b1.trade_tax_payable": "0",
            "src.b2.profit": "-5000",
        },
    )
    assert euro(a, "trade_tax_reduction") == D(0)


def test_reduction_lowers_the_soli_but_not_the_church_tax_base() -> None:
    # Profit 200,000, base amount 1,000: reduction 4 x 1,000 = 4,000 (trade tax payable 5,000 is not reached).
    # Church tax (BY 8 %) is 8 % of the tariff tax (§ 51a Abs. 2 Satz 3 EStG: § 35 not applied);
    # the soli is 5.5 % of tariff tax - 4,000 (SolZG § 3 Abs. 2: no exclusion; above the mitigation zone).
    a = business(
        200000,
        **{
            "src.b1.trade_tax_base_amount": "1000",
            "src.b1.trade_tax_payable": "5000",
            "tp.a.church_member": True,
            "tp.a.state": "BY",
        },
    )
    values = calculate(a).values
    tariff = values["tariff_tax"].betrag
    assert values["trade_tax_reduction"].betrag == D("4000")
    assert values["church_tax"].betrag == (tariff * D("0.08")).quantize(D("0.01"), rounding="ROUND_DOWN")
    assert values["solidarity_surcharge"].betrag == ((tariff - D("4000")) * D("0.055")).quantize(
        D("0.01"), rounding="ROUND_DOWN"
    )


def test_partial_income_method_reduces_and_raises_the_profit() -> None:
    # 30,000 profit, 4,000 tax free (§ 3 Nr. 40), 500 not deductible (§ 3c Abs. 2): 26,500.
    facts = {"src.b1.partial_income_exempt": "4000", "src.b1.partial_income_nondeductible": "500"}
    assert euro(business(30000, **facts), "business_profit", "a") == 26500
    negative = business(30000, **{"src.b1.partial_income_exempt": "-1"})
    assert status(negative, "business_profit", "a") == "unsupported"
