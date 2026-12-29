"""Foreign income per state (Anlage AUS, N-AUS), progression clause, § 34c and the residence conditions of
§ 1 Abs. 3 and § 1a. Spec: docs/engine/e3h-foreign.md."""

from __future__ import annotations

from dataclasses import dataclass

from steuerkern.engine import Calc, node
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, fraction_of, table, ticked, total, whole_number
from steuerkern.nodes._country import country_group_share, listed_state
from steuerkern.nodes._residence import limited_liability
from steuerkern.nodes.border_commuters import BORDER_STATES, border_withholding
from steuerkern.nodes.employment import work_expenses_with
from steuerkern.nodes.foreign_pensions import credited_pensions, treaty_states
from steuerkern.nodes.limited_liability import check_limited_liability

MAX_ABROAD_ITEMS = 30
KINDS = ("wages", "business", "agriculture", "self_employed", "rental", "pension", "other")
METHODS = ("exempt", "credit", "outside", "unknown")
# Why the other state took no or little tax although the treaty leaves the income to it (§ 50d Abs. 9 EStG).
UNTAXED_REASONS = ("not_competent", "limited_rate", "not_resident", "other_state")
# § 50d Abs. 7 and 10, § 2a, § 34c Abs. 5 EStG.
RARE_CASES = ("public_pay", "partner_pay", "old_losses", "fixed_tax")
# Kinds whose German income has its own lump sum: the deduction of § 34c Abs. 2 beside it is not settled.
_WITH_LUMP_SUM = ("wages", "pension")


@dataclass(frozen=True, slots=True)
class AbroadItem:
    """One foreign income of one taxpayer, validated."""

    state: str
    kind: str
    method: str
    income: Euro
    costs: Euro
    tax_paid: Euro
    deducted: bool
    progression: bool
    extraordinary: Euro
    wage_tax_withheld: bool
    border_tax: Euro


def _choice(c: Calc, key: str, options: tuple[str, ...]) -> str:
    value = c.text(key)
    if value not in options:
        raise c.unsupported("unknown_choice", f"{key}: unknown value", key)
    return value


def _amount(c: Calc, key: str, default: Euro | None = None) -> Euro:
    value = c.amount(key) if default is None else c.amount(key, default)
    if value < ZERO:
        raise c.unsupported("negative_amount", f"{key} must not be negative", key)
    return value


def not_fully_taxable(c: Calc, tid: str) -> bool:
    """Part of the year or all of it without a home in Germany (§ 2 Abs. 7 Satz 3, § 1 Abs. 3, § 1a)."""
    moved = c.flag(f"tp.{tid}.part_year_residence", False)
    return c.flag(f"tp.{tid}.lives_abroad", False) or moved


def _exempt_progression(c: Calc, tid: str, n: int, kind: str) -> bool:
    """Conditions of the exemption (§ 50d Abs. 8, 9) and whether § 32b Abs. 1 Satz 2 removes the income."""
    if kind == "wages" and not c.flag(f"tp.{tid}.abroad_{n}_proof"):
        raise c.unsupported(
            "foreign_wage_proof_missing",
            "Exempt wages need the proof that the other state taxed them or gave up its right (§ 50d Abs. 8 "
            "EStG): without it, enter them only as normal wages",
            f"tp.{tid}.abroad_{n}_proof",
        )
    if ticked(c, f"tp.{tid}.abroad_{n}_untaxed_reasons", UNTAXED_REASONS):
        raise c.unsupported(
            "foreign_exemption_denied",
            "The exemption is not granted (§ 50d Abs. 9 EStG): enter the income with your normal income and "
            "choose the credit method",
            f"tp.{tid}.abroad_{n}_untaxed_reasons",
        )
    if kind not in ("business", "agriculture", "rental"):
        return True
    if not c.flag(f"tp.{tid}.abroad_{n}_eu_eea"):
        return True
    return kind == "business" and c.flag(f"tp.{tid}.abroad_{n}_active_business")


