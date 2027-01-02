"""Questions with numbers in them, worked out with the values of the rule files.

Each function knows one subject. It takes what the message says (said.py), calculates only where that is
unambiguous, shows every number it used, and names the one fact that is missing. It returns None if the
message is about something else or says too little; then the plain guide answers.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from steuerkern.geld import geteilt_durch, kaufmaennisch_cent, kaufmaennisch_euro

from opensteuer_app.assist.guides import Steps
from opensteuer_app.assist.knowledge import german_number
from opensteuer_app.assist.said import Number, Said
from opensteuer_app.explanations import amount_text, filled, value_of

__all__ = ["Row", "Topic", "Worked", "commute_row", "home_office_row", "work_out"]

_CENT = kaufmaennisch_cent("Anzeige")
_WHOLE = kaufmaennisch_euro("Anzeige")
_ZERO = Decimal(0)
_TIMES, _MINUS = "\u00d7", "\u2212"
_MONTH_NAMES = (
    *("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli"),
    *("August", "September", "Oktober", "November", "Dezember"),
)
_LOW_VALUE = "employment.low_value_asset_limit_net"
_SIDE_INCOME = "employment.mandatory_assessment_side_income_threshold"


@dataclass(frozen=True)
class Row:
    label: str
    # How the amount came about, in the words of the question.
    how: str
    amount: Decimal


@dataclass(frozen=True)
class Topic:
    title: str
    text: str
    law: tuple[str, ...]
    rows: tuple[Row, ...] = ()
    total: Row | None = None
    # The form it goes into.
    form: str | None = None
    steps: Steps | None = None
    source: str | None = None


@dataclass(frozen=True)
class Worked:
    id: str
    lead: str
    topics: tuple[Topic, ...]
    # What only the person knows and the answer depends on.
    missing: str | None = None
    # Guides this already answers.
    covers: frozenset[str] = frozenset()
    # Patterns of questions of the catalogue.
    open: tuple[str, ...] = ()
    next: tuple[str, ...] = field(default=())


# -- values -------------------------------------------------------------------------------------------------


def _law(year: int, name: str) -> Decimal:
    value, _ = value_of(year, name)
    return Decimal(value)


def _table(year: int, name: str) -> Mapping[str, Decimal]:
    value, _ = value_of(year, name)
    assert isinstance(value, Mapping)
    return value


def _money(value: Decimal) -> str:
    return amount_text(_CENT.anwenden(value))


def _of(value: Decimal, percent: Decimal) -> Decimal:
    return _CENT.anwenden(value * geteilt_durch(percent, 100))


def _known(year: int) -> bool:
    return year in (2023, 2024, 2025, 2026)


def _yearly(number: Number) -> tuple[Decimal, str]:
    """An amount for the whole year and how it came about."""
    if number.monthly:
        return number.value * 12, f"12 {_TIMES} {_money(number.value)}"
    return number.value, ""


# -- work ---------------------------------------------------------------------------------------------------

_HOME = r"home ?-?office|zuhause|zu hause|daheim"
_WAY = r"\bkm\b|kilometer|arbeit\b|buero|firma|betrieb|gefahren|pendel|fahr"


def _commute(year: int, days: Decimal, km: Decimal) -> tuple[Decimal, str]:
    tiers = sorted(
        (int(start), rate) for start, rate in _table(year, "employment.commuting_allowance_tiers").items()
    )
    total, words = _ZERO, []
    for (start, rate), following in zip(tiers, [*tiers[1:], None], strict=True):
        last = min(km, Decimal(following[0] - 1)) if following else km
        part = last - (start - 1)
        if part > 0:
            total += part * rate
            words.append(f"{german_number(part)} km {_TIMES} {_money(rate)}")
    how = (
        f"{days} Tage {_TIMES} ({' + '.join(words)})"
        if len(words) > 1
        else f"{days} Tage {_TIMES} {words[0]}"
    )
    return total * days, how


def commute_row(year: int, days: Decimal, km: Decimal, *, own_car: bool) -> Row:
    """The way to work of a year; without an own car the law caps it."""
    amount, how = _commute(year, days, km)
    cap = _law(year, "employment.commuting_allowance_cap")
    if amount > cap and not own_car:
        how, amount = f"{how}, ohne eigenes Auto höchstens {_money(cap)}", cap
    return Row("Weg zur Arbeit", how, _CENT.anwenden(amount))


def home_office_row(year: int, given: Decimal) -> Row:
    most = _law(year, "employment.home_office_max_days")
    days, rate = min(given, most), _law(year, "employment.home_office_daily_rate")
    more = f", mehr als {most} Tage zählen nicht" if given > most else ""
    return Row("Homeoffice", f"{days} Tage {_TIMES} {_money(rate)}{more}", days * rate)


def _work(said: Said, year: int) -> Worked | None:
    if said.has(r"vermiet|zweitwohnung|zweite wohnung|doppelte haushalt|nebenbei|selb?st(?:st)?aendig"):
        return None
    km = said.near(r"\bkm\b|kilometer", "km")
    about_way = km is not None and said.has(r"arbeit|buero|firma|betrieb|pendel|\bjob\b")
    home = said.near(_HOME, "days")
    way = said.near(_WAY, "days") if about_way else None
    if way is not None and way == home:
        # "An 100 Tagen Homeoffice, 20 km Arbeitsweg": the days belong to one of them only.
        way = None
    if (home is None and not about_way) or any(n.weekly for n in (home, way) if n):
        return None
    if km is not None and (km.value != km.value.to_integral_value() or km.value > 500):
        return None
    if sum((n.value for n in (home, way) if n), _ZERO) > 366:
        return None
    lump_sum = _law(year, "employment.employee_lump_sum")
    rows: list[Row] = []
    law: list[str] = []
    texts: list[str] = []
    missing = None
    if about_way and km is not None and way is None and home is None:
        once, how = _commute(year, Decimal(1), km.value)
        return Worked(
            "work",
            f"Für {km.value} Kilometer zählen {_money(once)} an jedem Tag, an dem du hinfährst.",
            (
                Topic(
                    "So rechnet es sich",
                    "Es zählt nur der Hinweg. Ob Auto, Bahn oder Rad, ist für den Betrag egal.",
                    ("§ 9 Abs. 1 Satz 3 Nr. 4 EStG",),
                    (Row("Ein Arbeitstag", how.removeprefix(f"1 Tage {_TIMES} "), once),),
                    form="Anlage N",
                ),
            ),
            "An wie vielen Tagen bist du im Jahr hingefahren?",
            frozenset({"commute", "commute_new", "work_lump_sum"}),
            ("src.{source}.commuting_km",),
            ("Was kann ich beim Homeoffice absetzen?",),
        )
    if km is not None and way is not None:
        own_car = said.has(r"\bauto\b|\bpkw\b|\bwagen\b")
        rows.append(commute_row(year, way.value, km.value, own_car=own_car))
        law.append("§ 9 Abs. 1 Satz 3 Nr. 4 EStG")
        grant = said.near(r"zuschuss|jobticket|fahrgeld|fahrtkostenzuschuss")
        if grant is not None:
            value, how = _yearly(grant)
            value = min(value, rows[0].amount)
            if said.has(r"pauschal|steuerfrei"):
                rows.append(Row("Zuschuss vom Arbeitgeber", how, -value))
                flat = said.has("pauschal")
                texts.append(
                    "Der Zuschuss zählt nicht als Lohn, senkt aber deine Fahrtkosten. "
                    f"Er steht in Zeile {18 if flat else 17} der Lohnsteuerbescheinigung."
                )
                law.append("§ 40 Abs. 2 EStG" if flat else "§ 3 Nr. 15 EStG")
            else:
                missing = (
                    "Steht der Zuschuss in Zeile 17 oder 18 deiner Lohnsteuerbescheinigung? Dann geht er ab."
                )
    elif about_way:
        missing = "An wie vielen Tagen bist du zur Arbeit gefahren?"
    if home is not None:
        rows.append(home_office_row(year, home.value))
        law.append("§ 4 Abs. 5 Satz 1 Nr. 6c EStG")
        if way is not None:
            texts.append("Ein Tag zählt meist nur einmal, als Fahrt oder als Homeoffice.")
    for words, name in (
        (r"laptop|computer|notebook|monitor|drucker|tablet", "Computer"),
        (r"schreibtisch|buerostuhl|werkzeug", "Arbeitsmittel"),
    ):
        bought = said.near(words)
        if bought is None:
            continue
        # The limit is without VAT; the price on the invoice has it.
        gross = _law(year, _LOW_VALUE) * (1 + geteilt_durch(_law(year, "employment.vat_rates.standard"), 100))
        if name == "Computer" or bought.value <= gross:
            rows.append(Row(name, "ganz im Jahr des Kaufs, ohne den privaten Anteil", bought.value))
        else:
            texts.append(
                f"Das Teil für {_money(bought.value)} verteilst du auf die Jahre, in denen du es nutzt."
            )
        law.append("§ 9 Abs. 1 Satz 3 Nr. 6 und 7 EStG")
    total = sum((row.amount for row in rows), _ZERO)
    law.append("§ 9a Satz 1 Nr. 1 EStG")
    if total > lump_sum:
        lead = (
            f"Für {year} kommst du auf {_money(total)}. Das sind {_money(total - lump_sum)} mehr als der "
            f"Pauschbetrag von {_money(lump_sum)}."
        )
    else:
        lead = (
            f"Für {year} kommst du auf {_money(total)}. Das bleibt unter dem Pauschbetrag von "
            f"{_money(lump_sum)}, der ohnehin zählt."
        )
    topics = [
        Topic(
            f"Deine Rechnung für {year}",
            " ".join(texts),
            tuple(dict.fromkeys(law)),
            tuple(rows),
            Row("Zusammen", "", total) if len(rows) > 1 else None,
            form="Anlage N",
        )
    ]
    other = next((y for y in said.years() if y != year and _known(y)), None)
    if other is not None and km is not None and way is not None:
        then, how = _commute(other, way.value, km.value)
        change = (
            f"Ab {other} zählt jeder Kilometer gleich viel, auch die ersten 20."
            if len(_table(other, "employment.commuting_allowance_tiers")) == 1
            and len(_table(year, "employment.commuting_allowance_tiers")) > 1
            else f"Für {other} gelten diese Werte."
        )
        new = [Row("Weg zur Arbeit", how, _CENT.anwenden(then)), *rows[1:]]
        topics.append(
            Topic(
                f"Das gilt {other}",
                f"{change} So sähe es mit denselben Tagen aus.",
                ("§ 9 Abs. 1 Satz 3 Nr. 4 EStG",),
                tuple(new),
                Row("Zusammen", "", sum((row.amount for row in new), _ZERO)) if len(new) > 1 else None,
            )
        )
    return Worked(
        "work",
        lead,
        tuple(topics),
        missing or "Hattest du noch andere Ausgaben für die Arbeit? Die kommen dazu.",
        frozenset(
            {"commute", "commute_new", "commute_home_office", "home_office", "work_lump_sum", "equipment"}
        ),
        ("src.{source}.commuting_days" if about_way else "src.{source}.home_office_days",),
    )


_SECOND = r"zweitwohnung|zweite wohnung|zweiter haushalt|doppelte haushaltsfuehrung|wohnung fuer die arbeit"


def _second_household(said: Said, year: int) -> Worked | None:
    if not said.has(_SECOND):
        return None
    rent = said.near(r"wohnung|miete|warm|kalt")
    furniture = said.near(r"moebel|einrichtung|eingerichtet|ausstattung")
    if rent is not None and (rent == furniture or not rent.monthly):
        rent = None
    if rent is None and furniture is None:
        return None
    cap = _law(year, "employment.double_household_accommodation_cap")
    since = said.month_near(r"seit|ab |angemietet|einzug|eingezogen")
    several = said.near(r"wohnung|gemietet|lang", "months")
    months = 12
    if since is not None and since[0] == year:
        months = 13 - since[1]
    elif since is not None and since[0] > year:
        return None
    elif several is not None and 0 < several.value <= 12:
        months = int(several.value)
    rows = []
    if rent is not None:
        counted = min(rent.value, cap)
        over = f", von {_money(rent.value)} zählt nur der Höchstbetrag" if rent.value > cap else ""
        rows.append(Row("Wohnung", f"{months} Monate {_TIMES} {_money(counted)}{over}", counted * months))
    if furniture is not None:
        rows.append(Row("Möbel", "zusätzlich zur Wohnung", furniture.value))
    if rent is not None:
        lead = f"Für {year} zählen {_money(rows[0].amount)} für die Wohnung."
        lead += " Die Möbel kommen dazu, sie fallen nicht unter den Höchstbetrag." if furniture else ""
    else:
        lead = f"Für die Zweitwohnung zählen höchstens {_money(cap)} im Monat."
        lead += " Möbel kommen dazu." if furniture or said.has("moebel") else ""
    first = ""
    if since is not None and since[0] == year and since[1] <= 10:
        first = f", bei dir etwa {_MONTH_NAMES[since[1] - 1]} bis {_MONTH_NAMES[since[1] + 1]}"
    topics = [
        Topic(
            "Wohnung und Möbel",
            filled(
                year,
                "Bis {param:procedure.furnishing_unchecked_amount} zusammen fragt das Finanzamt nicht, "
                "ob du die Möbel brauchst. "
                f"Ein Möbelstück bis {{param:{_LOW_VALUE}}} ohne Umsatzsteuer zählt sofort ganz. "
                "Teurere Stücke verteilst du auf die Jahre der Nutzung.",
            ),
            ("§ 9 Abs. 1 Satz 3 Nr. 5 EStG", "§ 6 Abs. 2 EStG"),
            tuple(rows),
            form="Anlage N-Doppelte Haushaltsführung",
        ),
        Topic(
            "Verpflegung",
            filled(
                year,
                f"Die Pauschalen gibt es nur für die ersten drei Monate{first}. Für einen ganzen Tag sind es "
                "{param:employment.meal_allowance_full_day}, für An- und Abreise je "
                "{param:employment.meal_allowance_partial_day}.",
            ),
            ("§ 9 Abs. 4a Satz 3, 4, 6 und 12 EStG",),
        ),
        Topic(
            "Fahrten nach Hause",
            "Eine Fahrt pro Woche zählt, gerechnet je Kilometer wie beim Weg zur Arbeit.",
            ("§ 9 Abs. 1 Satz 3 Nr. 5 Satz 5 und 6 EStG",),
        ),
    ]
    return Worked(
        "second_household",
        lead,
        tuple(topics),
        "Hast du am Heimatort eine eigene Wohnung und zahlst dort mit? Ohne sie zählt nichts davon.",
        frozenset({"commute", "commute_new", "rent", "private_costs", "second_household", "work_lump_sum"}),
        ("src.{source}.dhh_own_household", "src.{source}.double_household"),
    )


def _severance(said: Said, year: int) -> Worked | None:
    amount = said.near(r"abfindung")
    if not said.has("abfindung") or amount is None:
        return None
    paid = said.year_near(r"ausgezahlt|auszahlung|bekomm|ueberwiesen|gezahlt|erhalten|kommt") or year
    wage = said.near(r"verdien|brutto|gehalt|jahreslohn")
    wage = None if wage == amount else wage
    benefit = said.has(r"arbeitslos|\balg\b")
    lead = f"Die {_money(amount.value)} zählen für {paid}, denn es kommt auf den Tag der Auszahlung an."
    if paid >= 2025:
        lead += f" Gib für {paid} eine Steuererklärung ab, nur so bekommst du die günstigere Fünftelregelung."
        how = "Dein Arbeitgeber zieht erst einmal die volle Lohnsteuer ab. "
    else:
        lead += " Dafür gibt es die Fünftelregelung."
        how = "Dein Arbeitgeber durfte sie beim Lohn schon einrechnen. "
    missing: str | None = None
    test = (
        f"Die Regel gilt nur, wenn du {paid} insgesamt mehr bekommst, als du mit dem alten Job "
        "verdient hättest. "
        + ("Arbeitslosengeld zählt dabei mit." if benefit else "Auch neuer Lohn zählt dabei mit.")
    )
    if wage is not None:
        year_wage, _ = _yearly(wage)
        if amount.value > year_wage:
            test += f" {_money(amount.value)} sind mehr als {_money(year_wage)}, das spricht dafür."
        else:
            test += (
                f" {_money(amount.value)} allein reichen nicht, im alten Job waren es {_money(year_wage)}."
            )
            missing = f"Was hast du {paid} neben der Abfindung noch bekommen?"
    else:
        missing = "Wie hoch war dein Bruttolohn im Jahr davor? Ohne ihn weiß ich nicht, ob die Regel greift."
    topics = [
        Topic("Fünftelregelung", how + test, ("§ 34 Abs. 1 und 2 EStG", "§ 11 Abs. 1 EStG"), form="Anlage N")
    ]
    if benefit:
        topics.append(
            Topic(
                "Arbeitslosengeld",
                filled(
                    year,
                    "Es ist steuerfrei, erhöht aber den Steuersatz auf die Abfindung. Bei mehr als "
                    f"{{param:{_SIDE_INCOME}}} im Jahr musst du abgeben.",
                ),
                ("§ 32b Abs. 1 EStG", "§ 46 Abs. 2 Nr. 1 EStG"),
                form="Hauptvordruck",
            )
        )
    return Worked(
        "severance",
        lead,
        tuple(topics),
        missing,
        frozenset({"wage_replacement", "severance", "why_pay", "cannot_pay", "several_jobs"}),
        next=("Was ist die Fünftelregelung?", "Bis wann muss ich abgeben?"),
    )


# -- home and family ----------------------------------------------------------------------------------------

_CRAFT = (
    r"handwerker|arbeitslohn|arbeitskosten|lohnanteil|lohnkosten|\bbad\b|badezimmer|heizung|"
    r"maler|dach\b|dachdecker|"
    r"fenster|elektriker|klempner|renovier|saniert|sanierung|kueche"
)


def _craftsmen(said: Said, year: int) -> Worked | None:
    if said.has(r"vermiet|mieter zahlt") or not said.has(_CRAFT):
        return None
    labour = said.near(r"arbeitslohn|arbeitskosten|lohnanteil|lohnkosten|arbeitszeit|lohn\b")
    if labour is None:
        return None
    cash = said.near(r"\bbar\b|bargeld")
    cash = None if cash == labour else cash
    whole = said.near(r"gekostet|kostet|insgesamt|gesamt|rechnung")
    whole = (
        whole if whole not in (labour, cash) and whole is not None and whole.value > labour.value else None
    )
    grant = said.has(r"\bkfw\b|bafa|foerder|zuschuss|darlehen")
    cap, rate = _law(year, "reductions.craftsmen_cap"), _law(year, "reductions.household_reduction_rate")
    rows = [Row("Arbeitslohn", "laut Rechnung", labour.value)]
    if cash is not None:
        rows.append(Row("Bar bezahlt", "zählt nicht", -cash.value))
    base = labour.value - (cash.value if cash else _ZERO)
    if base < 0:
        return None
    off = min(_of(base, rate), cap)
    everything_cash = cash is None and said.has(r"\bbar\b") and not said.has("ueberwiesen")
    later = said.year_near(r"rate|ueberwiesen|gezahlt|bezahlt")
    split = later is not None and later != year
    if everything_cash:
        return None
    lead = (
        f"Höchstens {_money(base)} Arbeitslohn zählen, davon gehen {rate} % von deiner Steuer ab."
        if grant or split
        else f"{_money(off)} gehen direkt von deiner Steuer ab."
    )
    if grant:
        lead += " Ob überhaupt etwas zählt, hängt an der Förderung."
    capped = f", höchstens {_money(cap)} im Jahr" if _of(base, rate) > cap else ""
    topics = [
        Topic(
            "Was zählt",
            (
                f"Von den {_money(whole.value)} zählt nur die Arbeit, kein Material. "
                if whole
                else "Material zählt nicht. "
            )
            + "Du brauchst eine Rechnung und musst überwiesen haben.",
            ("§ 35a Abs. 3 EStG", "§ 35a Abs. 5 EStG"),
            tuple(rows),
            Row(
                "Weniger Steuer",
                f"{rate} % von {_money(base)}{capped}{', auf beide Jahre verteilt' if split else ''}",
                off,
            ),
            form="Anlage Haushaltsnahe Aufwendungen",
        )
    ]
    missing: list[str] = []
    if grant:
        topics.append(
            Topic(
                "Förderung",
                "Ist eine Maßnahme mit Zuschuss oder günstigem Kredit gefördert, fällt der Abzug für "
                "sie ganz weg. "
                "Das gilt auch für den Teil, den du selbst bezahlt hast. Andere Arbeiten zählen weiter.",
                ("§ 35a Abs. 3 Satz 2 EStG",),
            )
        )
        missing.append("Für welche Arbeiten genau war die Förderung?")
    if split:
        topics.append(
            Topic(
                "Zahlung in zwei Jahren",
                f"Jede Rate zählt in dem Jahr, in dem du sie überwiesen hast. Was du {later} gezahlt hast, "
                f"gehört in die Erklärung für {later}. Die {_money(cap)} gelten für jedes Jahr neu.",
                ("§ 11 Abs. 2 EStG", "§ 35a Abs. 3 EStG"),
            )
        )
        missing.append("Wie viel Arbeitslohn steckt in der letzten Rate?")
    return Worked(
        "craftsmen",
        lead,
        tuple(topics),
        " ".join(missing) or None,
        frozenset({"craftsmen", "craftsmen_cash", "rent", "receipts_send", "private_costs", "cannot_pay"}),
        ("hh.craftsmen_labour",),
        ("Kann ich als Mieter Nebenkosten absetzen?",),
    )


_CHILD = r"\bsohn\w*|tochter|\bkind\b|unser(?:e|em|en)? (?:aelteste|juengste)"
_LEARNS = r"studier|studium|student|\buni\b|ausbildung|\blehre\b|azubi|hochschule|master|bachelor"
_LEARNT = (
    r"(?:lehre|ausbildung|bachelor|studium)[^.!?]{0,30}(?:abgeschlossen|fertig|beendet|hinter sich)|"
    r"(?:abgeschlossen|fertig)\w*[^.!?]{0,20}(?:lehre|ausbildung|bachelor)|zweite ausbildung|zweitstudium"
)


def _adult_child(said: Said, year: int) -> Worked | None:
    if not (said.has(_CHILD) and said.has(_LEARNS)):
        return None
    ages = said.near(_CHILD + r"|ist|studier", "age")
    age = int(ages.value) if ages else None
    if age is None:
        for number in range(14, 31):
            if said.has(rf"(?:ist|wird|war) {number}\b(?! ?(?:%|€|euro|km|tage|stunden))"):
                age = number
    if age is None or age < 18:
        return None
    limit = int(_law(year, "children.child_age_limit_education"))
    hours = said.near(r"woche|arbeit|job", "hours")
    most = _law(year, "children.child_max_weekly_hours")
    learnt = said.has(_LEARNT)
    away = said.has(r"ander\w+ stadt|auswaerts|eigene wohnung|\bwg\b|wohnheim|ausgezogen|wohnt (?:nicht|in)")
    insurance = said.has(r"krankenversicherung|krankenkasse|versicherung")
    covers = frozenset({"minijob", "child_benefit", "insurance", "adult_child", "training_away"})
    if age >= limit:
        return Worked(
            "adult_child",
            f"Kindergeld und Kinderfreibetrag gibt es nur bis zum {limit}. Geburtstag.",
            (
                Topic(
                    "Was noch geht",
                    "Zahlt ihr den Unterhalt, kann er als außergewöhnliche Belastung zählen. "
                    "Was euer Kind selbst verdient oder besitzt, wird dabei angerechnet.",
                    ("§ 32 Abs. 4 EStG", "§ 33a Abs. 1 EStG"),
                    form="Anlage Unterhalt",
                ),
            ),
            "Wie viel habt ihr gezahlt, und was hat euer Kind selbst verdient?",
            covers,
            ("hh.support_paid",),
        )
    too_much = learnt and hours is not None and hours.value > most
    benefit = _law(year, "children.child_benefit_per_month")
    if too_much:
        lead = (
            "Kindergeld und Kinderfreibetrag fallen hier voraussichtlich weg, wegen mehr als "
            f"{most} Stunden Arbeit pro Woche."
        )
    else:
        lead = (
            "Kindergeld oder Kinderfreibetrag stehen euch weiter zu, solange euer Kind noch "
            f"nicht {limit} ist."
        )
        lead += " Der Minijob ändert daran nichts." if said.has("minijob") else ""
    earned = said.near(r"verdien|minijob|nebenjob|lohn")
    so_much = f", auch die {_money(earned.value)}" if earned is not None else ""
    how_much = f"Wie viel euer Kind verdient{so_much}, ist egal. "
    if learnt:
        how_much += (
            f"Weil eine Ausbildung schon abgeschlossen ist, darf es aber höchstens {most} Stunden "
            "pro Woche arbeiten. "
            "Ein Minijob zählt dabei nicht mit."
        )
    else:
        how_much += "Die Grenze bei den Arbeitsstunden gilt erst nach einer abgeschlossenen Ausbildung."
    topics = [
        Topic(
            "Kindergeld oder Freibetrag",
            how_much,
            ("§ 32 Abs. 4 EStG", "§ 31 EStG"),
            () if too_much else (Row("Kindergeld", f"12 {_TIMES} {_money(benefit)}", 12 * benefit),),
            form="Anlage Kind",
        )
    ]
    if away and not too_much:
        allowance = _law(year, "burdens.training_allowance")
        topics.append(
            Topic(
                "Wohnt auswärts",
                "Dafür gibt es einen Freibetrag. Er zählt nur für Monate mit Ausbildung und eigener Wohnung. "
                "Unterhalt könnt ihr neben dem Kindergeld nicht extra absetzen.",
                ("§ 33a Abs. 2 EStG",),
                (Row("Freibetrag im Jahr", "", allowance),),
                form="Anlage Kind",
            )
        )
    if insurance and not too_much:
        topics.append(
            Topic(
                "Krankenversicherung",
                "Zahlt ihr die Beiträge eures Kindes, könnt ihr sie wie eigene eintragen. "
                "Euer Kind darf sie dann nicht noch einmal angeben.",
                ("§ 10 Abs. 1 Nr. 3 Satz 2 EStG",),
                form="Anlage Kind",
            )
        )
    return Worked(
        "adult_child",
        lead,
        tuple(topics),
        f"Lief die Ausbildung das ganze Jahr {year}? Sonst zählen nur die Monate davon.",
        covers,
        ("child.{child}.education_away_months", "child.{child}.child_benefit_months"),
    )


def _childcare(said: Said, year: int) -> Worked | None:
    words = r"\bkita|kindergarten|tagesmutter|\bhort\b|babysitter|kinderbetreuung|krippe"
    cost = said.near(words)
    if cost is None or said.has(r"\bbar\b"):
        return None
    food = said.near(r"essen|mittagessen|verpflegung")
    food = None if food == cost else food
    paid, how = _yearly(cost)
    rows = [Row("Betreuung", how, paid)]
    if food is not None:
        meals, how = _yearly(food)
        rows.append(Row("Essen", f"{how}, zählt nicht" if how else "zählt nicht", -meals))
        paid -= meals
    if paid <= 0:
        return None
    share = value_of(year, "special-expenses.childcare_share")[0]
    part = _CENT.anwenden(geteilt_durch(paid * share["numerator"], share["denominator"]))
    cap = _law(year, "special-expenses.childcare_cap_per_child")
    words_of_share = f"{share['numerator']}/{share['denominator']} von {_money(paid)}"
    over = f", höchstens {_money(cap)} je Kind" if part > cap else ""
    counted = min(part, cap)
    return Worked(
        "childcare",
        f"{_money(counted)} zählen für {year} als Sonderausgaben.",
        (
            Topic(
                "So rechnet es sich",
                filled(
                    year,
                    "Das gilt für Kinder unter {param:special-expenses.childcare_age_limit} Jahren "
                    "im eigenen Haushalt. "
                    "Ihr braucht eine Rechnung und müsst überwiesen haben.",
                ),
                ("§ 10 Abs. 1 Nr. 5 EStG",),
                tuple(rows),
                Row("Davon zählen", f"{words_of_share}{over}", counted),
                form="Anlage Kind",
            ),
        ),
        None
        if said.has(r"ein kind|eine tochter|einen sohn")
        else "Gilt der Betrag für ein Kind? Bei mehreren rechnet man für jedes einzeln.",
        frozenset({"childcare", "private_costs", "child_benefit"}),
        ("child.{child}.childcare_costs",),
    )


def _medical(said: Said, year: int) -> Worked | None:
    words = r"zahn|brille|arzt|krankheitskosten|medikament|implantat|operation|hoergeraet|therapie|\bkur\b"
    cost = said.near(words)
    income = said.near(r"verdien|brutto|einkommen|gehalt")
    if cost is None or income is None or cost == income:
        return None
    gross, _ = _yearly(income)
    lump_sum = _law(year, "employment.employee_lump_sum")
    total = gross - lump_sum
    couple = said.has(r"verheiratet|mein mann|meine frau|ehepaar")
    counts = {"ein": 1, "1": 1, "einem": 1, "zwei": 2, "2": 2, "drei": 3, "3": 3, "vier": 4, "4": 4}
    children = next((n for word, n in counts.items() if said.has(rf"\b{word} kind(?:er|ern)?\b")), 0)
    if total <= 0 or (children == 0 and said.has(r"kinder") and not said.has(r"(?:ohne|keine) kinder")):
        return None
    group = (
        "three_or_more_children"
        if children > 2
        else "one_or_two_children"
        if children
        else "no_children_splitting"
        if couple
        else "no_children_basic"
    )
    rates = value_of(year, "burdens.reasonable_burden_rates")[0][group]
    first, second = value_of(year, "burdens.reasonable_burden_income_thresholds")[0]
    burden = _ZERO
    for low, high, rate in ((_ZERO, first, rates[0]), (first, second, rates[1]), (second, None, rates[2])):
        part = (min(total, high) if high is not None else total) - low
        if part > 0:
            burden += part * geteilt_durch(rate, 100)
    burden = _CENT.anwenden(burden)
    counted = max(cost.value - burden, _ZERO)
    lead = (
        f"Etwa {_money(counted)} davon senken dein Einkommen."
        if counted
        else "Nein, allein mit diesen Kosten kommst du nicht über deinen Eigenanteil."
    )
    return Worked(
        "medical",
        lead,
        (
            Topic(
                "So rechnet es sich",
                "Nur was über dem Eigenanteil liegt, zählt. Er hängt von Einkommen, Familienstand "
                "und Kindern ab.",
                ("§ 33 Abs. 1 und 3 EStG",),
                (
                    Row("Selbst bezahlt", "", cost.value),
                    Row(
                        "Eigenanteil",
                        f"gerechnet mit {_money(gross)} brutto, sonst keinen Einkünften",
                        -burden,
                    ),
                ),
                Row("Es zählen", "", counted),
                form="Anlage Außergewöhnliche Belastungen",
            ),
        ),
        "Kam im selben Jahr noch mehr dazu, etwa Zuzahlungen oder Medikamente auf Rezept? Alles "
        "zählt zusammen.",
        frozenset({"health_costs", "couple"}),
        ("hh.illness_costs",),
        ("Was ist die zumutbare Belastung?",),
    )


# -- income -------------------------------------------------------------------------------------------------


def _crypto(said: Said, year: int) -> Worked | None:
    if not said.has(r"bitcoin|\bbtc\b|krypto|ethereum|\bether\b|\beth\b|\bcoins?\b|crypto|solana|staking"):
        return None
    bought, sold = said.near(r"\bgekauft|\bkauf\b|eingekauft"), said.near(r"verkauft|verkauf\b|getauscht")
    loss, profit = said.near(r"verlust"), said.near(r"gewinn")
    staking = said.near(r"staking")
    limit = _law(year, "other-income.private_sales_limit")
    small = _law(year, "other-income.other_services_limit")
    rows: list[Row] = []
    missing = None
    free = False
    if bought is not None and sold is not None and bought != sold:
        start, end = said.month_near(r"\bgekauft|\bkauf\b"), said.month_near(r"verkauft|verkauf\b")
        if start and end and start != end:
            held = (end[0] - start[0]) * 12 + end[1] - start[1]
            free = held > 12
            missing = (
                "Lag mehr als ein Jahr dazwischen? Dann ist der Gewinn steuerfrei." if held == 12 else None
            )
            if end[0] != year and _known(end[0]):
                year = end[0]
                limit = _law(year, "other-income.private_sales_limit")
        else:
            missing = "Lag zwischen Kauf und Verkauf mehr als ein Jahr? Dann ist der Gewinn steuerfrei."
        gain = sold.value - bought.value
        rows.append(Row("Verkauf minus Kauf", f"{_money(sold.value)} {_MINUS} {_money(bought.value)}", gain))
    elif profit is not None and profit != loss:
        rows.append(Row("Gewinn", "", profit.value))
        missing = "Lag zwischen Kauf und Verkauf mehr als ein Jahr? Dann ist der Gewinn steuerfrei."
    if loss is not None and rows:
        rows.append(Row("Verlust", "aus demselben Jahr", -loss.value))
    if not rows and staking is None:
        return None
    topics = []
    taxed = False
    net = sum((row.amount for row in rows), _ZERO)
    if rows:
        if free:
            text = (
                "Zwischen Kauf und Verkauf lag mehr als ein Jahr. Dann ist der Gewinn steuerfrei, "
                "egal wie hoch."
            )
        elif net < limit:
            text = (
                f"Das liegt unter der Grenze von {_money(limit)} im Jahr. Sie ist kein Freibetrag: "
                f"Ab {_money(limit)} wäre der ganze Gewinn steuerpflichtig."
            )
        else:
            taxed = True
            text = (
                f"Die Grenze von {_money(limit)} im Jahr ist erreicht. Deshalb zählt der ganze "
                "Gewinn, auch der Teil darunter."
            )
        topics.append(
            Topic(
                "Gewinn aus Verkäufen",
                text,
                ("§ 23 Abs. 1 Satz 1 Nr. 2 EStG", "§ 23 Abs. 3 EStG"),
                tuple(rows),
                Row("Ergebnis", "", net) if len(rows) > 1 else None,
                form="Anlage SO" if taxed else None,
            )
        )
    if staking is not None:
        over = staking.value >= small
        taxed = taxed or over
        topics.append(
            Topic(
                "Staking",
                f"{_money(staking.value)} liegen {'nicht ' if over else ''}unter der Grenze von "
                f"{_money(small)} im Jahr. "
                + (
                    "Deshalb zählt der ganze Betrag."
                    if over
                    else "Auch hier gilt: Ab der Grenze zählt der ganze Betrag."
                ),
                ("§ 22 Nr. 3 EStG",),
                form="Anlage SO" if over else None,
            )
        )
    lead = (
        "Ja, du musst etwas versteuern."
        if taxed
        else f"Nein, nach diesen Zahlen bleibt {year} alles steuerfrei."
    )
    return Worked(
        "crypto",
        lead,
        tuple(topics),
        missing
        or (
            "Hast du im selben Jahr noch anderes verkauft oder verdient, das hier zählt? Dann ändert "
            "sich die Summe."
        ),
        frozenset({"crypto", "online_sales", "bank_interest", "advice"}),
        ("tp.{taxpayer}.private_sales_gains",),
    )


def _pensioner(said: Said, year: int) -> Worked | None:
    pension = said.near(r"\brente\b|altersrente|gesetzliche\w* rente|\brentner\w*")
    if pension is None:
        return None
    company = said.near(r"betriebsrente|firmenrente|werksrente|pension\b|zusatzrente|vbl")
    interest = said.near(r"zinsen|dividende|kapitalertr")
    extra = said.near(r"vermiet|mieteinnahmen|lohn\b|nebenjob")
    if pension in (company, interest, extra):
        return None
    pensions = {n for n in said.numbers if n.unit == "eur"} - {company, interest, extra}
    if len(pensions) > 1:
        # Two pensions, each with its own year: the form asks for them one by one.
        return None
    start = said.year_near(r"\brente\b|rentner|rentenbeginn|ruhestand")
    basic = _law(year, "tariff.basic")
    couple = said.has(r"mein mann|meine frau|verheiratet|\bwir\b|ehepaar|zusammen")
    limit = basic * 2 if couple else basic
    covers = frozenset({"pension", "bank_interest", "pension_share", "couple", "company_pension"})
    yearly, how_paid = _yearly(pension)
    if start is None or start > year:
        return Worked(
            "pensioner",
            "Ob du abgeben musst, hängt davon ab, seit wann du Rente bekommst.",
            (
                Topic(
                    "Warum das wichtig ist",
                    "Das Jahr des Rentenbeginns bestimmt, welcher Teil versteuert wird. Liegst du "
                    f"damit über {_money(limit)}, musst du abgeben.",
                    ("§ 22 Nr. 1 Satz 3 EStG", "§ 56 EStDV"),
                ),
            ),
            "Seit welchem Jahr bekommst du die Rente?",
            covers,
            ("src.{source}.pension_start_year",),
        )
    share = _table(year, "pensions.statutory_taxable_share")[str(max(start, 2005))]
    lump_sum = _law(year, "pensions.pension_lump_sum")
    percent = german_number(share.normalize() if share % 1 else share.to_integral_value())
    part = _of(yearly, share)
    rows = [
        Row(
            "Gesetzliche Rente",
            f"{percent} % von {_money(yearly)}{f' ({how_paid})' if how_paid else ''}",
            part,
        ),
        Row("Pauschbetrag", "", -lump_sum),
    ]
    least = part - lump_sum
    most = least
    notes = [
        f"{percent} % ist der Anteil für einen Beginn im Jahr {start}. Jede Erhöhung danach zählt ganz, "
        "deshalb ist der Betrag eher höher."
    ]
    if extra is not None:
        value, _ = _yearly(extra)
        most += value
    topics = [
        Topic(
            "Deine Rente",
            notes[0],
            ("§ 22 Nr. 1 Satz 3 EStG", "§ 9a Satz 1 Nr. 3 EStG"),
            tuple(rows),
            Row("Mindestens", "", least),
            form="Anlage R",
        )
    ]
    if company is not None:
        value, _ = _yearly(company)
        most += value
        topics.append(
            Topic(
                "Betriebsrente",
                f"Die {_money(value)} kommen dazu. Gab es dafür eine Lohnsteuerbescheinigung, bleibt "
                "ein Teil frei und es ist Anlage N. "
                "Sonst zählen sie meist ganz.",
                ("§ 19 Abs. 2 EStG", "§ 22 Nr. 5 EStG"),
                form="Anlage R-AV/bAV",
            )
        )
    if interest is not None:
        value, _ = _yearly(interest)
        free = _law(year, "capital.saver_allowance") * (2 if couple else 1)
        rest = max(value - free, _ZERO)
        topics.append(
            Topic(
                "Zinsen",
                f"{_money(min(free, value))} sind frei. "
                + (
                    f"Für die übrigen {_money(rest)} zieht eine deutsche Bank die Steuer meist schon ab."
                    if rest
                    else "Hast du der Bank einen Freistellungsauftrag gegeben, musst du nichts tun."
                ),
                ("§ 20 Abs. 9 EStG", "§ 43 Abs. 5 EStG"),
                form="Anlage KAP" if rest else None,
            )
        )
    missing = None
    if least > limit:
        lead = (
            f"Ja, für {year} musst du abgeben. Schon die Rente allein liegt über dem "
            f"Grundfreibetrag von {_money(limit)}."
        )
    elif most > limit:
        lead = f"Wahrscheinlich ja. Zusammen liegst du wohl über dem Grundfreibetrag von {_money(limit)}."
    else:
        lead = f"Nach diesen Zahlen nicht. Du liegst unter dem Grundfreibetrag von {_money(limit)}."
        missing = "Wie viel Rente waren es im ersten vollen Jahr? Erhöhungen seitdem zählen ganz."
    if most > limit:
        relief = (
            "Abgeben heißt noch nicht zahlen: Deine Beiträge für Kranken- und "
            "Pflegeversicherung gehen noch ab."
        )
        if said.has("verwitwet|witwe"):
            relief += " Für das Jahr nach dem Todesfall gilt außerdem ein günstigerer Tarif."
            missing = "In welchem Jahr ist dein Mann oder deine Frau gestorben?"
            law = ("§ 10 Abs. 1 Nr. 3 EStG", "§ 32a Abs. 6 EStG")
        else:
            law = ("§ 10 Abs. 1 Nr. 3 EStG",)
        topics.append(Topic("Ob du etwas zahlst", relief, law))
        if missing is None:
            missing = (
                "Was ziehen sie dir für Kranken- und Pflegeversicherung ab? Das steht im Rentenbescheid."
            )
    return Worked(
        "pensioner",
        lead,
        tuple(topics),
        missing,
        covers,
        ("src.{source}.pension_annual",),
        ("Bis wann muss ich abgeben?",),
    )


def _letting(said: Said, year: int) -> Worked | None:
    if not said.has(r"vermiet"):
        return None
    usual = said.near(r"ueblich|marktmiete|vergleichsmiete|mietspiegel|normal waeren|wert waere")
    rent = said.near(r"vermiet|miete\b|zahlt")
    work = said.near(r"renovier|sanier|moderni|reparatur|repariert|instandsetzung")
    building = said.near(r"gebaeude\w*")
    if rent is not None and rent in (usual, work, building):
        rent = None
    if (usual is None or rent is None) and (work is None or building is None):
        return None
    topics: list[Topic] = []
    lead: list[str] = []
    missing: list[str] = []
    if usual is not None and rent is not None and usual.value > 0:
        percent = geteilt_durch(rent.value * 100, usual.value)
        shown = _WHOLE.anwenden(percent)
        low, high = _law(year, "rental.reduced_rent_split_below"), _law(year, "rental.reduced_rent_full_from")
        row = Row("Deine Miete", f"{shown} % von {_money(usual.value)}", rent.value)
        law = ("§ 21 Abs. 2 EStG",)
        if percent >= high:
            lead.append(f"Ja, alle Kosten zählen, denn du verlangst {shown} % der üblichen Miete.")
            text = f"Ab {high} % gilt die Wohnung als normal vermietet."
        elif percent >= low:
            lead.append(
                f"Du verlangst {shown} % der üblichen Miete. Alle Kosten zählen nur, wenn du auf "
                "Dauer mit Gewinn vermietest."
            )
            text = (
                f"Zwischen {low} und {high} % will das Finanzamt eine Rechnung für die nächsten Jahre sehen. "
                f"Fällt sie schlecht aus, zählen nur {shown} % der Kosten. Ab {high} % brauchst du sie nicht."
            )
            missing.append("Bleibt auf Dauer ein Gewinn?")
        else:
            lead.append(
                f"Nur {shown} % deiner Kosten zählen, denn so viel verlangst du von der üblichen Miete."
            )
            text = (
                f"Unter {low} % teilt das Finanzamt die Kosten auf. Die Miete versteuerst du trotzdem ganz."
            )
        topics.append(Topic("Günstige Miete", text, law, (row,), form="Anlage V"))
    if work is not None and building is not None and work != building:
        percent = _law(year, "rental.near_acquisition_percent")
        line = _of(building.value, percent)
        bought = said.year_near(r"gekauft|\bkauf\b|erworben")
        rows = (
            Row("Grenze", f"{percent} % von {_money(building.value)}", line),
            Row("Renovierung", "ohne Umsatzsteuer", work.value),
        )
        spread = filled(
            year,
            "Bei einer Wohnung darfst du sie auf {param:rental.spread_min_years} bis "
            "{param:rental.spread_max_years} Jahre verteilen.",
        )
        early = bought is None or year <= bought + 3
        if not early:
            lead.append("Die Renovierung zählt als Erhaltungsaufwand.")
            text = (
                "Die ersten drei Jahre nach dem Kauf sind vorbei, die Grenze spielt keine Rolle "
                f"mehr. {spread}"
            )
        elif work.value > line:
            lead.append("Die Renovierung zählt nicht sofort, du schreibst sie mit dem Gebäude ab.")
            text = (
                f"In den ersten drei Jahren nach dem Kauf darfst du höchstens {_money(line)} "
                f"ausgeben. Mit {_money(work.value)} liegst du darüber."
            )
        else:
            lead.append(
                f"Die Renovierung für {_money(work.value)} netto zählt {year} sofort, wenn du unter "
                "der Grenze bleibst."
            )
            text = (
                "In den ersten drei Jahren nach dem Kauf darfst du zusammen höchstens "
                f"{_money(line)} ausgeben. "
                f"Kommt mehr dazu, fällt der Abzug rückwirkend weg. {spread}"
            )
        topics.append(
            Topic("Renovierung", text, ("§ 6 Abs. 1 Nr. 1a EStG", "§ 82b EStDV"), rows, form="Anlage V")
        )
        if not said.has("netto|ohne umsatzsteuer|ohne mehrwertsteuer"):
            missing.append("Ist der Betrag ohne Umsatzsteuer? Nur dann stimmt der Vergleich mit der Grenze.")
    if building is not None:
        standard = _law(year, "rental.rate_standard")
        old, new = _law(year, "rental.rate_old"), _law(year, "rental.rate_new")
        topics.append(
            Topic(
                "Abschreibung",
                "Dazu kommt jedes Jahr ein Teil des Gebäudes. Vor "
                f"{_law(year, 'rental.completion_old_before_year')} gebaut "
                f"sind es {german_number(old)} %, ab {_law(year, 'rental.completion_new_from_year')} "
                f"{new} %. Der Boden zählt nicht.",
                ("§ 7 Abs. 4 EStG",),
                (
                    Row(
                        "Im Jahr", f"{standard} % von {_money(building.value)}", _of(building.value, standard)
                    ),
                ),
                form="Anlage V",
            )
        )
        missing.append("Wann wurde das Haus gebaut?")
    return Worked(
        "letting",
        " ".join(lead),
        tuple(topics),
        " ".join(missing) or None,
        frozenset({"rent", "craftsmen", "craftsmen_cash", "letting", "private_costs"}),
        ("src.{source}.rental_rent",),
    )


_BENEFIT = r"\balg\b|elterngeld|krankengeld|arbeitslosengeld|kurzarbeitergeld|mutterschaftsgeld"
_NAMES = {
    "elterngeld": "Elterngeld",
    "krankengeld": "Krankengeld",
    "arbeitslosengeld": "Arbeitslosengeld",
    "kurzarbeitergeld": "Kurzarbeitergeld",
    r"\balg\b": "Arbeitslosengeld",
    "mutterschaftsgeld": "Mutterschaftsgeld",
}


def _benefits(said: Said, year: int) -> Worked | None:
    benefit = said.near(_BENEFIT)
    if benefit is None or said.has("abfindung"):
        return None
    name = next(shown for word, shown in _NAMES.items() if said.has(word))
    received, how = _yearly(benefit)
    months = said.near(_BENEFIT, "months")
    if benefit.monthly:
        if months is None or months.value > 12:
            return None
        received, how = benefit.value * months.value, f"{months.value} {_TIMES} {_money(benefit.value)}"
    limit = _law(year, _SIDE_INCOME)
    classes = said.has(
        r"steuerklassen? (?:3 (?:und|/|\+) ?5|iii (?:und|/) ?v\b|5 und 3|3/5)|klassen? (?:3|"
        r"drei) und (?:5|fuenf)"
    )
    must = received > limit
    couple = said.has(r"mein mann|meine frau|\bwir\b|verheiratet|\buns\b")
    you, have = ("ihr", "müsst") if couple else ("du", "musst")
    if must:
        lead = (
            f"Ja, für {year} {have} {you} abgeben. {_money(received)} {name} liegen über der "
            f"Grenze von {_money(limit)}."
        )
    elif classes:
        lead = f"Ja, für {year} {have} {you} abgeben, wegen der Steuerklassen 3 und 5."
    else:
        lead = f"Wegen {name} {have} {you} für {year} nicht abgeben. Es liegt nicht über {_money(limit)}."
    if must and classes:
        lead += " Die Steuerklassen 3 und 5 verpflichten euch auch."
    topics = [
        Topic(
            "Warum eine Nachzahlung kommen kann",
            f"{name} ist steuerfrei, erhöht aber den Steuersatz auf den übrigen Lohn. "
            "Beim Lohn wurde das noch nicht abgezogen."
            + (" In Klasse 3 ist der monatliche Abzug zusätzlich niedrig." if classes else ""),
            (
                "§ 32b Abs. 1 EStG",
                "§ 46 Abs. 2 Nr. 1 EStG",
                *(("§ 46 Abs. 2 Nr. 3a EStG",) if classes else ()),
            ),
            (Row(name, how, received),) if how else (),
            form="Hauptvordruck",
        )
    ]
    missing = (
        f"Steht schon fest, wie viel Lohnsteuer {year} abgezogen wurde? Dann rechnet "
        "opensteuer die Nachzahlung aus."
    )
    if couple and said.has(r"einzel|getrennt"):
        dearer = (
            "Das ist bei sehr verschiedenem Einkommen meist teurer, "
            "weil der günstigere Tarif für Paare wegfällt."
        )
        beside = f"Manchmal hilft es, denn das {name} trifft dann nur den eigenen Lohn."
        topics.append(
            Topic(
                "Einzeln abgeben",
                f"{dearer} {beside} opensteuer vergleicht beides mit euren Zahlen.",
                ("§ 26 EStG", "§ 26a EStG", "§ 32a Abs. 5 EStG"),
            )
        )
        missing = f"Wie viel Lohn hattest du selbst {year}, und wie viel Lohnsteuer wurde euch abgezogen?"
    return Worked(
        "benefits",
        lead,
        tuple(topics),
        missing,
        frozenset(
            {
                "parental_benefit",
                "wage_replacement",
                "tax_class",
                "couple",
                "why_pay",
                "separated",
                "several_jobs",
                "cannot_pay",
                "pay",
            }
        ),
        ("tp.{taxpayer}.benefit_parental" if name == "Elterngeld" else "tp.{taxpayer}.benefit_unemployment",),
        ("Was bedeutet Progressionsvorbehalt?", "Bis wann muss ich abgeben?"),
    )


_SIDE = (
    r"nebenbei|nebenberuf|freiberuf|selbststaendig|selbstaendig|gewerbe|freelanc|kleinunternehm|"
    r"auf rechnung|\betsy\b|online-?shop"
)


def _solar(said: Said, year: int) -> Topic | None:
    size = said.near(r"solar|photovoltaik|\bpv\b|dach", "kwp")
    if size is None:
        return None
    limit = _law(year, "rental.pv_limit_per_unit")
    if size.value > limit:
        return None
    return Topic(
        "Solaranlage",
        f"Bis {limit} kWp sind die Einnahmen steuerfrei, deine {german_number(size.value)} kWp "
        "liegen darunter. "
        "Die Kosten der Anlage zählen dafür auch nicht.",
        ("§ 3 Nr. 72 EStG",),
        source="https://www.gesetze-im-internet.de/estg/__3.html",
    )


def _side_business(said: Said, year: int) -> Worked | None:
    solar = _solar(said, year)
    income = (
        said.near(r"eingenommen|einnahme\w*|umsatz|nebenbei|verdient|honorar\w*") if said.has(_SIDE) else None
    )
    if income is None:
        if solar is None:
            return None
        return Worked(
            "side_business",
            "Nein, für die Einkommensteuer musst du hier nichts angeben.",
            (solar,),
            "Gehört die Anlage zu einem Betrieb oder hast du mehrere? Dann zählt die Leistung zusammen.",
            frozenset({"solar", "other_taxes"}),
        )
    received, how = _yearly(income)
    device = said.near(r"laptop|computer|notebook|tablet|monitor|pc\b")
    other = said.near(r"ausgaben|kosten|material")
    other = None if other in (device, income) else other
    device = None if device == income else device
    rows = [Row("Einnahmen", how, received)]
    if device is not None:
        rows.append(Row("Laptop oder Computer", "ganz im Jahr des Kaufs", -device.value))
    if other is not None:
        value, how = _yearly(other)
        rows.append(Row("Andere Ausgaben", how, -value))
    gain = sum((row.amount for row in rows), _ZERO)
    limit = _law(year, _SIDE_INCOME)
    employed = said.has(
        r"angestellt|hauptjob|hauptberuf|festanstellung|neben (?:dem|meinem) job|nebenbei|nebenberuf"
    )
    art = said.has(
        r"grafik|design|journalist|autor|uebersetz|lehr|unterricht|arzt|architekt|kuenstler|foto|"
        r"musik|ingenieur|freiberuf"
    )
    trade = said.has(r"gewerbe|handel|verkauf|shop|etsy|handwerk")
    if gain > limit and employed:
        lead = f"Ja, du musst abgeben, denn dein Gewinn liegt über {_money(limit)}."
    elif employed:
        lead = (
            f"Wegen des Nebenjobs musst du nicht abgeben, denn der Gewinn liegt nicht über {_money(limit)}."
        )
    elif gain > _law(year, "tariff.basic"):
        lead = (
            "Ja, du musst abgeben, denn dein Gewinn liegt über dem Grundfreibetrag von "
            f"{_money(_law(year, 'tariff.basic'))}."
        )
    else:
        lead = (
            f"Mit diesem Gewinn allein nicht, er liegt unter dem Grundfreibetrag von "
            f"{_money(_law(year, 'tariff.basic'))}. Fordert dich das Finanzamt auf, musst du "
            "trotzdem abgeben."
        )
    form = (
        "Anlage S und Anlage EÜR"
        if art and not trade
        else "Anlage G und Anlage EÜR"
        if trade
        else "Anlage S oder G und Anlage EÜR"
    )
    text = "Der Gewinn zählt, also Einnahmen minus Betriebsausgaben. "
    if device is not None:
        text += (
            "Der Laptop gehört hierher und nicht zu den Ausgaben für deinen Job. Nutzt du ihn "
            "auch privat, ziehst du diesen Teil ab."
        )
    else:
        text += "Hierher gehört alles, was du für die Aufträge ausgegeben hast."
    topics = [
        Topic(
            "Dein Gewinn",
            text,
            ("§ 46 Abs. 2 Nr. 1 EStG", "§ 4 Abs. 3 EStG", "BMF-Schreiben vom 22.02.2022")
            if device is not None
            else ("§ 46 Abs. 2 Nr. 1 EStG", "§ 4 Abs. 3 EStG"),
            tuple(rows),
            Row("Gewinn bis hierhin", "", gain) if len(rows) > 1 else None,
            form=form,
        )
    ]
    if solar is not None:
        topics.append(solar)
    if said.has(r"umsatzsteuer|mehrwertsteuer|kleinunternehm|\bust\b|mwst"):
        before = _law(year, "procedure.vat_small_business_previous_year")
        now = _law(year, "procedure.vat_small_business_current_year")
        fits = received <= now
        topics.append(
            Topic(
                "Umsatzsteuer",
                (
                    f"Nein, wenn du im Jahr davor höchstens {_money(before)} Umsatz hattest. Im Jahr "
                    f"selbst liegt die Grenze bei {_money(now)}. "
                    "Auf deine Rechnungen schreibst du dann keine Umsatzsteuer."
                    if fits
                    else (
                        f"Ja, denn {_money(received)} liegen über der Grenze von {_money(now)} für "
                        "Kleinunternehmer."
                    )
                ),
                ("§ 19 Abs. 1 UStG",),
            )
        )
    if said.has(r"anmelden|angemeldet|melden|neu angefangen|gestartet|begonnen"):
        topics.append(
            Topic(
                "Anmelden",
                "Den Start meldest du dem Finanzamt innerhalb eines Monats über Mein ELSTER.",
                ("§ 138 AO",),
            )
        )
    return Worked(
        "side_business",
        lead,
        tuple(topics),
        "Wie viel nutzt du den Laptop privat, und hattest du noch andere Ausgaben dafür?"
        if device is not None
        else "Welche Ausgaben hattest du dafür?",
        frozenset(
            {"side_business", "solar", "other_taxes", "several_jobs", "equipment", "minijob", "private_costs"}
        ),
        ("src.{source}.profit",),
        ("Bis wann muss ich abgeben?",),
    )


def _interest(said: Said, year: int) -> Worked | None:
    interest = said.near(r"zinsen|dividende\w*|kapitalertr\w*|tagesgeld")
    if interest is None or said.has(r"rente|finanzamt|kredit|darlehen|vermiet|ausland"):
        return None
    received, how = _yearly(interest)
    couple = said.has(r"mein mann|meine frau|verheiratet|\bwir\b")
    free = _law(year, "capital.saver_allowance") * (2 if couple else 1)
    rest = received - free
    rows = [
        Row("Erträge", how, received),
        Row("Sparerpauschbetrag", "für euch beide" if couple else "", -min(free, received)),
    ]
    if rest <= 0:
        lead = f"Nein, {_money(received)} liegen nicht über dem Freibetrag von {_money(free)}."
        text = (
            "Hat die Bank trotzdem Steuer abgezogen, holst du sie mit der Anlage KAP zurück. Das "
            "passiert ohne Freistellungsauftrag."
        )
    else:
        rate = _law(year, "capital.flat_rate")
        rows.append(Row("Zu versteuern", "", rest))
        lead = (
            f"{_money(rest)} werden versteuert. Eine deutsche Bank hat die Steuer meist schon "
            "abgezogen, dann bist du fertig."
        )
        text = (
            f"Der Satz ist {rate} %, dazu kommen Soli und eventuell Kirchensteuer. Ist dein "
            "eigener Steuersatz niedriger, lohnt sich die Anlage KAP."
        )
    return Worked(
        "interest",
        lead,
        (
            Topic(
                "So rechnet es sich",
                text,
                ("§ 20 Abs. 9 EStG", "§ 32d EStG", "§ 43 Abs. 5 EStG"),
                tuple(rows),
                form="Anlage KAP",
            ),
        ),
        "Kam das Geld von einer Bank in Deutschland? Aus dem Ausland musst du es selbst angeben.",
        frozenset({"bank_interest", "couple"}),
        ("tp.{taxpayer}.cap_other",),
    )


_SUBJECTS: tuple[Callable[[Said, int], Worked | None], ...] = (
    *(_severance, _second_household, _work, _benefits, _pensioner, _adult_child, _childcare),
    *(_letting, _craftsmen, _medical, _side_business, _crypto, _interest),
)


def work_out(message: str, year: int) -> list[Worked]:
    """What can be worked out from the message, in the order the subjects stand here."""
    said = Said(message)
    found: list[Worked] = []
    for subject in _SUBJECTS:
        worked = subject(said, year)
        if worked is not None:
            found.append(worked)
    return found
