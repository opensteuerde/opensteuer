# E4c: answers a lay person can give

For 2025 and 2026. Questions that asked for a legal judgement are calculated, derived from an official table
or replaced by facts. What stays uncertain is refused with a reason; no answer is guessed.

## 1. Replaced questions

| Before | Now | Topic | Screen |
|---|---|---|---|
| `hh.support_{n}_within_sacrifice_limit` | calculated from the net income (`docs/engine/e3r-foreign-church.md`) | `support` | `support_net` and following |
| `src.{source}.trip_abroad_{n}_place` (typed) | list `travel-abroad.meal_allowances`: country, then place | `travel` | `trip_abroad_item` |
| `src.{source}.dhh_state` (typed) | the same list | `double_household` | `dhh_abroad` |
| `tp.{taxpayer}.abroad_{n}_state` (typed) | list `country-groups.group_of_state` | `abroad_income` | `abroad_item` |
| `tp.{taxpayer}.residence_state` (typed) | the same list | `abroad_residence` | `residence_conditions` |
| `hh.support_{n}_state` (typed) | the same list | `support` | `support_abroad` |
| `child.{child}.residence_state` (typed) | the same list | `child_abroad` | `child_abroad` |
| `src.{source}.pension_abroad_state` (typed) | the same list | `pension_received` | `pension_abroad` |
| `tp.{taxpayer}.abroad_special_cases` | check list `abroad_rare_cases`, required with foreign income | `abroad_income` | `abroad_rare` |
| `tp.{taxpayer}.abroad_{n}_exempt_denied` | check list `abroad_{n}_untaxed_reasons` | `abroad_income` | `abroad_item_rules` |
| `tp.{taxpayer}.participation_{n}_special_cases` | check list `participation_{n}_rare_cases` | `participations` | `participation_rare` |
| `hh.monument_{n}_conditions_met` | check list `monument_{n}_obstacles` | `monument` | `monument_conditions` |
| `tp.{taxpayer}.abroad_{n}_method` | new answer `unknown` (section 3) | `abroad_income` | `abroad_item` |

Only the wording changed: `src.{source}.pension_payout_*` name the number of the notice where the figure is printed (official
form of BMF 02.10.2019, IV C 3 - S 2257-b/19/10005 :001, numbers 1, 5, 7 and 8; Anlage R-AV/bAV 2025, lines 4, 15, 21).
`src.{source}.extraordinary_concentrated` is asked for wages of several years (`multi_year_wage`) as well.

`options_from` in `catalogue/base.yaml` fills the options from the rule table of the year; the German names are in
`catalogue/de/places.yaml`. `type: checks` is a list to tick: the stored value is the ticked codes in the order of the
catalogue joined by commas, or `none`. `none` is always the last option and excludes the others.

## 2. Places without an own rate

The BMF letters on travel costs give a state that is not in their table the rates of Luxemburg. The app offers this as
"country is missing in the list" (`not_listed`): 63 EUR and 42 EUR in both years. A city without an own
rate gets the row "andere Orte" of its state.

## 3. Exempt or credited

Which method applies depends on the treaty and the kind of income. A table of all treaties would need every treaty
article read, so only what the BMF list of treaties itself says is derived: without a treaty the foreign tax can only be
credited (§ 34c Abs. 1 EStG).

| Answer | State | Result |
|---|---|---|
| `unknown` | no treaty, income other than wages, resident in Germany all year | `credit` |
| `unknown` | no treaty, wages | refused `foreign_method_unknown`: wages can be exempt without a treaty (§ 34c Abs. 5 EStG, decree on work abroad) |
| `unknown` | treaty, or not in the table | refused `foreign_method_unknown`; the text says which paper has the answer |
| `exempt` | no treaty, income other than wages | refused `foreign_exempt_without_treaty` |

Table `foreign.states_without_treaty` (103 states each year), from the BMF letters on the state of the treaties on 1 January 2025
(20.01.2025) and 1 January 2026 (07.01.2026), both read. Left out, so that nothing is derived: overseas territories, the
Palestinian territories and Taiwan.

## 4. Check lists

One tick refuses the case (or, for a monument, means no deduction); `none` goes on.

| List | Points | Citation |
|---|---|---|
| `abroad_rare_cases` | public pay taxed abroad, pay as a partner taxed twice, open losses of § 2a, flat tax | §§ 2a, 34c Abs. 5, 50d Abs. 7 and 10 EStG |
| `abroad_{n}_untaxed_reasons` | other state not competent, limited rate, no tax for non-residents, income of a company elsewhere | § 50d Abs. 9 EStG |
| `participation_{n}_rare_cases` | the words the notice prints for each case | §§ 3a, 5a, 15 Abs. 4, 15b, 34a, 50d Abs. 10 EStG, § 2 Abs. 4 UmwStG, § 14 KStG |
| `monument_{n}_obstacles` | no certificate, not in Germany, not lived in, other aid, another building, not open to visitors | §§ 7h, 7i, 10f, 10g EStG |

## 5. Names instead of numbers

Entries of foreign income and trips are named by their country or place in the questions, above the step and in a
refusal ("Schweiz", "Paris"; with the number if two are equal). Children, employers and rented homes had names
already. Purchases, shares in companies and supported persons have no name field and keep their number.

## 6. Answers given before

`replaced_answers.py` rewrites the stored answers when a database is opened and the facts of an imported case file.
The old answer stays in the history.

- An old answer that means "nothing of this" becomes `none`.
- Any other old answer to a replaced question is dropped, so the question is open and asked again.
- A typed place becomes the entry of the list if the name is found; otherwise it is dropped.
- `within_sacrifice_limit` is dropped; the limit is calculated.
- An answer to the new question always wins over an old one.