def _check_income(c: Calc, tid: str, n: int, kind: str) -> tuple[Euro, Euro]:
    """Income and costs of an item: wages gross with their costs, every other kind net by German rules."""
    prefix = f"tp.{tid}.abroad_{n}_"
    if kind == "wages":
        return _amount(c, prefix + "income"), _amount(c, prefix + "costs", ZERO)
    income = c.amount(prefix + "income")
    if income < ZERO:
        raise c.unsupported(
            "foreign_loss",
            "A foreign loss (other than from wages) falls under §§ 2a and 15b EStG and is not supported yet",
            prefix + "income",
        )
    if _amount(c, prefix + "costs", ZERO) > ZERO:
        raise c.unsupported(
            "foreign_costs_only_for_wages",
            f"{prefix}costs: only for wages, every other income is entered after its costs",
            prefix + "costs",
        )
    if not c.flag(prefix + "german_rules"):
        raise c.unsupported(
            "foreign_income_not_german_rules",
            f"{prefix}german_rules: foreign income counts as determined by German tax law (for pensions the "
            "taxable share, for rent after depreciation); determine it that way first",
            prefix + "german_rules",
        )
    return income, ZERO


def _check_taxed_here(c: Calc, tid: str, n: int, kind: str) -> bool:
    """Credit method: the income must be part of the German income. Returns whether wage tax was withheld."""
    prefix = f"tp.{tid}.abroad_{n}_"
    if kind == "rental":
        raise c.unsupported(
            "foreign_rental",
            "Rent from abroad that Germany taxes is entered with the property, with the state and its tax",
            prefix + "type",
        )
    if kind == "wages":
        return c.flag(prefix + "wage_tax_withheld")
    if not c.flag(prefix + "in_german_income"):
        raise c.unsupported(
            "foreign_income_not_in_german",
            f"{prefix}in_german_income: income taxed in Germany must also be entered in the normal fields",
            prefix + "in_german_income",
        )
    return True


def _method(c: Calc, tid: str, n: int, state: str, kind: str, commuter: bool) -> str:
    """Exemption or credit as stated; without a treaty only the credit of § 34c Abs. 1 EStG is left.

    Wages can be exempt without a treaty (decree on work abroad), so nothing is derived for them, except for
    a border commuter: these wages are taxed here (docs/engine/e3r-foreign-church.md).
    """
    key = f"tp.{tid}.abroad_{n}_method"
    method = _choice(c, key, METHODS)
    no_treaty = kind != "wages" and state in table(c, "foreign.states_without_treaty")
    if method == "exempt" and no_treaty:
        raise c.unsupported(
            "foreign_exempt_without_treaty",
            "Germany has no treaty with this state: the income is taxed here and the foreign tax is credited",
            key,
        )
    if method != "unknown":
        return method
    if (no_treaty or commuter) and not not_fully_taxable(c, tid):
        return "credit"
    raise c.unsupported(
        "foreign_method_unknown",
        "Whether the income is exempt or the foreign tax is credited depends on the treaty with this state",
        key,
    )


def _item(c: Calc, tid: str, n: int) -> AbroadItem:
    prefix = f"tp.{tid}.abroad_{n}_"
    state = listed_state(c, c.text(prefix + "state"), prefix + "state")
    kind = _choice(c, prefix + "type", KINDS)
    commuter = kind == "wages" and state in BORDER_STATES
    commuter = commuter and c.text(prefix + "method") != "outside" and c.flag(prefix + "border_commuter")
    method = _method(c, tid, n, state, kind, commuter)
    if method != "outside" and c.flag(f"tp.{tid}.lives_abroad", False):
        # § 32b Abs. 1 Satz 1 Nr. 5 applies, without the exceptions of Satz 2 (BFH 21.05.2025, I R 5/22).
        raise c.unsupported(
            "foreign_method_living_abroad",
            f"{prefix}method: a person who lives abroad enters every income that is not taxed in Germany as "
            "'outside'; foreign tax on income taxed in Germany is not supported",
            prefix + "method",
        )
    income, costs = _check_income(c, tid, n, kind)
    extraordinary = _amount(c, prefix + "extraordinary", ZERO)
    if extraordinary > income:
        raise c.unsupported(
            "foreign_extraordinary_wrong",
            f"{prefix}extraordinary is larger than the income of the item",
            prefix + "extraordinary",
        )
    border_tax = border_withholding(c, prefix, state, method, income) if commuter else ZERO
    tax_paid, deducted, progression, withheld = ZERO, False, False, True
    if method == "exempt":
        progression = _exempt_progression(c, tid, n, kind)
    elif method == "credit":
        withheld = _check_taxed_here(c, tid, n, kind)
        if extraordinary > ZERO:
            raise c.unsupported(
                "foreign_extraordinary_wrong",
                f"{prefix}extraordinary: only for income that is not taxed in Germany, otherwise state it "
                "with the normal wages or profit",
                prefix + "extraordinary",
            )
        tax_paid = ZERO if commuter else _amount(c, prefix + "tax_paid")
        deducted = c.flag(prefix + "deduct_tax", False)
        if deducted and kind in _WITH_LUMP_SUM:
            raise c.unsupported(
                "foreign_tax_deduction",
                f"{prefix}deduct_tax: the deduction of foreign tax from wages or pensions (beside the lump "
                "sum of § 9a EStG) is not supported",
                prefix + "deduct_tax",
            )
    else:
        if not not_fully_taxable(c, tid):
            raise c.unsupported(
                "foreign_method_not_living_abroad",
                "Income that is not taxable in Germany because of your residence needs a partial-year "
                "residence or a residence abroad",
                prefix + "method",
            )
        progression = True
    return AbroadItem(
        state,
        kind,
        method,
        income,
        costs,
        tax_paid,
        deducted,
        progression,
        extraordinary,
        withheld,
        border_tax,
    )


