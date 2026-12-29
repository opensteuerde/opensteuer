"""Work in the own home (§ 35a EStG): the claim before the tax limit, with the caps per household.

The reduction itself (limited to the tax that is left) is the node `household_reduction` in `tax.py`.
"""

from __future__ import annotations

from steuerkern.engine import Calc
from steuerkern.geld import Euro, ab_cent, prozent
from steuerkern.nodes._common import ZERO, fraction_of, is_joint, shared_amount, total, whole_number
from steuerkern.nodes.other_burdens import burden_services

_HALF = 2
_PERCENT = 100
_MAX_PERSONS = 50  # upper bound of persons in the household (plausibility only)
# Kind of costs: the answer for the household and the cap of the kind.
_KINDS = {
    "minijob": ("hh.household_minijob", "reductions.household_minijob_cap"),
    "services": ("hh.household_services", "reductions.household_services_cap"),
    "craftsmen": ("hh.craftsmen_labour", "reductions.craftsmen_cap"),
}
Claims = dict[str, Euro]


def _twenty_percent(c: Calc, amount: Euro) -> Euro:
    rate = prozent(c.param_number("reductions.household_reduction_rate"))
    return amount.mal(rate, ab_cent("§ 35a EStG (no rounding stated, cents kept)"))


def _single_caps(c: Calc, highest: Claims, caps: Claims) -> Claims:
    """Caps of a person who is not assessed jointly (BMF 09.11.2016, Rn. 53 to 55).

    With another adult in the household all year each has half of the caps, or the part both agreed on and
    told the tax office. Who had a household alone for a part of the year has the full caps.
    """
    halves = {
        kind: fraction_of(cap, 1, _HALF, ab_cent("BMF 09.11.2016, Rn. 53 (half cap, exact)"))
        for kind, cap in caps.items()
    }
    above_half = any(highest[kind] > halves[kind] for kind in caps)
    # Without a claim above half a cap the answers only matter if an agreement leaves less than half.
    if above_half:
        shared, agreed = c.flag("hh.shared_household"), False
    else:
        shared, agreed = (
            c.flag("hh.shared_household", False),
            c.flag("hh.household_split_agreed", False),
        )
        if not agreed:
            return caps
    if not shared or c.flag(f"tp.{c.assessment.taxpayer_ids()[0]}.own_household_part_year"):
        return caps
    agreed = agreed or c.flag("hh.household_split_agreed")
    if agreed:
        return {
            kind: fraction_of(
                cap,
                whole_number(c, f"hh.household_split_{kind}", _PERCENT, required=highest[kind] > ZERO),
                _PERCENT,
                ab_cent("BMF 09.11.2016, Rn. 53 (agreed split)"),
            )
            for kind, cap in caps.items()
        }
    others = whole_number(c, "hh.household_others", _MAX_PERSONS, required=True)
    if others != 1:
        raise c.unsupported(
            "household_caps_several_persons",
            "The caps of § 35a EStG with several other adults in the household and without an agreed split "
            "are not settled (BMF 09.11.2016, Rn. 53, only names two persons)",
            "hh.household_others",
        )
    return halves


def _own_households(c: Calc, highest: Claims, caps: Claims) -> list[Claims] | None:
    """20 % of the costs of the two former own households if each spouse had one (Rn. 54, example 12).

    None for one common set of caps. Only asked if the costs of the couple exceed a cap.
    """
    if not any(highest[kind] > caps[kind] for kind in caps):
        return None
    people = c.assessment.taxpayer_ids()
    alone = [c.flag(f"tp.{tid}.own_household_part_year") for tid in people]
    if not any(alone):
        return None
    if not all(alone):
        raise c.unsupported(
            "household_caps_one_own",
            "The caps of § 35a EStG where only one spouse had an own household for a part of the year are "
            "not settled (BMF 09.11.2016, Rn. 54, names two former households)",
            f"tp.{people[alone.index(False)]}.own_household_part_year",
        )
    return [
        {
            kind: _twenty_percent(c, c.amount(f"tp.{tid}.own_household_{kind}"))
            if highest[kind] > caps[kind]
            else ZERO
            for kind in caps
        }
        for tid in people
    ]


def _with_two_caps(claim: Euro, cap: Euro, former: list[Euro]) -> Euro:
    """The costs of each former household have one cap; the common ones fill what is left of both."""
    alone = total(min(part, cap) for part in former)
    common = max(ZERO, claim - total(former))
    return alone + min(common, cap + cap - alone)


def household_claim(c: Calc) -> Euro:
    """20 % of the three kinds of costs within the caps, before the limit by the tax.

    Costs that are burdens under § 33 too count as far as the reasonable burden swallows them
    (`burden_services_share`). The law leaves open which of them those are, so they go where a cap still has
    room: the result is the lower of the reduction without them plus 20 % of the share, and the
    reduction with all of them.
    """
    inside = burden_services(c)
    base = {kind: _twenty_percent(c, shared_amount(c, fact)) for kind, (fact, _) in _KINDS.items()}
    full = {
        kind: _twenty_percent(c, shared_amount(c, fact) + inside[kind]) for kind, (fact, _) in _KINDS.items()
    }
    if total(full.values()) == ZERO:
        return ZERO
    caps = {kind: c.param_amount(cap) for kind, (_, cap) in _KINDS.items()}
    former = _own_households(c, full, caps) if is_joint(c) else None
    if not is_joint(c):
        caps = _single_caps(c, full, caps)

    def reduction(claims: Claims) -> Euro:
        if former is None:
            return total(min(claims[kind], caps[kind]) for kind in caps)
        return total(
            _with_two_caps(claims[kind], caps[kind], [part[kind] for part in former])
            if full[kind] > c.param_amount(_KINDS[kind][1])
            else claims[kind]
            for kind in caps
        )

    if former is not None:
        for kind in caps:
            if total(part[kind] for part in former) > base[kind]:
                raise c.unsupported(
                    "own_household_above_total",
                    f"tp.<id>.own_household_{kind}: the costs of the former households exceed the total",
                    _KINDS[kind][0],
                )
    share = c.get("burden_services_share")
    if share == ZERO:
        return reduction(base)
    return min(reduction(base) + _twenty_percent(c, share), reduction(full))
