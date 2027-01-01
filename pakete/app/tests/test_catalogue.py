"""Catalogue completeness: every fact key the engine reads has an entry and texts; every entry is used."""

from __future__ import annotations

import ast
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import steuerkern
from opensteuer_app.catalogue import Condition, _by_id, _with_differences, available_years, load_catalogue
from steuerkern.parameters import load_parameters

NODES = Path(steuerkern.__file__).parent / "nodes"
_KEY_PREFIX = re.compile(r"^(tp|src|child|link|hh)\.")


def _template(node: ast.expr) -> str | None:
    """Fact key pattern of a string literal or f-string; unknown placeholders are normalised."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else "{}"
            for part in node.values  # type: ignore[arg-type]
        )
    return None


def _engine_templates() -> set[str]:
    found: set[str] = set()
    for path in NODES.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            text = _template(node) if isinstance(node, ast.Constant | ast.JoinedStr) else None
            if text and _KEY_PREFIX.match(text) and " " not in text:
                found.add(text)
    return found


def _normalise(pattern: str) -> str:
    return re.sub(r"\{\w*\}", "{}", pattern)


# Keys the engine builds from variables (suffix loops, shared prefixes); listed here from the spec tables.
_BUILT_FROM_VARIABLES = {
    "src.{}.moving_child_{}_tuition",
    "hh.energy_{}_other_support",
    "hh.energy_{}_total_area",
    "hh.energy_{}_own_area",
    "hh.burden_minijob_costs",
    "hh.burden_services_costs",
    "hh.burden_craftsmen_costs",
    "hh.household_split_minijob",
    "hh.household_split_services",
    "hh.household_split_craftsmen",
    "tp.{}.own_household_minijob",
    "tp.{}.own_household_services",
    "tp.{}.own_household_craftsmen",
    "tp.{}.disability_degree",
    "tp.{}.disability_helpless_or_blind",
    "tp.{}.disability_mark_ag",
    "tp.{}.disability_mark_g",
    "child.{}.disability_degree",
    "child.{}.disability_helpless_or_blind",
    "child.{}.disability_mark_ag",
    "child.{}.disability_mark_g",
    "tp.{}.cap_other",
    "tp.{}.cap_shares",
    "tp.{}.cap_foreign_tax",
    "tp.{}.cap_tariff_taxed",
    "tp.{}.capital_tax_withheld",
    "tp.{}.capital_soli_withheld",
    "tp.{}.capital_church_tax_withheld",
    "tp.{}.health_refunds",
    "tp.{}.private_basic_health",
    "tp.{}.other_insurance",
    "tp.{}.basic_pension_contributions",
    "tp.{}.private_sales_gains",
    "tp.{}.private_sales_losses",
    "tp.{}.services_22_3",
    "src.{}.profit",
    "src.{}.partial_income_exempt",
    "src.{}.partial_income_nondeductible",
    "src.{}.solidarity_withheld",
    "src.{}.wage_tax",
    "src.{}.health_employee",
    "src.{}.care_employee",
    "src.{}.pension_employee",
    "src.{}.pension_employer",
    "src.{}.unemployment_employee",
    "src.{}.pension_kind",
    "src.{}.pension_annual",
    "hh.donations",
    "hh.party_donations",
    "hh.church_tax_paid_other",
    "hh.church_tax_refunded",
    "hh.illness_costs",
    "hh.craftsmen_labour",
    "hh.household_services",
    "hh.household_minijob",
    "hh.foreign_tax_paid",
    "hh.loss_carryback_received",
    "hh.shared_household",
}
_BUILT_FROM_VARIABLES |= {
    f"tp.{{}}.cap_fund_{f}" for f in ("equity", "mixed", "real_estate", "foreign_real_estate", "other")
}
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.benefit_{k}" for k in ("unemployment", "sickness", "parental", "other")}
_BUILT_FROM_VARIABLES |= {
    f"tp.{{}}.insurance_{{}}_{suffix}"
    for suffix in (
        "contract_date",
        "old_tax_free",
        "old_interest",
        "payment_date",
        "payout",
        "premiums",
        "fund_part",
        "low_death_cover",
        "bought_or_managed",
    )
}
_BUILT_FROM_VARIABLES |= {"src.{}.route_{}_km", "src.{}.route_{}_days", "src.{}.route_{}_own_car"}
_BUILT_FROM_VARIABLES |= {
    f"src.{{}}.company_car_{{}}_{field}" for field in ("from", "to", "private", "commute", "paid", "deducted")
}
_BUILT_FROM_VARIABLES |= {
    f"src.{{}}.equipment_{{}}_{field}" for field in ("price", "month", "life_years", "computer", "vat")
} | {"src.{}.equipment_{}_private_share", "src.{}.equipment_{}_year"}
_SUPPORT_FIELDS = (
    "paid", "months", "conditions_met", "paid_by_others", "own_income", "training_aid", "insurance", "abroad",
    "state", "abroad_conditions_met", "relation", "net_income",
)  # fmt: skip
_ENERGY_FIELDS = (
    "completion_year", "costs", "audit_costs", "prior_claims", "certificate", "conditions_met", "co_owned",
    "share_own", "share_whole", "ownership_changed",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"hh.support_{{}}_{field}" for field in _SUPPORT_FIELDS}
_BUILT_FROM_VARIABLES |= {
    f"src.{{}}.rental_spread_{{}}_{field}" for field in ("amount", "years", "year", "near_acquisition")
} | {f"src.{{}}.rental_furniture_{{}}_{field}" for field in ("cost", "years", "date")}
_BUILT_FROM_VARIABLES |= {f"hh.energy_{{}}_{field}" for field in _ENERGY_FIELDS}
_FUND_FIELDS = ("type", "value_start", "value_end", "distributions", "months_before")
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.fund_{{}}_{field}" for field in _FUND_FIELDS}
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.foreign_tax_{{}}_{field}" for field in ("income", "paid", "notional")}
_ABROAD_FIELDS = (
    "state", "type", "method", "income", "costs", "extraordinary", "tax_paid", "deduct_tax", "proof",
    "untaxed_reasons", "eu_eea", "active_business", "border_commuter", "border_days_away", "border_full_time",
    "border_work_days", "border_obstacles", "border_gross",
    "german_rules", "in_german_income", "wage_tax_withheld",
)  # fmt: skip
_TRIP_ABROAD_FIELDS = (
    "place", "days_full", "days_partial", "full_breakfast_days", "full_lunch_days", "full_dinner_days",
    "part_breakfast_only_days", "part_one_main_meal_days", "part_breakfast_main_days", "part_two_meals_days",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.abroad_{{}}_{field}" for field in _ABROAD_FIELDS}
_BUILT_FROM_VARIABLES |= {f"src.{{}}.trip_abroad_{{}}_{field}" for field in _TRIP_ABROAD_FIELDS}
_ASSET_FIELDS = (
    "kind", "method", "net_price", "vat", "year", "month", "life_years", "private_share",
    "book_value", "special",
    "special_prior", "prior_profit", "iab_addition", "iab_reduction",
    "disposal_month", "sale_price", "sale_vat", "building_class", "from_private", "original_cost",
    "prior_depreciation", "used_for_income", "within_three_years",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"src.{{}}.eur_asset_{{}}_{field}" for field in _ASSET_FIELDS}
_BUILT_FROM_VARIABLES |= {"src.{}.eur_gift_{}_amount"}
_DISPOSAL_FIELDS = (
    "disposal", "disposal_date", "disposal_incapable", "disposal_allowance_request",
    "disposal_allowance_used_before", "disposal_reduced_rate", "disposal_reduced_rate_used_before",
)  # fmt: skip
_PARTICIPATION_FIELDS = (
    "type", "kind", "share", "special_result", "more", "rare_cases", "partial_income",
    "partial_income_included", "loss_not_deductible", "loss_offset", "extraordinary",
    "extraordinary_concentrated", "trade_tax_base", "trade_tax_payable", "trade_tax_indirect",
    "construction_tax", "research_allowance", "disposal_gain", "disposal_partial_income",
)  # fmt: skip
_SHARE_SALE_FIELDS = (
    "event", "holding_percent", "sold_percent", "price", "costs", "acquisition_cost", "extra_costs",
    "later_costs", "loss_shares", "loss_predecessor",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"src.{{}}.{field}" for field in _DISPOSAL_FIELDS}
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.participation_{{}}_{f}" for f in _DISPOSAL_FIELDS + _PARTICIPATION_FIELDS}
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.share_sale_{{}}_{field}" for field in _SHARE_SALE_FIELDS}
_BUILT_FROM_VARIABLES |= {
    f"src.{{}}.rental_vat_{field}" for field in ("collected", "refunded", "paid", "input")
}
_BUILT_FROM_VARIABLES |= {"tp.{}.abroad_tax_withheld", "tp.{}.abroad_solidarity_withheld"}
_CAR_FIELDS = (
    "asset", "list_price", "fuel", "acquired", "electric_range", "co2", "battery_kwh", "registration_year",
    "mostly_business", "method", "private_months", "running_costs", "lease_costs", "interest",
    "commute_months", "family_trips", "total_km", "private_km", "commute_driven_km", "family_driven_km",
    "costs_with_vat",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"src.{{}}.eur_car_{{}}_{field}" for field in _CAR_FIELDS}
_BUILT_FROM_VARIABLES |= {f"src.{{}}.eur_care_child_{{}}_{field}" for field in ("hours", "months", "days")}
_BUILT_FROM_VARIABLES |= {f"tp.{{}}.volunteer_{kind}_paid_tax_free" for kind in ("instructor", "honorary")}
_BUILT_FROM_VARIABLES |= {
    f"tp.{{}}.side_job_{kind}_{field}" for kind in ("instructor", "honorary") for field in ("pay", "costs")
} | {"tp.{}.benefit_foreign"}
_CASH_GROUPS = (
    "revenue", "revenue_tax_free", "vat_collected", "vat_refunded", "private_use", "other_income", "goods",
    "services", "staff", "rent", "insurance", "office", "advertising", "consulting", "training", "repairs",
    "other_costs", "input_vat", "vat_paid", "interest_investment", "interest_other",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {f"src.{{}}.eur_{group}" for group in _CASH_GROUPS}
_FARM_USES = (
    "vineyard", "fruit", "vegetables_outdoor", "vegetables_glass", "flowers_outdoor", "flowers_glass",
    "nursery",
    "asparagus", "hops", "inland_fishery", "ponds", "fish_farming", "bees", "migratory_sheep",
    "christmas_trees",
)  # fmt: skip
_FARM_FIELDS = (
    "months", "months_in_year", "profit", "area", "animal_units", "forest_area", "other_use_profit",
    "wood_felled",
    "wood_standing", "wood_costs", "forest_other", "special_gains", "commercial_receipts", "rent_receipts",
    "capital_receipts", "wood_income", "wood_volume", "wood_volume_damage",
)  # fmt: skip
_BUILT_FROM_VARIABLES |= {
    f"src.{{}}.farm_year_{{}}_{field}" for field in (*_FARM_FIELDS, *(f"use_{use}" for use in _FARM_USES))
}
_BUILT_FROM_VARIABLES |= {f"src.{{}}.rental_monument_{{}}_{field}" for field in ("cost", "completion_year")}
_BUILT_FROM_VARIABLES |= {
    f"hh.monument_{{}}_{field}" for field in ("kind", "cost", "completion_year", "income_use", "obstacles")
}


# Engine keys a year does not ask for, with the parameter that switches the rule off in that year.
_NOT_IN_YEAR = {
    "src.{}.association_fees": "employment.union_fees_beside_lump_sum",
    "src.{}.pension_union_fees": "employment.union_fees_beside_lump_sum",
    "src.{}.service_pension_union_fees": "employment.union_fees_beside_lump_sum",
    "src.{}.active_pension_tax_free": "employment.active_pension_monthly",
    "src.{}.active_pension_missed": "employment.active_pension_monthly",
    "src.{}.active_pension_full_health": "employment.active_pension_monthly",
    "tp.{}.active_pension_months": "employment.active_pension_monthly",
    "src.{}.dhh_service_housing": "foreign.double_household_abroad_capped",
}


# Until 2024 the wage tax certificate shows them beside the gross wage.
_BESIDE_GROSS = {"src.{}.reduced_wages"} | {
    f"src.{{}}.reduced_{tax}" for tax in ("wage_tax", "solidarity_withheld", "church_tax_withheld")
}


# The energy lump sum of pensioners counts in 2023 if it was paid late (§ 22 Nr. 1 Satz 3 Buchst. c EStG).
_ENERGY = {"src.{}.pension_energy_payment"}
_FUND_ADVANCE = {"tp.{}.fund_items"} | {
    f"tp.{{}}.fund_{{}}_{field}"
    for field in ("type", "value_start", "value_end", "distributions", "months_before")
}


def _switched_off(year: int) -> set[str]:
    def number(name: str) -> Decimal:
        return Decimal(str(load_parameters(year).get(name).value))

    off = {key for key, name in _NOT_IN_YEAR.items() if number(name) == 0}
    if number("employment.reduced_wages_in_gross") == 1:
        off |= _BESIDE_GROSS
    if year < number("rental.pv_new_rules_from_year"):
        off.add("src.{}.rental_pv_before_2025")
    if number("capital.advance_lump_sum_base_rate_previous_year") < 0:
        off |= _FUND_ADVANCE
    if year != 2023:
        off |= _ENERGY
    return off


def test_catalogue_years_exist() -> None:
    assert available_years() == (2023, 2024, 2025, 2026)


@pytest.mark.parametrize("year", available_years())
def test_line_numbers_stand_only_in_the_texts_of_their_year(year: int) -> None:
    numbered = [
        key for key, text in load_catalogue(year).texts.items() if re.search(r"Zeilen? \d", text.form)
    ]
    assert bool(numbered) == (year == 2025)


def test_only_rules_that_do_not_exist_in_a_year_are_not_asked() -> None:
    older = {"src.{}.rental_pv_before_2025"}
    assert _switched_off(2023) == set(_NOT_IN_YEAR) | older | _FUND_ADVANCE
    assert _switched_off(2024) == set(_NOT_IN_YEAR) | older | _ENERGY
    assert _switched_off(2025) == set(_NOT_IN_YEAR) | _BESIDE_GROSS | _ENERGY
    assert _switched_off(2026) == _BESIDE_GROSS | _ENERGY
    asked = {year: {_normalise(e.key) for e in load_catalogue(year).entries} for year in available_years()}
    assert asked[2026] - asked[2025] == set(_NOT_IN_YEAR)
    assert asked[2025] <= asked[2026]
    assert asked[2025] - asked[2024] == older
    assert asked[2024] - asked[2025] == _BESIDE_GROSS
    assert asked[2024] - asked[2023] == _FUND_ADVANCE
    assert asked[2023] - asked[2024] == _ENERGY


@pytest.mark.parametrize("year", available_years())
def test_every_engine_key_has_an_entry_and_texts(year: int) -> None:
    catalogue = load_catalogue(year)
    patterns = {_normalise(entry.key) for entry in catalogue.entries}
    wanted = {_normalise(t) for t in _engine_templates()} | _BUILT_FROM_VARIABLES
    # Engine templates that are only prefixes of a longer built key (for example `tp.{}` or `src.{}.`).
    wanted = {t for t in wanted if re.search(r"\.[a-z][a-z0-9_]*$", t) and not t.endswith("_")}
    wanted -= _switched_off(year)
    missing = sorted(t for t in wanted if t not in patterns and not any(p.startswith(t) for p in patterns))
    assert missing == [], f"Engine keys without catalogue entry: {missing}"
    for entry in catalogue.entries:
        text = catalogue.texts[entry.key]
        assert text.question.endswith("?")
        assert text.help and text.where_to_find and text.form


@pytest.mark.parametrize("year", available_years())
def test_every_entry_is_used_by_the_engine(year: int) -> None:
    source = "\n".join(path.read_text(encoding="utf-8") for path in NODES.glob("*.py"))
    for entry in load_catalogue(year).entries:
        field = entry.key.rsplit(".", 1)[1]
        body = "[a-z0-9_]+".join(re.escape(part) for part in re.split(r"\{\w+\}", field))
        whole = re.compile(r"(?<![a-z0-9_])" + body + r"(?![a-z0-9_])")
        read_literally = whole.search(source) is not None
        assert read_literally or _normalise(entry.key) in _BUILT_FROM_VARIABLES, (
            f"{entry.key} is not read by the engine"
        )


@pytest.mark.parametrize("year", available_years())
def test_nodes_have_texts_and_exist(year: int) -> None:
    from steuerkern.engine import registry

    names = set(registry.names())
    catalogue = load_catalogue(year)
    assert set(catalogue.nodes) <= names
    from steuerkern.calculation import RESULT_NODES

    assert set(RESULT_NODES) <= set(catalogue.nodes)


def test_check_value_normalises() -> None:
    entry = load_catalogue(2026).match("src.s1.gross_wage")
    assert entry is not None
    assert entry.entry.check_value("1000") == "1000.00"
    with pytest.raises(ValueError):
        entry.entry.check_value("1000.123")


def test_days_are_stored_in_order_and_once() -> None:
    found = load_catalogue(2026).match("src.s1.company_car_days")
    assert found is not None
    check = found.entry.check_value
    assert check("2026-03-04,2026-01-05,2026-03-04") == "2026-01-05,2026-03-04"
    assert check("none") == "none"
    for wrong in ("2026-02-30", "4.3.2026", "2026-01-05,", "2025-12-31,2026-01-05"):
        with pytest.raises(ValueError):
            check(wrong)


def test_claim_kinds_known_to_the_app_cover_the_engine() -> None:
    from steuerkern.model import CLAIM_KINDS

    source = "\n".join(
        path.read_text(encoding="utf-8") for path in Path(steuerkern.__file__).parent.rglob("*.py")
    )
    used = (
        set(re.findall(r"\.claim\(\s*\"([a-z0-9_]+)\"", source))
        | set(re.findall(r"claim\.kind == \"([a-z0-9_]+)\"", source))
        | set(re.findall(r"^[A-Z_]*CLAIM = \"([a-z0-9_]+)\"", source, re.M))
    )
    assert used == CLAIM_KINDS
    assert used  # the scan finds the claims the engine reads


@pytest.mark.parametrize("year", available_years())
def test_always_asked_entries_are_engine_inputs_of_the_employer_certificate(year: int) -> None:
    catalogue = load_catalogue(year)
    always = [entry for entry in catalogue.entries if entry.ask == "always"]
    # Until 2024 the certificate has severance beside the gross wage (Nr. 10).
    beside = load_parameters(year).get("employment.reduced_wages_in_gross").value == 0
    assert [entry.key.rsplit(".", 1)[1] for entry in always] == [
        "tax_class", "gross_wage", "wage_tax", "solidarity_withheld", "church_tax_withheld",
        "pension_employer", "pension_employee", "health_employee", "care_employee",
        # The company car is not on the certificate, but every employee is asked for it.
        "unemployment_employee", "health_sick_pay", "company_car", "employer_subsidy",
        *(["reduced_wages"] if beside else []),
    ]  # fmt: skip
    source = "\n".join(path.read_text(encoding="utf-8") for path in NODES.glob("*.py"))
    for entry in always:
        field = entry.key.rsplit(".", 1)[1]
        assert re.search(r"(?<![a-z0-9_])" + field + r"(?![a-z0-9_])", source), f"{entry.key} is not read"
        assert entry.section == "work"
        assert catalogue.texts[entry.key].help


@pytest.mark.parametrize("year", available_years())
def test_person_questions_have_a_named_wording(year: int) -> None:
    catalogue = load_catalogue(year)
    for entry in catalogue.entries:
        if entry.entity in ("taxpayer", "child"):
            named = catalogue.texts[entry.key].question_named
            assert named and "{name}" in named and named.endswith("?"), entry.key


def test_single_parent_months_only_with_a_child() -> None:
    entry = next(e for e in load_catalogue(2026).entries if e.key.endswith(".single_parent_months"))
    assert entry.only_with == "child"


@pytest.mark.parametrize("year", available_years())
def test_every_engine_node_has_german_texts(year: int) -> None:
    from steuerkern.engine import registry

    catalogue = load_catalogue(year)
    assert sorted(set(registry.names()) - set(catalogue.nodes)) == []


@pytest.mark.parametrize("year", available_years())
def test_shown_citations_are_statute_references_without_english(year: int) -> None:
    import re

    from opensteuer_app.api import _statute_citation
    from steuerkern.engine import registry

    catalogue = load_catalogue(year)
    allowed = {
        "Abs",
        "Satz",
        "Nr",
        "Buchst",
        "Alt",
        "und",
        "bis",
        "EStG",
        "EStDV",
        "SGB",
        "BGB",
        "AO",
        "KStG",
        "BKGG",
        "V",
        "VI",
        "IV",
        "SolZG",
        "InvStG",
        "VermBG",
    }
    for name in registry.names():
        for definition in (
            registry._nodes[name] if isinstance(registry._nodes[name], list) else [registry._nodes[name]]
        ):
            shown = _statute_citation(catalogue, name, definition.citation)
            words = set(re.findall(r"[A-Za-zÄÖÜäöü]{2,}", shown))
            assert words <= allowed, f"{name}: {shown}"


@pytest.mark.parametrize("year", available_years())
def test_repeated_entries_name_an_existing_count_entry(year: int) -> None:
    catalogue = load_catalogue(year)
    counts = {entry.key.rsplit(".", 1)[1]: entry for entry in catalogue.entries}
    repeated = [entry for entry in catalogue.entries if "{n}" in entry.key]
    assert repeated
    for entry in repeated:
        count = counts[entry.repeat or ""]
        assert count.entity == entry.entity
        assert "{n}" not in count.key
        assert count.type == "number" and count.whole and count.max is not None


def test_a_repeated_entry_without_a_count_is_rejected() -> None:
    from opensteuer_app.catalogue import Entry

    with pytest.raises(ValueError, match="repeat"):
        Entry(
            key="src.{source}.item_{n}_price",
            type="amount",
            section="work",
            entity="source",
            screen="business",
        )


@pytest.mark.parametrize("year", available_years())
def test_every_entry_has_a_topic_or_is_always_asked(year: int) -> None:
    catalogue = load_catalogue(year)
    for entry in catalogue.entries:
        assert (entry.topic is None) == (entry.key in catalogue.always_asked), entry.key


@pytest.mark.parametrize("year", available_years())
def test_every_topic_asks_something_or_is_unsupported(year: int) -> None:
    catalogue = load_catalogue(year)
    for topic in catalogue.topics:
        opens = any(other.requires == topic.id for other in catalogue.topics)
        used = any(entry.topic == (topic.reuses or topic.id) for entry in catalogue.entries)
        assert topic.unsupported or used or opens, topic.id
        if topic.unsupported:
            assert catalogue.topic_texts[topic.id].reason, topic.id


@pytest.mark.parametrize("year", available_years())
def test_no_group_screen_has_more_than_eight_tiles(year: int) -> None:
    catalogue = load_catalogue(year)
    for group in {topic.group for topic in catalogue.topics}:
        assert sum(topic.group == group for topic in catalogue.topics) <= 8, group


@pytest.mark.parametrize("year", available_years())
def test_without_a_topic_only_the_always_asked_entries_remain(year: int) -> None:
    catalogue = load_catalogue(year)
    asked = [entry.key for entry in catalogue.entries if entry.topic is None]
    assert sorted(asked) == sorted(catalogue.always_asked)
    assert {"tp.{taxpayer}.birth_date", "tp.{taxpayer}.church_member", "src.{source}.gross_wage"} <= set(
        asked
    )


@pytest.mark.parametrize("year", available_years())
def test_tips_are_short_cited_and_take_amounts_from_the_rules(year: int) -> None:
    catalogue = load_catalogue(year)
    assert catalogue.tips
    for key, tip in catalogue.tips.items():
        assert "§" in tip.citation, key
        assert "€" not in tip.text and "%" not in tip.text, f"{key}: amounts belong to the rule files"
        filled = catalogue.tip_text(tip)
        assert len(filled) <= 140 and "{" not in filled, key
    assert "1.230\u00a0€" in catalogue.tip_text(catalogue.tips["job"])
    assert "0,38\u00a0€" in catalogue.tip_text(catalogue.tips["commute"])


def test_repeated_yaml_keys_are_rejected() -> None:
    from steuerkern.yaml_loader import load_text

    assert load_text("a: {b: 1}\nc: 2") == {"a": {"b": 1}, "c": 2}
    with pytest.raises(ValueError, match="Repeated keys"):
        load_text("precheck: {a: 1}\nprecheck: {b: 2}")


_SECTIONS = {
    "entries": [{"key": "a", "max": "1"}, {"key": "b", "max": "2"}],
    "topics": {"x": {"label": "X"}},
}


def test_differences_change_remove_and_add() -> None:
    result = _with_differences(
        _SECTIONS,
        {
            "entries": {"change": {"a": {"max": "3"}}, "remove": ["b"], "add": [{"key": "c", "max": "4"}]},
            "topics": {"add": {"y": {"label": "Y"}}},
        },
    )
    assert list(_by_id("entries", result["entries"]).values()) == [
        {"key": "a", "max": "3"},
        {"key": "c", "max": "4"},
    ]
    assert result["topics"] == {"x": {"label": "X"}, "y": {"label": "Y"}}


@pytest.mark.parametrize(
    "differences",
    [
        {"entry": {"remove": ["a"]}},
        {"entries": {"replace": {"a": {}}}},
        {"entries": {"remove": ["c"]}},
        {"entries": {"change": {"c": {"max": "3"}}}},
        {"entries": {"change": {"a": {"max": "1"}}}},
        {"entries": {"add": [{"key": "a"}]}},
        {"topics": {"change": {"y": {"label": "Y"}}}},
    ],
)
def test_a_difference_that_hits_nothing_is_an_error(differences: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _with_differences(_SECTIONS, differences)


def test_texts_name_the_year_and_its_amounts() -> None:
    old, new = load_catalogue(2025), load_catalogue(2026)
    party = "hh.party_donations"
    assert "825" in old.texts[party].help and "1.650" in new.texts[party].help
    # § 9 Abs. 1 Satz 3 Nr. 4 EStG: two tiers until 2025, one rate from 2026.
    tips = [load.as_payload()["tips"]["commute"]["text"] for load in (old, new)]
    assert "0,30" in tips[0] and "0,38" in tips[0]
    assert "0,30" not in tips[1] and "0,38" in tips[1]
    payload = json.dumps(old.as_payload(), ensure_ascii=False)
    assert "{year}" not in payload and "{param:" not in payload


@pytest.mark.parametrize("year", available_years())
def test_adult_child_questions_follow_the_year(year: int) -> None:
    # Of age by 1 December of the year, and under 25 (seeking work: under 21) at its start.
    entries = {entry.key: entry.required for entry in load_catalogue(year).entries}

    def birth(key: str) -> Condition:
        condition = entries["child.{child}." + key]
        assert isinstance(condition, Condition)
        return condition.also or condition

    for key in ("training_all_year", "training_from", "first_training_done", "job_seeking_from"):
        oldest = 21 if key == "job_seeking_from" else 25
        assert (birth(key).when, birth(key).before, birth(key).since) == (
            "birth_date",
            f"{year - 18}-12-02",
            f"{year - oldest}-01-02",
        )