def rental_credits(c: Calc, tid: str) -> list[tuple[str, Euro, Euro]]:
    """State, foreign tax and income of every property abroad that Germany taxes (Anlage V, Anlage AUS)."""
    result = []
    for sid in c.assessment.sources_of(tid, "rental"):
        if not c.flag(f"src.{sid}.rental_abroad", False):
            continue
        key = f"src.{sid}.rental_abroad_state"
        state = listed_state(c, c.text(key), key)
        paid = _amount(c, f"src.{sid}.rental_abroad_tax")
        result.append((state, paid, c.get("rental_property_income", sid)))
    return result


def abroad_items(c: Calc, tid: str) -> list[AbroadItem]:
    """The foreign income of a taxpayer. With a residence abroad or a move the count is required."""
    if limited_liability(c) and not c.assessment.sources_of(tid, "employment"):
        return []  # § 32b Abs. 1 Satz 1: with limited liability only for employees who are assessed
    count = whole_number(c, f"tp.{tid}.abroad_items", MAX_ABROAD_ITEMS, required=not_fully_taxable(c, tid))
    items = [_item(c, tid, n) for n in range(1, count + 1)]
    credited = [i for i in items if i.method == "credit"]
    credited_wages = total(i.income for i in credited if i.kind == "wages")
    if credited_wages > ZERO and credited_wages > c.get("wages", tid):
        raise c.unsupported(
            "foreign_income_not_in_german",
            f"tp.{tid}: foreign wages taxed in Germany must also be contained in the gross wages of a job",
            f"tp.{tid}.abroad_items",
        )
    rented = {state for state, _, _ in rental_credits(c, tid)}
    if {i.state for i in credited if i.deducted} & (rented | {i.state for i in credited if not i.deducted}):
        raise c.unsupported(
            "foreign_tax_choice_differs",
            f"tp.{tid}: credit or deduction of the foreign tax must be chosen alike for all income of one "
            "state (R 34c Abs. 4 EStR)",
            f"tp.{tid}.abroad_items",
        )
    twice = treaty_states(c, tid) & {i.state for i in items if i.kind == "pension" and i.method != "outside"}
    if twice:
        raise c.unsupported(
            "foreign_pension_twice",
            f"tp.{tid}: a pension from the same state is entered as a foreign pension and as foreign income",
            f"tp.{tid}.abroad_items",
        )
    return items


def _taxed_wage_income(c: Calc, tid: str, item: AbroadItem) -> Euro:
    """Income from foreign wages that Germany taxes: wages minus their costs (R 34c Abs. 3 Satz 3, 4 EStR).

    Where the employee lump sum is deducted, its part in proportion of the wages counts instead.
    """
    used = c.get("work_expenses", tid)
    if c.param_number("employment.union_fees_beside_lump_sum") == 1:
        used = used - c.get("union_fees", tid)
    wages = c.get("wages", tid)
    costs = item.costs
    if used == min(c.param_amount("employment.employee_lump_sum"), wages) and wages > ZERO:
        costs = fraction_of(
            used, item.income.betrag, wages.betrag, ab_cent("§ 9a Satz 1 Nr. 1 Buchst. a EStG (shared)")
        )
    return max(ZERO, item.income - costs)


