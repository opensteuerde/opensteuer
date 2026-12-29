# E3f: rental income (§ 21 EStG)

Covers Anlage V, V-FeWo and V-Sonstige for 2025 and 2026. Code: `nodes/rental.py`; parameters:
`regeln/<year>/rental.yaml`, all `checked: true` (statute text on gesetze-im-internet.de, amendment comparisons on
buzer.de; the values are the same in 2025 and 2026).

## 1. Input model

One source of kind `rental` per property, facts `src.<id>.rental_*`. `rental_property_type` is `building`, `land` or
`notice_share`. Amounts are those of the whole property; `rental_ownership_percent` cuts the result and a sale gain.
A `notice_share` (gesonderte und einheitliche Feststellung) is taken over unchanged. Spouses filing jointly use one
source each with their share, or one source with 100 %.

## 2. Formulas

| Item | Formula | Citation |
|---|---|---|
| receipts | rent + December rent paid until 10 January − previous December rent in it − next January rent paid from 22 December + service charges + back payments + deposits kept + subsidies | § 8 Abs. 1, § 11 Abs. 1 S. 2 |
| straight-line | (cost − land + near-acquisition cost) × 2 / 2.5 / 3 % (or 1 / useful life below 50 / 40 / 33 years) × months / 12; months from acquisition or completion (later one) to the month before the letting ends | § 7 Abs. 1 S. 4, Abs. 4 |
| inherited or given | cost, rate and depreciation of the previous owner go on; in the year of the transfer the previous owner has the months before it (assumption, by months as for a sale), the taxpayer the rest that is left; § 7b in that year refused | § 11d Abs. 1 EStDV |
| declining | (base − deducted before) × 5 % × months / 12 | § 7 Abs. 5a |
| after switch or special period | (base − deducted before) × months / months of useful life left on 1 January | § 7 Abs. 5a S. 8, § 7a Abs. 9 |
| special | min(base, cap/m² × area) × 5 % in the year of acquisition and three more, no month reduction; 0 if base/m² is above the limit | § 7b, § 52 Abs. 15a |
| furniture | cost spread over the useful life by months | § 7 Abs. 1, § 9 Abs. 1 Nr. 7 |
| near acquisition | works without VAT strictly above 15 % of the building cost: gross works join the base, not deductible | § 6 Abs. 1 Nr. 1a, § 9 Abs. 5 |
| spread maintenance | amount / years (cents), last year takes the rest; everything left when the letting ends | § 82b EStDV |
| deductible | shared costs × area share × time share × rent share + direct costs × rent share | § 9 Abs. 1, § 21 Abs. 2 |
| time share | own use: rented / (rented + own); else vacancy without intention: rented / (rented + vacant); else 1 | BFH 6.11.2001, IX R 97/00 |
| rent share | rent ≥ 66 % of local rent: 1; ≥ 50 % with positive forecast: 1; else rent / local rent | § 21 Abs. 2 |
| photovoltaics | exempt up to 30 kWp per unit (before 2025: 15 kWp outside single-family and non-residential buildings), 100 kWp per taxpayer; receipts and costs are not entered | § 3 Nr. 72, § 52 Abs. 4 |
| sale | price − sale costs − (cost + near-acquisition cost − all depreciation), if contract dates are at most 10 years apart; part of § 23 with its exemption limit and loss pot | § 23 Abs. 1 Nr. 1, Abs. 3 |

Effects elsewhere: `rental_income` is part of the sum of income (losses offset, § 10d arising loss), of the base of
§ 24a, of the positive income in the § 35 ratio and of `side_income` (§ 46 Abs. 2 Nr. 1, netted with profit and other
income). For joint filing, side income of the spouse without wages now counts too (§ 26b). Hardship relief for joint
filing uses the one sum of both spouses (E3j, EStH H 46.3).

## 3. Assumptions

- Amounts of depreciation and shares are rounded to the nearest cent; § 82b parts likewise, the last year takes the rest.
- The month of the handover belongs to the buyer: the seller's depreciation ends with the month before.
- "Shortly before or after" in § 11 is ten days (case law); only rent has own fields, costs are entered for their year.
- The ten-day rule, the 30 year surplus forecast and the intention to let are answers of the user, not computed.
- Near-acquisition works: the user states the three-year net and gross totals without extensions and usual yearly work.
  Earlier years that deducted them have to be amended; the engine computes the current year only.
- The furniture threshold of 800 EUR net for immediate deduction is only in the question texts.
- Side income is netted per taxpayer, not across spouses.

## 4. NotSupported

- Property abroad (treaties, § 2a, § 32b).
- § 7 Abs. 5a outside its dates or for a flat not bought by the end of the completion year; § 7b outside its two
  application windows or for a flat bought after the completion year.
- § 82b for a building not used mainly for living.
- Holiday flat with own use and no positive surplus forecast (the tax office decides about hobby status).
- Photovoltaics above the § 3 Nr. 72 limits (trade business).
- Sale within ten years of a property also used by yourself; sale contract dated in another year; sold building
  without handover date; sale inside a partnership or fund.
- Not modelled and only caught by the start check `rental_special`: commercial letting, movable things and rights
  (§ 21 Abs. 1 Nr. 2 to 4), §§ 15a, 15b.
- Not offered: spreading rent prepaid for more than five years (§ 11 Abs. 1 S. 3), older
  declining rates of § 7 Abs. 5. Increased depreciation of §§ 7h, 7i: see [e3l-agriculture.md](e3l-agriculture.md).

## 5. New catalogue entries: topic and screen

All keys are `src.{source}.rental_*` (block `# E3f`), section `other`, entity `source`.

| topic | screen | entries (suffix after `rental_`) |
|---|---|---|
| rental | rental_object | property_type, abroad, ownership_percent, notice_share |
| rental | rental_income | rent, service_charges, back_payments, deposits_kept, subsidies |
| rental | rental_turn_of_year | december_paid_in_january, previous_december_paid_in_january, january_paid_in_december |
| rental | rental_finance | loan_interest, financing_costs, property_tax, insurance, management |
| rental | rental_costs | repairs, travel, other_costs, direct_costs |
| rental_use | rental_area_time | area_total, area_rented, days_rented, days_own_use, days_vacant |
| rental_use | rental_use | intention_to_let, holiday_flat, holiday_surplus_forecast |
| rental_reduced | rental_reduced | reduced_rent, rent_monthly, local_rent_monthly, surplus_forecast |
| rental_building | rental_building | free_of_charge, own_since, completion_date, acquired_date, cost_total, land_cost, useful_life_years |
| rental_building | rental_depreciation | depreciation_before, declining, declining_start_date, declining_switched, end_date |
| rental_special | rental_special | special, special_application_date, special_living_area, special_conditions_met |
| rental_maintenance | rental_near_acquisition | modernisation_net_3y, modernisation_gross_3y, modernisation_gross_year |
| rental_maintenance | rental_spread | spread_count, mainly_residential, spread_{n}_amount/years/year/near_acquisition |
| rental_furniture | rental_furniture | furniture_count, furniture_{n}_cost/years/date |
| rental_sale | rental_sale | sold, purchase_contract_date, sale_contract_date, sale_price, sale_costs |
| rental_pv | rental_pv | pv, pv_kwp, pv_units, pv_before_2025, pv_single_family |