def credit_items(c: Calc) -> list[tuple[str, Euro, Euro]]:
    """State, foreign tax and income by German rules of what is credited (§ 34c Abs. 1), pensions included."""
    pensions = [
        (pension.state, pension.tax_paid, pension.income)
        for tid in c.assessment.taxpayer_ids()
        for pension in credited_pensions(c, tid).values()
    ]
    rents = [entry for tid in c.assessment.taxpayer_ids() for entry in rental_credits(c, tid)]
    return (
        pensions
        + rents
        + [
            (
                item.state,
                item.tax_paid,
                _taxed_wage_income(c, tid, item) if item.kind == "wages" else item.income,
            )
            for tid in c.assessment.taxpayer_ids()
            for item in abroad_items(c, tid)
            if item.method == "credit" and not item.deducted
        ]
    )


def border_tax(c: Calc) -> Euro:
    """Swiss tax of border commuters, credited like wage tax (Art. 15a Abs. 3 DBA Switzerland)."""
    return total(item.border_tax for tid in c.assessment.taxpayer_ids() for item in abroad_items(c, tid))


def business_credited(c: Calc) -> bool:
    """Whether foreign tax on commercial income is credited (such income often bears no German trade tax)."""
    return any(
        item.kind == "business" and item.method == "credit" and not item.deducted and item.tax_paid > ZERO
        for tid in c.assessment.taxpayer_ids()
        for item in abroad_items(c, tid)
    )


@node("foreign_wages_without_wage_tax", entity="taxpayer", citation="§ 46 Abs. 2 Nr. 1, Abs. 3 EStG")
def foreign_wages_without_wage_tax(c: Calc) -> Euro:
    """Income from foreign wages that Germany taxes and from which no German wage tax was withheld."""
    tid = c.entity_id
    return total(
        _taxed_wage_income(c, tid, item) for item in abroad_items(c, tid) if not item.wage_tax_withheld
    )


@node("foreign_wage_deduction", entity="taxpayer", citation="§ 32b Abs. 2 Satz 2, § 3c Abs. 1 EStG")
def foreign_wage_deduction(c: Calc) -> Euro:
    """Costs and employee lump sum taken from foreign wages under the progression clause.

    Domestic and foreign work costs together count once against the lump sum: the deduction is the increase
    of the work expenses if the foreign costs (and wages, for the cap of the lump sum) are added.
    """
    wages = [i for i in abroad_items(c, c.entity_id) if i.kind == "wages" and i.progression]
    if not wages:
        return ZERO
    if c.get("active_pension_wages") > ZERO:
        raise c.unsupported(
            "foreign_wages_active_pension",
            "Foreign wages under the progression clause next to tax-free wages under § 3 Nr. 21 EStG: how "
            "the work expenses are split between three kinds of wages is not stated",
            f"tp.{c.entity_id}.active_pension_months",
        )
    combined = work_expenses_with(c, total(i.costs for i in wages), total(i.income for i in wages))
    return combined - c.get("work_expenses")


def _progression_parts(c: Calc, tid: str) -> tuple[Euro, Euro]:
    """Ordinary and extraordinary foreign income under the progression clause.

    Costs and lump sum of the wages reduce the ordinary wages first and the extraordinary part only with
    the rest (as in § 34 EStG, EStH H 34.4).
    """
    items = [i for i in abroad_items(c, tid) if i.progression]
    wages = [i for i in items if i.kind == "wages"]
    others = [i for i in items if i.kind != "wages"]
    ordinary = total(i.income - i.extraordinary for i in wages) - c.get("foreign_wage_deduction", tid)
    extraordinary = total(i.extraordinary for i in wages)
    if ordinary < ZERO:
        moved = min(extraordinary, ZERO - ordinary)
        ordinary, extraordinary = ordinary + moved, extraordinary - moved
    return (
        ordinary + total(i.income - i.extraordinary for i in others) + c.get("exempt_pension_income", tid),
        extraordinary + total(i.extraordinary for i in others),
    )


def foreign_income_total(c: Calc) -> Euro:
    """Foreign income under the progression clause in full (§ 46 Abs. 2 Nr. 1), without the one-fifth rule."""
    parts = [_progression_parts(c, tid) for tid in c.assessment.taxpayer_ids()]
    return total(ordinary + extraordinary for ordinary, extraordinary in parts)


@node("foreign_progression_income", citation="§ 32b Abs. 1 Satz 1 Nr. 2 bis 5, Abs. 2 EStG")
def foreign_progression_income(c: Calc) -> Euro:
    """Foreign income that raises the tax rate; extraordinary income with one fifth. Can be negative."""
    result = ZERO
    years = c.param_number("extraordinary.spread_years")
    for tid in c.assessment.taxpayer_ids():
        ordinary, extraordinary = _progression_parts(c, tid)
        fifth = fraction_of(extraordinary, 1, years, ab_cent("§ 32b Abs. 2 EStG (cut to the cent)"))
        result = result + ordinary + fifth
    return result


@node("foreign_tax_deduction", entity="taxpayer", citation="§ 34c Abs. 2 und 3 EStG")
def foreign_tax_deduction(c: Calc) -> Euro:
    """Foreign tax deducted from the income instead of being credited, on request."""
    return total(i.tax_paid for i in abroad_items(c, c.entity_id) if i.method == "credit" and i.deducted)


def credit_amount(c: Calc, items: list[tuple[str, Euro, Euro]], tax: Euro, taxable: Euro) -> Euro:
    """§ 34c Abs. 1: per state at most the German tax at the average rate on the income of that state.

    `tax` is the tariff tax on `taxable` (both without capital income). Income that the source state did
    not tax is left out of the limit (Satz 3). Spouses assessed jointly are taken together per state
    (R 34c Abs. 3 Satz 7 EStR).
    """
    if taxable == ZERO:
        return ZERO
    paid: dict[str, Euro] = {}
    income: dict[str, Euro] = {}
    for state, tax_paid, net in items:
        if tax_paid == ZERO:
            continue
        paid[state] = paid.get(state, ZERO) + tax_paid
        income[state] = income.get(state, ZERO) + net
    result = ZERO
    for state, amount in paid.items():
        limit = fraction_of(
            tax,
            max(ZERO, income[state]).betrag,
            taxable.betrag,
            ab_cent("§ 34c Abs. 1 Satz 2 EStG (no rounding stated, cut to the cent)"),
        )
        result = result + min(amount, limit)
    return min(result, tax)


def _check_unlimited_by_application(c: Calc, tids: tuple[str, ...]) -> None:
    """§ 1 Abs. 3 Satz 2 bis 5, for spouses on their combined income with twice the allowance."""
    for tid in tids:
        if not c.flag(f"tp.{tid}.residence_certificate"):
            raise c.unsupported(
                "residence_certificate_missing",
                "Unlimited liability by application needs the certificate of the foreign tax office "
                "(§ 1 Abs. 3 Satz 5 EStG)",
                f"tp.{tid}.residence_certificate",
            )
        if c.flag(f"tp.{tid}.treaty_limited_income"):
            raise c.unsupported(
                "treaty_limited_income",
                "German income that the treaty lets Germany tax only at a limited rate (§ 1 Abs. 3 Satz 3 "
                "EStG) is not supported yet",
                f"tp.{tid}.treaty_limited_income",
            )
    german = c.get("sum_of_income")
    foreign = max(ZERO, foreign_income_total(c))
    for tid in tids:
        # Capital income counts here although it is taxed at a flat rate (BFH 12.08.2015, I R 18/14). As a
        # rule Germany may not tax it in full (§ 1 Abs. 3 Satz 3), so all of it counts as not taxed here.
        if c.flag(f"tp.{tid}.capital_income_while_abroad"):
            foreign = foreign + _amount(c, f"tp.{tid}.capital_abroad_income")
    share = prozent(c.param_number("foreign.unlimited_liability_income_share"))
    homes = [f"tp.{tid}.residence_state" for tid in tids]
    reductions = {country_group_share(c, c.text(key), key) for key in homes}
    if len(reductions) > 1:
        raise c.unsupported(
            "couple_different_countries",
            "Spouses living in states of different country groups are not supported yet",
            f"tp.{tids[0]}.residence_state",
        )
    basic = Euro(c.tariff.einkommensteuer.zonen[0].bis)
    allowance = basic.mal(reductions.pop() * len(tids), ab_cent("§ 1 Abs. 3 Satz 2 EStG (exact)"))
    enough_share = german.betrag >= (german + foreign).betrag * share
    if german <= ZERO or not (enough_share or foreign <= allowance):
        raise c.unsupported(
            "limited_tax_liability",
            "The conditions of § 1 Abs. 3 EStG are not met: only limited liability (ESt 1 C) is left",
            f"tp.{tids[0]}.limited_liability",
        )


def _require_eu(c: Calc, nationals: tuple[str, ...], residents: list[str]) -> None:
    """§ 1a Abs. 1 Nr. 2 with Nr. 1 Satz 2 Buchst. a; Switzerland counts too (BMF 16.09.2013, EStH H 1a)."""
    if not any(c.flag(f"tp.{tid}.eu_eea_national") for tid in nationals):
        raise c.unsupported(
            "joint_needs_eu_citizen",
            "§ 1a EStG needs a citizen of an EU or EEA state: file without joint assessment",
            f"tp.{nationals[0]}.eu_eea_national",
        )
    for tid in residents:
        key = f"tp.{tid}.residence_state"
        in_switzerland = listed_state(c, c.text(key), key) == "schweiz"
        if not in_switzerland and not c.flag(f"tp.{tid}.residence_eu_eea"):
            raise c.unsupported(
                "joint_needs_eu_residence",
                "§ 1a EStG needs a residence in an EU or EEA state or Switzerland: a spouse elsewhere cannot "
                "be assessed jointly",
                f"tp.{tid}.residence_eu_eea",
            )


def _check_residence_facts(c: Calc, ids: tuple[str, ...]) -> None:
    """Cases with a residence abroad or a move that are asked for and refused."""
    for tid in ids:
        if not not_fully_taxable(c, tid):
            continue
        if c.flag(f"tp.{tid}.lives_abroad", False) and rental_credits(c, tid):
            raise c.unsupported(
                "rental_abroad_not_taxable",
                "Rent from property abroad is no German income of a person living abroad (§ 49 Abs. 1 Nr. 6)",
                f"tp.{tid}.lives_abroad",
            )
        moved = c.flag(f"tp.{tid}.part_year_residence", False)
        if moved and c.flag(f"tp.{tid}.lives_abroad", False):
            raise c.unsupported(
                "residence_contradicts",
                f"tp.{tid}: lives_abroad (all year) and part_year_residence contradict",
                f"tp.{tid}.lives_abroad",
            )
        if moved and c.flag(f"tp.{tid}.exit_tax_shares", False):
            raise c.unsupported(
                "exit_tax",
                "Move abroad with at least 1 percent of a company (§ 6 AStG) or large fund "
                "holdings (§ 19 Abs. 3 InvStG): the shares are taxed as if sold at their "
                "market value, which needs a valuation",
                f"tp.{tid}.exit_tax_shares",
            )


def check_special_cases(c: Calc) -> None:
    """Foreign cases that need a decision of the tax office or data of other years."""
    for tid in c.assessment.taxpayer_ids():
        key = f"tp.{tid}.abroad_rare_cases"
        asked = c.has_fact(key) or c.number(f"tp.{tid}.abroad_items", ZERO.betrag) > 0
        if asked and ticked(c, key, RARE_CASES):
            raise c.unsupported(
                "abroad_special_cases",
                "Flat taxation (§ 34c Abs. 5), credit for public pay and special remuneration (§ 50d "
                "Abs. 7 and 10) and open foreign losses of earlier years (§ 2a) are not supported",
                key,
            )


@node("residency_check", citation="§ 1 Abs. 3, § 1a Abs. 1 Nr. 2 EStG")
def residency_check(c: Calc) -> bool:
    """Whether the tax liability allows this assessment; raises NotSupported otherwise.

    A single taxpayer abroad needs § 1 Abs. 3. Joint assessment with one spouse abroad needs § 1a (no
    income limit for that spouse); with both abroad § 1 Abs. 3 on the combined income with twice the basic
    allowance (§ 1a Abs. 1 Nr. 2 Satz 3).
    """
    ids = c.assessment.taxpayer_ids()
    _check_residence_facts(c, ids)
    if limited_liability(c):
        check_limited_liability(c)
        return True
    abroad = [tid for tid in ids if c.flag(f"tp.{tid}.lives_abroad", False)]
    if not abroad:
        return True
    if len(ids) == 1:
        _check_unlimited_by_application(c, ids)
    elif len(abroad) == 1:
        resident = next(tid for tid in ids if tid not in abroad)
        _require_eu(c, (resident,), abroad)
    else:
        _require_eu(c, ids, abroad)
        _check_unlimited_by_application(c, ids)
    return True
