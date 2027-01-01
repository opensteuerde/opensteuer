# Abdeckungsmatrix Einkommensteuererklärung

Stand: 17.12.2026. Gegenstand: Welche Fälle der deutschen Einkommensteuererklärung deckt der Steuerassistent
(Engine `pakete/steuerkern`, App `pakete/app`) ab, welche nicht. Grundlage sind die amtlichen Vordrucke und
Anleitungen für den Veranlagungszeitraum (VZ) 2025 und der Code-Stand `main` (Commit `8bc1e99`).

## 0. Lesehilfe und Grenzen der Erhebung

Statuswerte je Block:

| Status | Bedeutung |
|---|---|
| vollständig | Die Engine rechnet den Block, und die App fragt die nötigen Angaben ab. |
| nur Kern | Die Engine rechnet, die App stellt keine Frage dazu. |
| teilweise | Ein Teil ist gerechnet und gefragt, der Rest fehlt oder wird als fertige Summe eingegeben. Diese fünfte Klasse ist nötig, weil viele Blöcke weder ganz noch gar nicht abgedeckt sind. |
| NotSupported | Die Engine lehnt den Fall ausdrücklich ab (`c.unsupported(...)`), Grund im Hinweis zitiert. Die App erklärt ihn auf Deutsch (`docs/app/refusal-reasons.md`). |
| fehlt | Weder Engine noch App kennen den Block. Der Fall wird still ignoriert, sofern ihn nicht die Startprüfung (Precheck) abfängt. |
| unklar | Aus dem Code allein nicht sicher zu entscheiden, Grund im Hinweis. |
| n/a | Kein Rechenblock (Name, Adresse, Bankverbindung, Unterschrift). |

Was dieses Dokument nicht leistet:

- **Die BMF-Bekanntmachung der Vordruckmuster zur Einkommensteuererklärung 2025 (BStBl) wurde nicht gefunden.**
  Gefunden und gelesen sind nur die Bekanntmachung zur Anlage EÜR 2025 (BMF 29.08.2025, GZ IV C 6 - S
  2142/00023/010/001) und die EZVA 2025. Die Hauptvordruck-PDF (ESt 1 A, Stand „September 2025“) ist gelesen
  (`2025ESt1A011NET`).
- **Die Vordrucke der Anlagen 2025 sind seit 22.12.2026 gelesen** (E2c, Kopien der amtlichen Druckfassung, Quellen in
  Abschnitt 11). Die Zeile je Feld steht im Register `pakete/app/src/opensteuer_app/catalogue/forms/2025.yaml`. Die
  Bereiche in den Tabellen stammen zum Teil noch aus der ELSTER-Anleitung 2025; weicht ein Bereich ab, gilt das Register.
  Nicht beschafft sind die Anlagen 34a und 32c.
- **Anlage N ist geklärt:** Die Wege zur Arbeit stehen in den Zeilen 27 bis 50. Die abweichenden Nummern der
  Sekundärquellen (steuern.de: 30–55; ausfuellpilot.de: 27–52) sind falsch.
- **Formularfragen ohne Frage und ohne Ablehnung** listet `docs/app/e2c-form-lines.md`, Abschnitt 5.
- **Fallzahlen (Schritt 3) sind nur teilweise belegt.** Die Destatis-Tabelle 73111-0005 (Steuerpflichtige je
  Einkunftsart) lässt sich ohne interaktive Abfrage nicht lesen. Belegt sind nur Beträge je Einkunftsart. Die
  Häufigkeitsangaben sind Einschätzungen und so gekennzeichnet.
- Änderungen 2026 sind nur teilweise aus Quellen belegt (siehe Abschnitt 6).

## 1. Quellenbestand je Vordruck (VZ 2025)

Gliederung und Zeilen stammen, wenn nichts anderes steht, aus der ELSTER-Anleitung
<https://www.elster.de/eportal/helpGlobal?themaGlobal=help_est_ufa_10_2025> (im Folgenden „Anleitung“). Das
Abschnittsverzeichnis „Anlagenauswahl“ dort nennt als Vordrucke: Hauptvordruck, Sonstiges, Haushaltsnahe
Aufwendungen, Sonderausgaben, Außergewöhnliche Belastungen, AUS, AV, KAP, KAP-BET, KAP-INV, Kind, N, N-Doppelte
Haushaltsführung, N-AUS, N-Gre, Energetische Maßnahmen, R, R-AUS, R-AV/bAV, SO, Unterhalt, V, V-FeWo, V-Sonstige,
Vorsorgeaufwand, FW, G, S, L, 34a, 34b, 32c, Zinsschranke, WA-ESt, Mobilitätsprämie. EÜR/AVEÜR/SZ/LuF und die
Sonder-/Ergänzungsrechnungen stehen in einer eigenen BMF-Bekanntmachung.

Die Corona-Hilfen (Anlage „Corona-Hilfen“ der Jahre 2021/2022) kommen im Verzeichnis 2025 nicht mehr vor und sind
hier nicht Teil der Matrix.

## 2. Hauptvordruck ESt 1 A (Quelle: `2025ESt1A011NET`, Anleitung)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Antragsarten: ESt-Erklärung, Veranlagungsantrag | 1 | n/a | Die Engine unterscheidet Pflicht- und Antragsveranlagung (`assessment_reason`, § 46 Abs. 2 Nr. 1–4). Ob jemand abgeben muss, sagt `filing_duty` (§ 56 EStDV). |
| Festsetzung Arbeitnehmer-Sparzulage | 1, 34 | vollständig | E3j: `employee_savings_bonus` (20 % / 9 %, Einkommensgrenze); eigener Wert, nicht im Saldo. Mehrere Verträge gleicher Art: NotSupported. |
| Erklärung zur Festsetzung der Kirchensteuer auf Kapitalerträge | 2 | fehlt | Keine Abfrage zum Sperrvermerk. Die Kirchensteuer auf Kapitalerträge selbst wird gerechnet (nur Abzug und Anrechnung). |
| Erklärung zur Feststellung des verbleibenden Verlustvortrags | 1 | nur Kern | `loss_carryforward_closing`, `donation_carryforward_closing` und die Töpfe der anderen Verluste; die App fragt Vorträge nicht ab (Eingang über `PUT /carryforwards`). |
| Festsetzung der Mobilitätsprämie | 3 | vollständig | E3j: `hh.mobility_premium_request`, Knoten `mobility_premium`. |
| Steuernummer, Finanzamt, Wohnsitzwechsel | 4–6 | n/a | |
| Person A: Geburtsdatum, Religion | 8–12 | vollständig | `birth_date`, `church_member`, `state`. Name in der Personenseite. |
| Person A: Adresse, Beruf | 11–16 | n/a | Kein Rechenfaktor, kein Feld. |
| Familienstand mit Datum (verheiratet seit, verwitwet seit, geschieden, dauernd getrennt) | 17–18 | vollständig | E3c: `tp.<id>.spouse_death_date`, `marriage_dissolved_date`, `marriage_conditions_in_year`, `married_again` und die Bedingungsfragen; Knoten `splitting_tariff`. Witwensplitting (§ 32a Abs. 6 Satz 1 Nr. 1) und Sondersplitting im Auflösungsjahr (Nr. 2) werden gerechnet, § 26 Abs. 1 wird für Zusammen- und Einzelveranlagung geprüft (`docs/engine/e3c-family.md`). Ehegatte im EU-/EWR-Ausland oder in der Schweiz (§ 1a): seit E3h gerechnet (`docs/engine/e3h-foreign.md`). |
| Sterbefall | 8, 20 | vollständig | E3c: `tp.<id>.spouse_death_date` und `joint_conditions_at_death`; Todesjahr: Wahl Zusammen-/Einzelveranlagung, Folgejahr: Witwensplitting. § 46 Abs. 2 Nr. 6 in `assessment_reason`. |
| Veranlagungsart Zusammenveranlagung | 19 | vollständig | `filing = joint`, Splitting-Tarif. |
| Veranlagungsart Einzelveranlagung § 26a | 19 | vollständig | E3c: Aufteilung nach § 26a Abs. 2 Satz 1 (wer getragen hat) oder auf gemeinsamen Antrag hälftig (`hh.separate_expenses_halved`) für Spenden, Kirchensteuer, Krankheitskosten, § 35a und § 35c; Entlastungsbetrag § 24b bei Einzelveranlagung 0 (Ehegatten sind nicht „allein stehend“). NotSupported: Unterhalt § 33a bei Hälfte-Antrag, Entlastungsbetrag im Todesjahr des Ehegatten. |
| Gütergemeinschaft | 19 | fehlt | |
| Person B: wie Person A | 20–29 | vollständig | Wie Person A; abweichende Anschrift n/a. |
| Religionswechsel im Jahr, gemischte Konfession, unterschiedliche Bundesländer | 11–12, 23–24 | teilweise | E3j: `church_denomination`, `church_months`, `church_months_previous_state`; Halbteilung, Zwölftelung und Kirchgeld, wo Landesrecht belegt ist. Offene Länder und Fälle: `docs/engine/e3j-small-gaps.md`, Abschnitt 1. |
| Bankverbindung | 30–33 | n/a | |
| Einkommensersatzleistungen (Progressionsvorbehalt) inkl. EU/EWR | 35–36 | vollständig | `benefit_unemployment`, `benefit_sickness`, `benefit_parental`, `benefit_other` → § 32b. E3o: Leistungen aus EU, EWR und Schweiz (Z. 36) `benefit_foreign`. |
| Ergänzende Angaben | 37 | n/a | |
| Unterschrift, Mitwirkung | 38–40 | n/a | |

## 3. Anlagen zu Einkünften

### 3.1 Anlage N (nichtselbständige Arbeit)

Zeilenbereiche aus der Anleitung zur Anlage N („Zeile 4 bis 17“ und folgende).

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Arbeitslohn laut Lohnsteuerbescheinigung (Brutto, Lohnsteuer, Soli, KiSt, Steuerklasse, Vorsorgeanteile) | 4–17 | vollständig | `gross_wage`, `wage_tax`, `solidarity_withheld`, `church_tax_withheld`, `tax_class`, Beiträge. Feldnamen folgen dem Muster 2024 (STATUS.md, „Open“). |
| Ermäßigt besteuerte Bezüge, Entschädigungen, Arbeitslohn für mehrere Jahre (§ 34, Fünftelregelung) | 17 | teilweise | E3e: § 34 Abs. 1 für `severance`, `multi_year_wage` und `profit_extraordinary` mit Zusammenballungsfrage. Renten-/Versorgungsnachzahlungen: Startprüfung `pension_back_payment`. Siehe `docs/engine/e3e-extraordinary-and-capital.md`. |
| Versorgungsbezüge (Zeile Lohnsteuerbescheinigung 8/9), Versorgungsfreibetrag | 11–16 | vollständig | E3d: `service_pension_gross`, `_relief`, `_income` (Versorgungsfreibetrag, Zuschlag, 102 €); Fakten `service_pension_*` je Arbeitgeberquelle, siehe `docs/engine/e3d-pensions.md`. E3o: Sterbegeld, Kapitalauszahlungen, Nachzahlungen (Z. 15, 16) und Kosten, `docs/engine/e3o-employment.md`. |
| Steuerfreier Arbeitslohn nach DBA/ATE, Progressionsvorbehalt | 21–24 | teilweise | E3h: DBA-Freistellung mit Progressionsvorbehalt (`abroad_{n}_*`, Knoten `foreign_progression_income`). Auslandstätigkeitserlass: Startprüfung `foreign_special`. |
| Arbeitslohn ohne Steuerabzug | 18 | unklar | `side_income` rechnet § 46 Abs. 2 Nr. 1 für Nebeneinkünfte, ein Arbeitgeber ohne Lohnsteuer ist aber als Quelle mit `wage_tax` = 0 nicht ausdrücklich beschrieben. |
| Steuerfreie Aufwandsentschädigungen/Einnahmen (Übungsleiter, Ehrenamt, Betreuer, § 3 Nr. 26/26a/26b) | 19 | vollständig | E3g: `volunteer_income` für selbst abzurechnende Einnahmen, Freibeträge 2025/2026. E3o: Nebenjob als Arbeitnehmer `side_job_*`, ein Freibetrag je Person. Aufteilung auf Lohn und selbständige Einnahmen über dem Freibetrag: NotSupported. |
| Lohn-/Entgeltersatzleistungen laut Lohnsteuerbescheinigung | 20 | vollständig | E3o: `src.benefit_employer` (Nr. 15 der Bescheinigung, zum Beispiel Kurzarbeitergeld) je Arbeitgeber. |
| Ansässigkeit Belgien, Grenzgänger, Schweizer Quellensteuer | 25–26 | teilweise | E3r: Grenzgänger Schweiz, Frankreich, Österreich mit Schweizer Abzugsteuer bis 4,5 % (`docs/engine/e3r-foreign-church.md`, Abschnitt 2). Belgien fehlt. |
| Firmenwagen: Nutzungswert berichtigen (Einzelbewertung 0,002 %, selbst getragene Kosten) | 5, 10 | teilweise | `company_car_reduction` (E4e, `docs/engine/e4e-company-car.md`): nur mit Nachweis der Beträge des Arbeitgebers. Fehlt: Strom von zu Hause, Zuzahlung zum Kaufpreis, mehrere Wagen zugleich, Fahrer, pauschal versteuerter Arbeitsweg. |
| Entfernungspauschale (Wege zur ersten Tätigkeitsstätte), Staffel 0,30/0,38, mehrere Wege, ÖPNV-Vergleich, steuerfreie Erstattungen | in 27–83 (Wege: etwa 27–52) | vollständig | `commuting_allowance`, Routen `route_n_*`, `public_transport_costs`, `commuting_tax_free_reimbursement`. 2025: 0,30 / 0,38 ab km 21; 2026: 0,38 ab km 1. Nicht modelliert: Sammelbeförderung, Familienheimfahrten (siehe 3.2). E3o: tatsächliche Kosten bei Behinderung (ganzjährig), Fähre und Flug, pauschal besteuerte Zuschüsse, Zuschüsse der Agentur für Arbeit. |
| Arbeitsmittel | 54–56 | vollständig | `work_equipment_expenses` (E3b-1): je Stück Preis, Monat, Jahr, MwSt.-Art, privater Anteil; GWG bis 800 € netto (952 € brutto) sofort, Computer sofort (BMF 22.02.2022, Parameter ungeprüft), sonst monatsgenaue AfA über die angegebene Nutzungsdauer. Spezifikation: `docs/engine/e3b-work-expenses.md`. |
| Häusliches Arbeitszimmer | 57 | vollständig | `home_office_room_expenses` (E3b-1): nur in Monaten, in denen es der Mittelpunkt ist; das Größere aus tatsächlichen Kosten und 105 € je Monat; Tagespauschale in diesen Monaten ausgeschlossen. |
| Tagespauschale Homeoffice | 58–59 | vollständig | `home_office_allowance`, 6 € je Tag, höchstens 210 Tage (1.260 €). |
| Fortbildungskosten | 60 | vollständig | `training_expenses` (E3b-1): Kosten minus steuerfreie Erstattungen. Erstausbildung/Erststudium: Startprüfung `vocational_training`. |
| Weitere Werbungskosten (Gewerkschaft, Bewerbung, Kontoführung, Telefon …) | 61–64 | vollständig | `union_fees` (2026 zusätzlich zum Pauschbetrag, § 9a Satz 3; Berufsverbände und Kammern dann in `association_fees` unter dem Pauschbetrag), `minor_work_expenses` (Bewerbung, Kontopauschale 16 €, Telefon/Internet 20 %, höchstens 20 €/Monat; Pauschalen Verwaltungspraxis). `other_work_expenses` bleibt als Sammelposten. |
| Reisekosten Auswärtstätigkeit (Fahrt, Übernachtung, Verpflegungspauschalen) | 65–77 | teilweise | `business_travel_expenses` (E3b-1): Inland, eigenes Auto 0,30 €/km, 14/28 € mit Kürzung 20 %/40 %, Übernachtung, Erstattungen. Ausland mit Länderpauschalen: E3h. Dreimonatsfrist überschritten und Fahrten mit anderen Fahrzeugen als dem eigenen Auto: NotSupported oder als tatsächliche Kosten. E3o: Pauschale für Berufskraftfahrer 9 € je Tag (Z. 70). E4c: Reiseziel aus der Liste der BMF-Schreiben, fehlendes Land zählt wie Luxemburg. |
| Werbungskosten in Sonderfällen | 78–83 | teilweise | E3o: Werbungskosten zu Versorgungsbezügen (Z. 78). Übrige Sonderfälle fehlen. |
| Arbeitnehmer-Pauschbetrag (1.230 €) | – | vollständig | `work_expenses` setzt das Größere von Ist-Kosten und Pauschbetrag an. |
| Mehrere Arbeitgeber, Steuerklassenkombinationen | – | vollständig | Mehrere Quellen je Steuerpflichtigem; Pflichtveranlagung Nr. 2, 3a. |

### 3.2 Anlage N-Doppelte Haushaltsführung (Zeilen 13–34, Anleitung)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Fahrtkosten (erste/letzte Fahrt, Familienheimfahrten) | 13–22 | vollständig | `double_household_expenses` (E3b-1): eine Familienheimfahrt je Woche mit der Pauschale je km (2025 0,30 €, 2026 0,38 €, ohne 4.500-€-Grenze), erste/letzte Fahrt mit 0,30 €/km. E3o: Tickets, Flug und Fähre, Motorrad, Firmenwagen, nachgewiesener Kilometersatz, Behinderung. |
| Kosten der Unterkunft (Höchstbetrag 1.000 € je Monat, 2.000 € Obergrenze) | 23–24 | teilweise | Inland mit 1.000 €/Monat auf Durchschnittsbetrag je Monat. Ausland (E3h): 2026 höchstens 2.000 €/Monat, 2025 die notwendige Miete. |
| Verpflegungsmehraufwand (3 Monate) | 25–31 | vollständig | 14 € und 28 € je Tag, höchstens 92 Tage; Mahlzeiten des Arbeitgebers: NotSupported. E3o: vorangegangene Auswärtstätigkeit am selben Ort verkürzt die drei Monate. |
| Sonstige Aufwendungen, weitere doppelte Haushaltsführungen | 32–33 | teilweise | Mehrere Haushalte über mehrere Quellen (je Quelle ein Haushalt); Umzugskosten: `moving_expenses` (E3j, Umzug ins oder aus dem Ausland NotSupported); Einrichtungskosten nur über `other_work_expenses`. |
| Ersatzleistungen des Arbeitgebers | 34 | vollständig | `dhh_reimbursement` (E3b-1); für Dienstreisen `travel_reimbursement`, für Fortbildung `training_reimbursement`. |

### 3.3 Anlage N-AUS, N-Gre, AUS, WA-ESt

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| N-AUS: Wohnsitz, Aufenthalts-/Ausübungstage, Werbungskostenaufteilung (ATE) | 5, 6–10, 17–21, 32–62 | teilweise | E3h: freigestellter Lohn mit Kosten (§ 3c) und Nachweis (§ 50d Abs. 8, 9); den Auslandsanteil gibt der Nutzer an. ATE: Startprüfung `foreign_special`. |
| N-Gre: Grenzgänger Frankreich/Österreich/Schweiz | 1–26 | teilweise | E3r: Tage ohne Heimfahrt, Grenzgebiet, Schweizer Abzugsteuer (`abroad_{n}_border_*`). Teilzeit in der Schweiz über der gekürzten Grenze: NotSupported. Lohnbestandteile einzeln (Z. 7–22) nur als Summe. |
| AUS: ausländische Einkünfte und anzurechnende Steuern | 4–13 | teilweise | E3h: je Staat und Art (`abroad_{n}_*`). E3r: in Deutschland besteuerte Auslandsmieten (`rental_abroad_*`), auch mit Verlust in EU/EWR. Andere Verluste (§ 2a) und `hh.foreign_tax_paid > 0`: NotSupported. |
| AUS: Anrechnung (§ 34c Abs. 1), Abzug, Pauschalierung, DBA-Freistellung/Progressionsvorbehalt | 12–18, 36–52 | teilweise | E4c (`docs/engine/e4c-lay-answers.md`): ohne DBA wird die Anrechnung abgeleitet, wenn der Nutzer die Methode nicht kennt; mit DBA NotSupported `foreign_method_unknown`. E3h: Anrechnung je Staat, Abzug (§ 34c Abs. 2), Freistellung mit Progressionsvorbehalt. E3q: Pauschalierung (§ 34c Abs. 5), § 50d Abs. 7 und 10, offene Verluste (§ 2a): NotSupported `abroad_special_cases`. Fiktive Steuer: Startprüfung `foreign_special`. |
| AUS: Hinzurechnungsbesteuerung, Familienstiftung, § 2a | 19–35 | fehlt | |
| WA-ESt (Wohnsitzwechsel, erweiterte unbeschränkte Steuerpflicht, § 1 Abs. 3 EStG, Wegzug) | 4–29 | teilweise | E3q: Steuerabzug nach § 50a angerechnet, Wegzug mit Beteiligung (§ 6 AStG, § 19 Abs. 3 InvStG): NotSupported `exit_tax`. E3h: Umzug im Jahr, § 1 Abs. 3, § 1a (`residency_check`). E3r: Kapitalerträge für die Grenzen des § 1 Abs. 3, Kinder und Kirchensteuer im Umzugsjahr; Kirchensteuer in BW, BY, HB, HE, HH, SH, TH und, mit deutschem Einkommen aus der Auslandszeit, in MV, NI, NW, RP, SL, SN: NotSupported. § 1 Abs. 2: Startprüfung `foreign_special`. |
| ESt 1 C (beschränkte Steuerpflicht) | 6–66 | teilweise | E3r: Knoten `limited_basic_allowance`, `limited_special_expenses` (`docs/engine/e3r-foreign-church.md`, Abschnitt 5). Kapitalerträge, § 50a, § 2 AStG, Ehepaare, besondere Steuersätze: NotSupported. |

### 3.4 Anlage R, R-AUS, R-AV/bAV, EZVA

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Leibrenten aus der gesetzlichen Rentenversicherung, Berufsständische Versorgung, Basisrente | 4–12 | vollständig | `pension_kind = statutory`: Besteuerungsanteil nach Rentenbeginn (Tabelle bis 2058, Wachstumschancengesetz 0,5-Punkte-Schritte), fester steuerfreier Teil, Folgerente (Satz 8, `pension_previous_years`), Anpassung des steuerfreien Teils (`pension_changed_annual`, Satz 6), Nachzahlungen im Jahresbetrag. E3p: Öffnungsklausel (Z. 10–12, `pension_opening_*`). |
| Leibrenten aus privaten Rentenversicherungen (Ertragsanteil) | 13–18 | vollständig | `pension_kind = annuity`, Ertragsanteil nach Alter bei Rentenbeginn. |
| Zeitrenten | 15, 21 | teilweise | Abgekürzte Leibrenten (§ 55 Abs. 2 EStDV): `pension_kind = temporary`. Reine Zeitrenten ohne Lebensabhängigkeit (Zinsanteil nach § 20 Abs. 1 Nr. 7) sind nicht modelliert. |
| Leibrenten aus sonstigen Verpflichtungsgründen | 19–24 | vollständig | Gleiche Behandlung wie `annuity` (Ertragsanteil nach dem Alter der maßgebenden Person), siehe E3d. |
| Werbungskosten bei Renten | 25–26 | vollständig | E3p: `pension_expenses`, tatsächliche Kosten (`pension_costs` je Rente) oder einmal 102 € je Person für alle Einnahmen nach § 22 Nr. 1, 1a und 5. Ab 2026 zählen Gewerkschaftsbeiträge daneben (`pension_union_fees`, bei Pensionen `service_pension_union_fees`, § 9a Satz 3). |
| Steuerstundungsmodelle, Ansässigkeit Belgien | 27–29 | fehlt | |
| Leistungen aus Altersvorsorgeverträgen (Riester) und betrieblicher Altersversorgung (Anlage R-AV/bAV) | 4–33 | teilweise | E3d: `pension_kind = payout`, je Leistungsmitteilung (§ 22 Nr. 5 Satz 7) Zeilen `pension_payout_full`, `_life_annuity`, `_difference`. Kapitalauszahlung/schädliche Verwendung/Wohnförderkonto (§ 34, § 92a): Startprüfung `retirement_payout_special`. E3p: Nr. 2 (Pensionsfonds, `payout_fund`) und Nr. 4 (`payout_share`) der Leistungsmitteilung, Kosten. |
| Ausländische Renten (R-AUS) | 4–37 | teilweise | E3p: alle Rentenarten nach deutschen Regeln, Fremdwährung, Abkommen nach Angabe der Person (nur Deutschland, Progressionsvorbehalt, Anrechnung). Unklares Abkommen, Einmalzahlungen und Nachzahlungen: NotSupported. |
| Versorgungsbezüge (Beamtenpension, Werkspension): Versorgungsfreibetrag, Zuschlag, § 19 Abs. 2 | in Anlage N | vollständig | Siehe oben (Anlage N). Neuberechnung nach Satz 10 und 11 sowie die Altersgrenze 63/60 (Satz 2 Nr. 2) liegen beim Nutzer (Beginnjahr und Bemessungsgrundlage aus der Lohnsteuerbescheinigung). |
| Altersentlastungsbetrag | in Anlage Sonstiges/Berechnung | vollständig | `old_age_relief` mit Tabelle § 24a; mit Kapitalerträgen im Tarif NotSupported („Altersentlastungsbetrag together with capital income at the tariff (§ 32d Abs. 6)“). Versorgungsbezüge zählen nicht zur Bemessungsgrundlage (E3d: `wages` ohne Versorgungsbezüge). E3p: voll besteuerte Betriebsrenten, Riester und erhaltener Unterhalt zählen mit, Aufrundung auf volle Euro (R 24a EStR). |
| Vereinfachte Veranlagung von Rentnern (EZVA, Länderformular) | – | fehlt | Eigener Vordruck der Länder (BMF 17.10.2025); nicht modelliert. |
| Pflichtveranlagung reiner Rentner | – | fehlt | Offen. |

### 3.5 Anlage KAP, KAP-BET, KAP-INV

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Günstigerprüfung (§ 32d Abs. 6) | 4 | vollständig | `capital_tax_option`, Anspruch `capital_tariff_check`; Vergleich von Steuer, Soli und Kirchensteuer, mit Anrechnung ausländischer Steuer. |
| Überprüfung des Steuereinbehalts, Erklärung zur Kirchensteuerpflicht | 5–6 | teilweise | E3e: die Summen werden immer veranlagt und die einbehaltene Steuer angerechnet (§ 32d Abs. 4); `cap_without_withholding` macht die Veranlagung zur Pflicht. Keine gesonderte Kirchensteuererklärung. |
| Kapitalerträge ohne Steuerabzug (Zinsen, Dividenden, Aktiengewinne), Sparer-Pauschbetrag 1.000/2.000 | 7–19 | vollständig | `cap_other`, `cap_shares`, `saver_allowance_used`. E3p: Prozess- und Verzugszinsen (Z. 26a, `cap_late_interest`). |
| Kapitalerträge mit Steuerabzug, Verlustverrechnung (Aktien-, Sonstige-Topf) | 14–32 | vollständig | `capital_netting` mit Verlusttöpfen. Beide Ehegatten mit Aktienverlusten im selben Topf: NotSupported („needs exactly one holder“). |
| Kapitalerträge zum Tarif (§ 32d Abs. 2: Gesellschafter, Angehörigen-Darlehen) | 20–23 | teilweise | E3e: Nr. 1 (`cap_tariff_taxed`) und Nr. 3 (`cap_option_*`). Nr. 2 und 4: Startprüfung `capital_special`. |
| Anrechenbare Steuern (Kapitalertragsteuer, Soli, KiSt einbehalten) | 37–45 | vollständig | `capital_tax_withheld`, `capital_soli_withheld`, `capital_church_tax_withheld`; zu tariflich besteuerten Erträgen (Z. 43–45) E3p: `capital_tariff_*_withheld`. |
| Ausländische Kapitalerträge, anrechenbare Quellensteuer | 40–46 | teilweise | E3p: fiktive Quellensteuer (Z. 42); § 36a (Z. 46): Startprüfung `capital_special`. E3e: § 32d Abs. 5 je Ertrag (`foreign_tax_items`) und aus der Bankbescheinigung (`cap_foreign_tax`). § 34c für andere Einkünfte: E3h. |
| Kapitalerträge nach § 11 StAbwG | 33 | fehlt | Startprüfung `capital_special`. |
| Steuerstundungsmodelle | 55 | fehlt | |
| KAP-BET: Beteiligungen (gesonderte Feststellung) | 8, 9, 12, 13 | teilweise | E3j: Anteile an Aktiengewinnen und übrigen Erträgen (`cap_community_*`), Steuern in den Feldern der Bank; keine Verteilung innerhalb der Gemeinschaft. |
| KAP-INV: Ausschüttungen, Vorabpauschalen, Veräußerungen (Aktien-, Misch-, Immobilienfonds mit Teilfreistellung) | 4–29 | vollständig | `cap_fund_equity`, `cap_fund_mixed`, `cap_fund_real_estate`, `cap_fund_foreign_real_estate`, `cap_fund_other`; Teilfreistellung nach § 20 InvStG. Vorabpauschale und Veräußerung teilen dieselben Felder (keine getrennte Ermittlung). |
| KAP-INV: Ermittlung Vorabpauschale und Veräußerungsgewinn aus Anschaffungskosten | 30–56 | teilweise | E3e: Vorabpauschale je Bestand (`fund_items`), Basiszins des Vorjahres (2025: ungeprüft). Veräußerungsgewinn aus Anschaffungskosten fehlt. |
| KAP-INV: bestandsgeschützte Alt-Anteile, Freibetrag, Fiktiver Gewinn 2017 | 15, 18, 55–56 | teilweise | E3j: `old_fund_gains` mit persönlichem Restfreibetrag (`old_fund_allowance_left`), der jedes Jahr aus dem Bescheid eingegeben wird; fiktiver Gewinn 2017 als Betrag in `cap_other`. |
| Teileinkünfteverfahren (§ 32d Abs. 2 Nr. 3, § 3 Nr. 40) | – | vollständig | E3e: Antrag `cap_option_request`; Kirchensteuer nach § 51a Abs. 2 Satz 2. |

### 3.6 Anlage V, V-FeWo, V-Sonstige

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Objektangaben (Lage, Einheitswert, Erwerb, Nutzungsart, Wohnfläche) | 6–12 | teilweise | E3f: je Objekt eine Quelle `rental` (Art, Ausland ja/nein, Eigentumsanteil, Flächen, Erwerb, Fertigstellung). Lage und Aktenzeichen sind keine Rechenangaben. Ausland: NotSupported. |
| Mieteinnahmen, Umlagen, sonstige Einnahmen, Zuschüsse | 13–31 | vollständig | E3f: `rental_receipts` mit Zehn-Tage-Regel (§ 11) für die Miete. Spezifikation: `docs/engine/e3f-rental.md`. |
| AfA Gebäude (§ 7 Abs. 4, 5, 5a; Sonderabschreibung, Denkmal) | 33–41 | teilweise | E3f: § 7 Abs. 4 (2 / 2,5 / 3 %, kürzere Nutzungsdauer), Abs. 5a mit Wechsel, § 7b. E3l: §§ 7h, 7i und verteilter Erhaltungsaufwand §§ 11a, 11b bei Vermietung. Nicht: § 7 Abs. 5 (Altfälle), §§ 7h, 7i im Betrieb. |
| AfA bewegliche Wirtschaftsgüter | 42–45 | vollständig | E3f: `rental_furniture_depreciation`; bis 800 € netto als sonstige Kosten. |
| Schuldzinsen | 46–48 | vollständig | E3f: Zinsen und Finanzierungskosten als Jahresbeträge. |
| Erhaltungsaufwendungen (inkl. Verteilung nach § 82b EStDV) | 55–72 | vollständig | E3f: sofort, verteilt (auch Vorjahre, Rest bei Ende der Vermietung), anschaffungsnahe Herstellungskosten (15 %). |
| Umgelegte/nicht umgelegte Kosten, sonstige Kosten | 73–82 | vollständig | E3f: Aufteilung nach Fläche und Zeit, Direktkosten getrennt. |
| Verbilligte Überlassung (Entgelt unter 66 %) | 87–88 | vollständig | E3f: drei Bänder (§ 21 Abs. 2), Prognose als Ja/Nein. |
| V-FeWo: Ferienwohnung, kurzfristige Vermietung | 4–43 (vier Objekte) | teilweise | E3f: Selbstnutzung und Leerstand zeitanteilig, Prognose als Ja/Nein; gewerbliche Vermietung: Startprüfung `rental_special`. |
| V-Sonstige: Grundstücksgemeinschaften, unbebaute Grundstücke | 4–39 | teilweise | E3f: Anteil aus Feststellungsbescheid als Betrag, unbebaute Grundstücke. Nicht: bewegliche Sachen, Rechte, §§ 15a, 15b (`rental_special`). |
| Photovoltaik: steuerfreier Betrieb (§ 3 Nr. 72 EStG) | – | teilweise | E3f: am Objekt Ja/Nein mit Größengrenzen; größere Anlagen NotSupported (Gewerbebetrieb). |
| Verkauf innerhalb von zehn Jahren (§ 23) | Anlage SO | teilweise | E3f: Gewinn mit Hinzurechnung der AfA; bei Selbstnutzung NotSupported. |
| FW: Wohneigentumsförderung (§ 10e, § 10f, Baudenkmal-Eigennutzung) | 4–16 | teilweise | E3l: § 10f mit 9 % über zehn Jahre. § 10e ist zeitlich ausgelaufen. Beginn der Einkunftserzielung: NotSupported. |

### 3.7 Anlage G, S, L, EÜR, 34a, 34b, 32c, Zinsschranke

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| G: Gewinn aus Gewerbebetrieb (Eingabe als fertiger Betrag) | 4–10 | nur Kern | `business_profit`; App-Feld `src.<id>.profit` ohne Gewinnermittlung. |
| S: Gewinn aus selbständiger Arbeit | 4–9 | nur Kern | Wie G; in `kind = self_employed`. |
| G/S/L: Beteiligungen an Personengesellschaften, gesonderte Feststellung | G 11–46, S 10–29, L 11–35 | teilweise | E3q (`docs/engine/e3q-participations.md`): `participations`, ein Eintrag je Bescheid, mit Teileinkünften, § 15a, § 35 und Verkauf des Anteils. §§ 3a, 5a, 15 Abs. 4, 15b, 34a, 50d Abs. 10 und Organschaft: NotSupported `participation_special_cases`. |
| Verkauf von Anteilen ab 1 % (§ 17) | G 82–98 | teilweise | E3q: `share_sales`, Teileinkünfte, Freibetrag nach Anteil, Verlustgrenzen. § 6 AStG, § 17 Abs. 5 und 6, § 50i, Preis als Rente: NotSupported `share_sale_event`. |
| § 35 EStG Gewerbesteuer-Ermäßigung | G 51–56 | vollständig | `trade_tax_reduction`; Eingaben `trade_tax_base_amount`, `trade_tax_payable`. Selbständiger mit Gewerbesteuerangaben: NotSupported. |
| § 34a Thesaurierungsbegünstigung | G 49, S 30; Anlage 34a nicht beschafft | NotSupported | Nur mit Bilanz möglich (§ 34a Abs. 2), Bilanzen und Feststellungen der Vorjahre werden nicht gerechnet; Startprüfung `retained_profit`. |
| Veräußerungsgewinn Betrieb, Freibetrag (§ 16 Abs. 4), § 34 Abs. 1 und 3 | G 61–78, S 35–52, L 44–55 | teilweise | E3g: `disposal_income`, Freibetrag mit Abschmelzung, Fünftelregelung oder ermäßigter Satz. Sonderfälle (Anteile an Kapitalgesellschaften, Erwerb durch sich selbst, Teilanteil, §§ 6b/6c, Realteilung, Verpachtung) NotSupported; der Übergangsgewinn wird abgefragt, nicht gerechnet. E3k: Gewinne über 5 Mio. € und beide Tarifvergünstigungen im selben Jahr (EStH H 34.2, Beispiel 5); zusammen mit Progressionseinkünften oder negativem Resteinkommen NotSupported. |
| Teileinkünfteverfahren Betriebsvermögen | G 47, S 22, L 37 | vollständig | E3e: `partial_income_exempt` / `partial_income_nondeductible`, Kirchensteuer nach § 51a Abs. 2 Satz 2. |
| EÜR (§ 4 Abs. 3): Einnahmen, Ausgaben, Umsatzsteuer, Anlagen, § 7g | 1–107+ | teilweise | E3g: `cash_profit` als Alternative zum eingetippten Gewinn (`docs/engine/e3g-business.md`). E3k (`docs/engine/e3k-business-leftovers.md`): Ein-Prozent-Regel und Fahrtenbuch mit E-Autos, Kostendeckelung und Umsatzsteuer, Wege und Familienheimfahrten mit Firmenwagen, Schuldzinsen nach § 4 Abs. 4a (Anlage SZ), Gebäude (§ 7 Abs. 4), Einlagen aus dem Privatvermögen, Betriebsausgabenpauschalen (EStH H 18.2, Kindertagespflege). NotSupported: Zinsschranke, Rücklagen §§ 6b/6c, außergewöhnliche Abschreibung, Rückgängigmachung § 7g, Betriebsgebäude mit Baubeginn oder Kaufvertrag vor 2001. Zeilennummern der Anlage EÜR sind nicht geprüft. |
| L: Land- und Forstwirtschaft (Anlage L, 32c Tarifglättung) | L 4–110; Anlage 32c nicht beschafft | teilweise | E3l (`docs/engine/e3l-agriculture.md`): Gewinn eingetippt, § 13a oder EÜR im Kalenderjahr, Aufteilung des Wirtschaftsjahres, § 13 Abs. 3, § 14. § 32c gibt es nur für 2025 und 2028, für 2025 NotSupported. |
| 34b: außerordentliche Holznutzungen | 6–40 | teilweise | E3l: halber und viertel Steuersatz mit Nutzungssatz. Nicht: Sonderregeln per Verordnung, Zusammentreffen mit § 34. |
| Zinsschranke | G 111 | NotSupported | Ab 3 Mio. € Zinsaufwand lehnt `cash_profit` ab (§ 4h). |

### 3.8 Anlage SO (sonstige Einkünfte)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Wiederkehrende Bezüge | 4 | vollständig | E3p: `recurring_income`. |
| Unterhaltsleistungen (Empfänger, Realsplitting-Gegenseite) | 5–7 | vollständig | E3p: `recurring_receipts`, höchstens so viel, wie der Zahler absetzen kann (13.805 € und Basisversicherung). Zwei Zahler über dem Höchstbetrag: NotSupported. |
| Versorgungsleistungen, Ausgleichsleistungen Versorgungsausgleich | 8–10 | vollständig | E3p: `transfer_support_received`, `equalisation_avoidance_received`, `equalisation_received` mit dem steuerpflichtigen Betrag. |
| Werbungskosten zu SO | 11–13 | teilweise | E3p: Kosten (Z. 11) mit dem gemeinsamen Pauschbetrag. Bezüge nach § 22 Nr. 1 Satz 2 (Z. 12–13): NotSupported. |
| Einkünfte aus Leistungen (§ 22 Nr. 3), Freigrenze 256 € | 14–22 | vollständig | `services_income`, Topf `other_services_22_3`. Verlust ohne Verzicht auf Rücktrag: NotSupported. E3p: Staking, Lending, Airdrops (Z. 14–15, `crypto_services_*`) in derselben Freigrenze. |
| Abgeordnetenbezüge | 23–32 | fehlt | E3p: wird gefragt und abgelehnt (`parliament_member`). |
| Private Veräußerungsgeschäfte Grundstücke (§ 23 Abs. 1 Nr. 1) | 34–42 | teilweise | Als Summen `private_sales_gains` / `private_sales_losses` (Freigrenze 1.000 €, Verlustvortrag). Haltefristen, Eigennutzung und Berechnung der Anschaffungskosten fehlen. |
| Kryptowerte und andere Wirtschaftsgüter (Haltefrist 1 Jahr, Staking) | 45–57 | teilweise | E5a: Kryptowerte aus Dateien mit Haltefrist, Durchschnitt oder FIFO, Tausch, Staking (`docs/engine/e5a-crypto.md`); andere Wirtschaftsgüter nur als Summen. Forks, Margin und NFT fehlen. Staking zählt zu den Leistungen (Z. 14–15). |
| Verlustabzug private Veräußerungsgeschäfte | 66 | nur Kern | Verlusttopf `private_sales_23`; kein Verlustrücktrag. |
| Holdings (Einzelkonten, Lots) | – | NotSupported | „Holdings are not supported: enter capital income and private sales as aggregates“. Kryptowerte haben ihren eigenen Rechenweg (E5a). |

## 4. Anlagen zu Abzugsbeträgen und Ermäßigungen

### 4.1 Anlage Sonderausgaben (Zeilen 4–41, Anleitung)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Kirchensteuer gezahlt/erstattet | 4 | vollständig | `church_tax_special_expense`, `hh.church_tax_paid_other`, `hh.church_tax_refunded`. Erstattung über Zahlung: NotSupported (§ 10 Abs. 4b). |
| Spenden und Mitgliedsbeiträge, Spendenvortrag, Parteien, Wählervereinigungen | 5–8 | vollständig | `donations_deduction` (20 %), `hh.party_donations` (§ 34g); Vortrag über `large_donation`. E3n: `hh.donations_eu` (EU/EWR, § 10b Abs. 1 Satz 2 bis 6), `hh.voter_group_donations` mit eigenem Höchstbetrag (§ 34g Satz 1 Nr. 2). Parteispende über der Steuer: NotSupported. Zusammenveranlagung mit Restvortrag: NotSupported. |
| Spenden in den Vermögensstock einer Stiftung, EU-/EWR-Ausland | 8–12 (nach Anleitung) | vollständig | E3j: `foundation_donations_deduction`, Jahresbetrag nach Wahl, 1 bzw. 2 Mio. € in zehn Jahren; offener Rest und bisheriger Abzug werden aus dem Bescheid eingegeben. Hälftiger Antrag nach § 26a Abs. 2 Satz 2: NotSupported. E3n: Stiftungen im EU-/EWR-Ausland (`hh.foundation_donations_eu`). |
| Eigene Berufsausbildung (§ 10 Abs. 1 Nr. 7, 6.000 €) | 13–14 | vollständig | `vocational_training_deduction`, `tp.<id>.vocational_training_costs`, je Ehegatte. |
| Versorgungsleistungen (Renten, dauernde Lasten) | 15–28 | vollständig | `transfer_support_deduction` (§ 10 Abs. 1a Nr. 2, ohne Höchstbetrag). Die Voraussetzungen stehen im Fragetext. |
| Unterhalt an geschiedenen/getrennt lebenden Ehegatten (Realsplitting, § 10 Abs. 1a Nr. 1) | 29–36 | vollständig | E3m: `maintenance_deduction` bis 13.805 € je Empfänger, erhöht um die Basis-Kranken- und Pflegebeiträge (4 % Kürzung bei Krankengeld); zwei Empfänger je Zahler. Die Zustimmung (Anlage U) nennt der Fragetext. |
| Schuldrechtlicher Versorgungsausgleich, Ausgleichsleistungen | 37–41 | vollständig | `equalisation_deduction` (§ 10 Abs. 1a Nr. 3 und 4, ohne Höchstbetrag). |
| Kinderbetreuungskosten | Anlage Kind 67–73 | vollständig | Siehe 4.4. |
| Schulgeld | Anlage Kind 56–58 | vollständig | Siehe 4.4. |
| Sonderausgaben-Pauschbetrag (36/72 €) | – | vollständig | `special_expenses_lump_sum`. |

### 4.2 Anlage Vorsorgeaufwand (Zeilen 4–55)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Altersvorsorge: Basisrente, Beiträge zur gesetzlichen Rentenversicherung, Höchstbetrag | 4–10, 50–55 | vollständig | `pension_provisions` (Arbeitnehmer- und Arbeitgeberanteil aus der Lohnsteuerbescheinigung, `basic_pension_contributions`; E3m: `occupational_scheme`, `voluntary_pension_contributions`, `pension_refunds`; Vorstände und Gesellschafter-Geschäftsführer `pension_exempt`). Beamte (`civil_servant`): Höchstbetrag um den fiktiven Gesamtbeitrag zur allgemeinen Rentenversicherung gekürzt (§ 10 Abs. 3 Satz 3, E3d), Beihilfe-Höchstbetrag 1.900 € bei den sonstigen Vorsorgeaufwendungen. |
| Kranken- und Pflegeversicherung (Basisabsicherung, Krankengeld-Kürzung 4 %), Zuschüsse, Erstattungen, Ausland, Mitversicherte | 11–42 | vollständig | E3m: `basic_health_provisions`, `foreign_health_provisions`, `dependants_health_provisions`, `excess_health_refund` (Erstattungsüberhang § 10 Abs. 4b), Vorauszahlungen über dem Dreifachen. NotSupported: ausländische Globalbeiträge, Beiträge auf teilweise steuerfreie Einkünfte (docs/engine/e3m-insurance.md). |
| Weitere Vorsorgeaufwendungen (Arbeitslosen-, Haftpflicht-, Unfall-, Berufsunfähigkeitsversicherung, Zusatztarife, Verträge vor 2005) | 22, 27, 43–49 | vollständig | `other_provisions`, Höchstbetrag 1.900/2.800 €, `further_insurance`, `sick_pay_contributions`, `unemployment_employee`. |
| Ergänzende Angaben (Beihilfe, Zuschüsse) | 49–55 | vollständig | `health_cost_support`. |

### 4.3 Anlage AV (Riester) und Anlage Kind (Kinderzulage)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Altersvorsorgebeiträge, zusätzlicher Sonderausgabenabzug (§ 10a), Günstigerprüfung gegen die Zulage | AV 16–31 | vollständig | E3d: `riester_deduction_claim`, `riester_deduction` (Günstigerprüfung), `riester_allowance_addition` (Zulage zur Steuer, § 2 Abs. 6 Satz 2). Der Vergleich rechnet die Steuer nach Ermäßigungen und § 31 (Kinderfreibetrag gegen Kindergeld); die Zulage wird erst nach den Ermäßigungen hinzugerechnet (BFH X R 11/21). |
| Begünstigte Personen (unmittelbar/mittelbar), Kinder | AV 4–15 | vollständig | `riester_status` (none/direct/indirect), Grundzulage, Berufseinsteiger-Bonus, Kinderzulage je Kind (`riester_child_allowance`), Mindesteigenbeitrag (`riester_allowance`). Mittelbar Begünstigte nur bei gemeinsamer Veranlagung. |

### 4.4 Anlage Kind (Zeilen 4–73, Anleitung)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Kind, Geburtsdatum, Identifikation, Kindschaftsverhältnis | 4–15, 39–44 | teilweise | `child.<id>.birth_date`, Verhältnis `own`, `foster`, `step_or_grandparent`. E3c: Pflegekinder (Anteil 2 bei `other_parent_full_share`) und Übertragung auf Stief-/Großeltern (§ 32 Abs. 6 Satz 10, 11) bei Einzel- und getrennter Veranlagung; bei Zusammenveranlagung bleibt der doppelte Anteil. Wohnsitz im Ausland: Ländergruppen seit E3h. |
| Kindergeldmonate, Anspruchsdauer | 16–20 | vollständig | `child_benefit_months`, `child_months`. |
| Kind in Berufsausbildung (18–24), Übergangszeiten, Freiwilligendienst, Arbeitsuche, Erwerbstätigkeit | 16–25 | vollständig | E3n: `child_months` je Kalendermonat aus bis zu zwei Zeiträumen (`training_*`), Übergang bis vier volle Monate, Ausschluss nach der ersten Ausbildung bei Arbeit über 20 Stunden (`work_*`), Arbeitsuche bis 21 (`job_seeking_*`). |
| Kind mit Behinderung über 25 (§ 32 Abs. 4 Nr. 3) | 21 | vollständig | E3c: `child.<id>.disabled_over_25` und `disability_before_25`; Status in allen Monaten, auch für die Kinderbetreuungskosten. |
| Kinderfreibetrag, Betreuungsfreibetrag, Günstigerprüfung mit Kindergeld, Halbierung, Übertragung | – | vollständig | `child_allowances`, `child_allowance_test`, `child_benefit_addition`, Anteil 1 oder 2. E3c: Übertragung des Kinderfreibetrags samt Betreuungsfreibetrag (Satz 6, 7, Unterhalt, Unterhaltsvorschuss-Monate) und nur des Betreuungsfreibetrags (Satz 8, 9) über `link.<kind>.<person>.allowance_transfer`; bei Zusammenveranlagung NotSupported. |
| Übernommene Kranken-/Pflegebeiträge des Kindes | 27–38 | vollständig | E3m: `child.<id>.insurance_*`, `own_insurance_*`, `foreign_insurance_*`; Knoten `dependants_health_provisions`. |
| Entlastungsbetrag für Alleinerziehende | 45–51 | vollständig | `single_parent_relief` mit `single_parent_months`. Bei getrennter Veranlagung 0 (E3c, § 24b Abs. 3 Satz 1), nicht bei gemeinsamem Haushalt mit Erwachsenen (NotSupported). |
| Ausbildungsfreibetrag für auswärts untergebrachte volljährige Kinder (§ 33a Abs. 2) | 52–55 | vollständig | `education_allowance`, `education_away_months`; E3n: vereinbarte Aufteilung `education_share_percent`. |
| Schulgeld (30 %, höchstens 5.000 €) | 56–58 | vollständig | `school_fees`; E3n: vereinbarte Aufteilung `school_share_percent`. |
| Übertragung Behinderten-/Hinterbliebenen-Pauschbetrag | 59–63 | vollständig | `child_disability_transfer`, E3n: `child_survivors_transfer`, vereinbarte Aufteilung, voller Betrag bei übertragenem Kinderfreibetrag (§ 33b Abs. 5 Satz 2, 3). |
| Übertragung Fahrtkostenpauschale | 64–66 | vollständig | In `disability_travel_lump_sum`, E3n: vereinbarte Aufteilung `travel_share_percent`. |
| Kinderbetreuungskosten (80 %, höchstens 4.800 €) | 67–73 | vollständig | `childcare_expenses`. E3c: im Jahr des 14. Geburtstags nach Monaten aufgeteilt (Höchstbetrag nicht gekürzt), behindertes Kind über 14 ohne Altersgrenze (`disabled_over_25` und `disability_before_25`). E3n: Erstattungen (`childcare_refund`) und vereinbarte Aufteilung (`childcare_share_percent`). Erstattung über den Kosten: NotSupported. |
| Kinderzulage Riester | – | vollständig | Siehe 4.3 (`link.<kind>.<person>.riester_child_allowance`). |

### 4.5 Anlage Unterhalt (§ 33a Abs. 1)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Unterhaltsberechtigte Person, Wohnsitz, Verwandtschaft | 4–18 | vollständig | `support_deduction`: je Person (`hh.support_<n>_*`) Höchstbetrag `support_max` (Grundfreibetrag), Voraussetzungen als Ja/Nein, Aufteilung bei mehreren Zahlenden. |
| Eigene Einkünfte der unterstützten Person, Kürzung | 31–40, 62–71 | vollständig | Einkünfte über 624 € und Ausbildungshilfe mindern, zeitanteilig nach Monaten (§ 33a Abs. 3). |
| Unterhalt an Personen im Ausland (Ländergruppen) | 30 | vollständig | E3h: Ländergruppe, Bedürftigkeit wird gefragt. |
| Eigenes Einkommen der unterhaltenden Person, Opfergrenze | 4–9 | vollständig | E3r (`docs/engine/e3r-foreign-church.md`, 1): Opfergrenze und Kopfteile aus dem Nettoeinkommen (BMF 15.10.2025), Abzug gekappt. NotSupported: Haushaltsgemeinschaft nur für einen Teil des Jahres über dem Anteil der Monate, Haushalt und andere zugleich. |
| Übernommene Basis-Kranken-/Pflegebeiträge | 41–44, 72–75 | vollständig | `hh.support_<n>_insurance` erhöht den Höchstbetrag. |

### 4.6 Anlage Außergewöhnliche Belastungen (Zeilen 4–41)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Behinderten-Pauschbetrag (GdB 20–100, H/Bl) | 4–9 | vollständig | `disability_lump_sum`; Merkzeichen G, aG und Fahrtkostenpauschale. GdB nicht aus {20…100 in Zehnerschritten}: NotSupported. |
| Hinterbliebenen-Pauschbetrag | 10 | vollständig | `survivors_lump_sum`, `tp.<id>.survivors_pension`, 370 €. Der des Kindes: Anlage Kind. |
| Pflege-Pauschbetrag (Pflegegrad 2–5, Merkzeichen H, mehrere Pflegende) | 11–20 | vollständig | `care_lump_sum`, `care_grade`, `care_persons_sharing`, E3n: `care_mark_h`; Wahl zwischen Pauschbetrag und Kosten derselben Person (`hh.care_others_choice`). |
| Behinderungsbedingte Fahrtkostenpauschale | 21–22 | vollständig | `disability_travel_lump_sum`. |
| Andere Aufwendungen (Krankheit, Pflege, Behinderung, Bestattung, Sonstiges): zumutbare Belastung nach BFH-Stufen | 23–41 | vollständig | E3n (`docs/engine/e3n-burdens-children.md`): `burden_costs`, `illness_burden` mit `reasonable_burden`; Haushaltsersparnis, Erstattungen, Nachlass, Wahlrecht Pauschbetrag gegen Einzelkosten, Anteil für § 35a (`burden_services_share`). Prozesskosten und Diätverpflegung sind gesetzlich ausgeschlossen (Hilfetext). Eigene Pflegekosten mit hälftigem Antrag nach § 26a: NotSupported. |

### 4.7 Anlage Haushaltsnahe Aufwendungen (§ 35a)

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| Geringfügige Beschäftigung im Haushalt (20 %, 510 €) | 4–9 | vollständig | `hh.household_minijob`. |
| Haushaltsnahe Dienstleistungen (20 %, 4.000 €) | 10–20 | vollständig | `hh.household_services`. |
| Handwerkerleistungen (20 %, 1.200 €) | 21–41 | vollständig | `hh.craftsmen_labour`. |
| Gemeinsamer Haushalt, Aufteilung der Höchstbeträge | 10–15 | vollständig | E3n: halbe Höchstbeträge, vereinbarte Aufteilung, volle Höchstbeträge bei zeitweise eigenem Haushalt, zwei Haushalte vor der Ehe. NotSupported: mehrere andere Erwachsene ohne Aufteilung, nur ein Ehegatte mit eigenem Haushalt. |

### 4.8 Anlage Energetische Maßnahmen (§ 35c), Anlage Sonstiges, Mobilitätsprämie

| Block | Zeilen | Status | Hinweis |
|---|---|---|---|
| § 35c: begünstigtes Objekt, eigene Aufwendungen, Energieberater, Hybridisierung, Miteigentum | 4–53 | teilweise | `energy_reduction`: je Objekt (`hh.energy_<n>_*`) 7 % + 7 % + 6 %, Höchstbeträge, 40.000 € je Objekt, Energieberater 50 %, Bescheinigung als Ja/Nein, begrenzt auf die Steuer, nach § 35a. Miteigentum nach Anteil (E3j). E3n: Anteil der selbst bewohnten Fläche (`total_area`, `own_area`), andere Förderung (`other_support`, § 35c Abs. 3). NotSupported: Flächenanteil zusammen mit Miteigentum. |
| Sonstiges: Erbschaftsteuer-Ermäßigung § 35b | 4–8 | teilweise | E3l. NotSupported: Vorerwerbe, zusammen mit § 35c, § 34 oder § 34b. |
| Sonstiges: Kulturgüter (§ 10g) | 9–15 | teilweise | E3l: 9 % über zehn Jahre. Beginn der Einkunftserzielung: NotSupported. |
| Sonstiges: Spendenvortrag, Verlustabzug, § 2a-Verluste, Alt-Anteile-Freibetrag | 16–20 | nur Kern | `large_donation`, `loss_10d` und weitere Töpfe, über `carryforwards`. Rücktrag (Z. 18 Verzicht): `loss_carried_back` und `waive_loss_carryback`. |
| Sonstiges: Forschungszulage, Bauabzugsteuer | 22–23 | vollständig | E3q: als Anrechnung in `withheld_income_tax`, nur festgesetzte und noch nicht verrechnete Beträge. |
| Sonstiges: Aufteilung Abzugsbeträge bei Einzelveranlagung | 21 | fehlt | Siehe 2. |
| Mobilitätsprämie (Pendler unter Grundfreibetrag, ab Entfernungskilometer 21) | 4–20 | teilweise | E3j: 14 % ab km 21 für Arbeitsweg, Betrieb und Familienheimfahrten, Anrechnung im Saldo. NotSupported bei Kappung auf 4.500 €, Erstattung oder Ticketkosten. |

## 5. Querschnitt: Tarif, Kirchensteuer, Soli, Verlust

| Block | Status | Hinweis |
|---|---|---|
| Einkommensteuertarif (Grund, Splitting) | vollständig | `tariff_tax`; Tarife 2021–2026 in `regeln/<jahr>/tarif-est.yaml`. |
| Progressionsvorbehalt (§ 32b) | vollständig | `progression_amount`; Steuersatz auf vier Nachkommastellen, Steuer auf volle Euro abgeschnitten (EStH H 32b; E3j). |
| Solidaritätszuschlag mit Milderung, Soli auf Abgeltungsteuer | vollständig | `solidarity_surcharge`. |
| Kirchensteuer (8 %/9 %) mit Kinderfreibeträgen in der Bemessung | teilweise | `church_tax` (E3j): konfessionsverschiedene Ehe, ein Mitglied unter zwei Ehegatten, Kappung, besonderes Kirchgeld, Teiljahr und Umzug zwischen Ländern. Je Land und Kirche nur, wo eine Quelle vorliegt, sonst NotSupported nur für den Sonderfall (`docs/engine/e3j-small-gaps.md`). Sätze `checked: false`. |
| Härteausgleich (§ 46 Abs. 3) | vollständig | `hardship_relief`: eine Summe der Nebeneinkünfte beider Ehegatten (EStH H 46.3), vermindert um den Altersentlastungsbetrag, der darauf entfällt (Satz 2, § 70 EStDV; E3j). |
| Verlustabzug (Rücktrag, Vortrag, Mindestbesteuerung) | vollständig | `losses.py`; Zuordnung bei teilweise abziehbaren Vorträgen beider Ehegatten: NotSupported. |
| Witwensplitting, Gnadensplitting (§ 32a Abs. 6) | vollständig | E3c, siehe 2 und `docs/engine/e3c-family.md`. |
| Steuerabzugsbeträge, Vorauszahlungen | vollständig | `withheld_income_tax` (Lohn- und Kapitalertragsteuer), `prepaid_income_tax`, `prepaid_solidarity`, `prepaid_church_tax` (Vorauszahlungen, § 36 Abs. 2 Nr. 1 EStG). Bei Einzelveranlagung zählt der eingegebene Anteil. |
| Pflicht zur Abgabe (§ 25 Abs. 3 EStG, § 56 EStDV, § 46 Abs. 2 Nr. 1–7) | teilweise | `filing_duty`, `assessment_reason`; nicht gefragt: Nr. 4a Buchst. d, Nr. 5 mit § 39c Abs. 3 (`docs/app/e5d-filing.md`). |

## 6. Änderungen 2025 und 2026

Belegt (Haufe-Übersicht und Anleitung):

- Vordrucke 2025 geändert: N, KAP, KAP-BET, KAP-INV, R-AUS, SO, V. Zum Beispiel KAP Z. 32 (Verluste aus
  Uneinbringlichkeit gestrichen), Z. 33 (§ 11 StAbwG), N Z. 11 (steuerbegünstigte Versorgungsbezüge).
  Quelle: <https://www.haufe.de/steuern/finanzverwaltung/einkommensteuererklaerung-2025-aenderungen-in-den-vordrucken/aenderungen-in-den-vordrucken-der-ueberschusseinkuenfte-2025_164_670430.html>
- Neu in der Anleitung 2025 („Neu!“): Mobilitätsprämie (Antrag Z. 3 des Hauptvordrucks, Anlage Mobilitätsprämie),
  Pflichtveranlagung bei Lohnsteuerklasse mit Großbuchstaben S bei früheren Dienstverhältnissen, Antrag für
  Auslandswohnsitz mit familienbezogenen Vergünstigungen, Anlage Zinsschranke und Photovoltaik-Steuerfreiheit.
- EÜR 2026 mit AVEÜR und SZ ist veröffentlicht (BMF 01.09.2026) und im Register. Die übrigen Vordrucke 2026 waren
  am 01.01.2027 nicht abrufbar.

Aus dem Code belegt: 2026 Entfernungspauschale 0,38 € ab Kilometer 1 (Steueränderungsgesetz 2025, BGBl. 2025 I Nr.
363), Kinderfreibetrag 3.414 €, Kindergeld 259 €.

Übungsleiter-/Ehrenamtspauschale (E3g) und Aktivrente (steuerfrei bis 2.000 € monatlich ab 2026, § 3 Nr. 21
EStG, E3j) sind an der Primärquelle geprüft und gerechnet.

## 7. Auffälligkeiten

### 7.1 Dokumentierte NotSupported-Fälle ohne Code

`docs/engine/e1a-employees.md` führt `civil_servant`, `remarried_in_year` (durch E3c ersetzt), `eu_spouse_or_unlimited_by_application`
und `support_paid` als Eingaben, die NotSupported auslösen sollen. Im Code gibt es nur die Prüfung von
`civil_servant` (`provisions.py`). `remarried_in_year`, `eu_spouse_or_unlimited_by_application` (§ 46 Abs. 2
Nr. 6, 7) und `support_paid` (§ 33a Abs. 1) kommen nirgends vor: Der Fall wird still ignoriert und die Rechnung
liefert eine falsche Zahl statt NotSupported. Das widerspricht dem Grundsatz „never yields a wrong number“.

### 7.2 Startprüfung (Precheck) deckt nicht alles ab

Zehn Fragen in `catalogue/de/base.yaml` (Stand vor E3d; seit E3h ersetzt `foreign_special` die Auslandsfrage; seit E3d entfällt `civil_servant`, `other_pension` heißt `retirement_payout_special`): Vermietung, Ausland, Beamte, Teileinkünfte, Thesaurierung,
Kapitalerträge zum Tarif, Freibetragsübertragung, gemischte Kirchensteuer, andere Rentenarten, getrennte
Veranlagung. Es fragt nicht nach: Abfindungen/§ 34, Unterhalt § 33a, Riester-Beiträge, Versorgungsbezüge als
Rente (teils unter `other_pension`), Witwensplitting, energetische Maßnahmen (§ 35c), Berufsausbildungskosten,
doppelte Haushaltsführung, Sparzulage. Wer eine dieser Angaben hat, bekommt ein Ergebnis ohne Hinweis.

### 7.3 Steuerliche Werte 2025

Alle Einträge in `regeln/2025/` sind an der Quelle geprüft bis auf dreizehn: `church_tax_rates` und acht Landesregeln
`rules_*`, `move_abroad_rule` und `move_abroad_months` in `church-tax.yaml`, der Basiszins des Vorjahres
(`capital.advance_lump_sum_base_rate_previous_year`) und `provisions.health_sick_pay_reduction_rounding`. Maßgeblich ist
das Feld `checked` in den Dateien; Gründe stehen in `regeln/QUELLE.md`, Abschnitt „Unchecked parameters“.

## 8. Mehrjahresunterstützung

| Jahr | Dateien in `regeln/<jahr>/` | Stand |
|---|---|---|
| 2021, 2022 | nur `tarif-est.yaml` | Nur Tarif und Soli (laut `QUELLE.md` gegen das BMF-Orakel bestätigt, Amtstext teils nicht gelesen). Es fehlen alle zwölf übrigen Themendateien: Werbungskosten, Kinder, Vorsorge, Belastungen, Kapital, Renten, Verlust, Ermäßigungen, Sonderausgaben, Kirchensteuer, Einkommen, sonstige Einkünfte. Ein Fall dieser Jahre scheitert mit `RegelJahrFehlt`. |
| 2023 | 23 Dateien (alle Themen) | Rechenbereit und in der App wählbar (E3i-2), Vordruckzeilen 2023 im Register. Geprüfte Werte in der Fassung für 2023 gelesen, rückwirkende Änderungen des Wachstumschancengesetzes eingeschlossen; ungeprüft und abgelehnt wie 2024. Die Energiepreispauschale für Rentner wird gefragt, wenn sie erst 2023 kam. |
| 2024 | 23 Dateien (alle Themen) | Rechenbereit und in der App wählbar (E3i-2, `docs/engine/e3i-years.md`), Vordruckzeilen 2024 im Register. Geprüfte Werte in der Fassung für 2024 gelesen; ungeprüft sind 13 Einträge der Kirchensteuer, `foreign.states_with_rent_credited` und `provisions.health_sick_pay_reduction_rounding`. Abgelehnt: konfessionsverschiedene Paare in Ländern ohne gelesenen Beschluss für 2024. |
| 2025 | 23 Dateien (alle Themen) | Rechenbereit und in der App wählbar (E3i), Prüfstand in 7.3. Knoten verzweigen nicht nach Jahr; Formunterschiede stehen in den Regeln (z. B. Pendlerstaffel). |
| 2026 | 25 Dateien | Geprüft gegen den Gesetzestext (Stand 01.01.2027, mit dem Jahressteuergesetz 2026). |

Für mehrere Jahre fehlt außerdem:

- **Fragenkatalog 2021 und 2022.** 2023 bis 2026 sind da (E3i, `docs/app/e3i-years.md`): eine Basis und je Jahr nur die
  Unterschiede. Für ein weiteres Jahr fehlen die Regeldateien und seine Unterschiede.
- **Jahresabhängige Knotenlogik** (Verweis auf `docs/engine/e1b-business-and-calibration.md`, 2025-Staffel) ist
  nur durch Tabellen in den Regeln gelöst; neue Formänderungen (z. B. Wegfall der Staffel) brauchen einen
  Mechanismus für Formwechsel zwischen Jahren.
- **Formularfeldregister** (E2c): da für 2023 bis 2025, für 2026 erst die Anlage EÜR mit AVEÜR und SZ. Die übrigen Vordrucke fehlen noch.
- **Fest eingebaute Annahmen 2026** in den Texten der App (z. B. „Hattest du 2026 Einnahmen…“) müssen
  jahresabhängig werden.
- Eine Antragsveranlagung 2025 ist laut Anleitung bis 31.12.2029 möglich; 2024 bis 02.01.2029 (31.12.2028 ist ein Sonntag), 2023 bis 31.12.2027. Das ist die Begründung für E3i, nicht für 2021 an einer eigenen Quelle geprüft.

## 9. Lücken nach Häufigkeit und Aufwand

Häufigkeit: **hoch** = betrifft einen großen Teil der Steuerpflichtigen, **mittel** = einige Prozent, **niedrig** =
Randfall. Aufwand: S = Tage (Parameter und ein Knoten), M = Wochen (mehrere Knoten, neue Frage-Abschnitte), L =
Monate (neue Einkunftsart oder Vordruck).

Belegte Größenordnung (Destatis, Einkommensteuerstatistik 2022, Milliarden Euro Einkünfte, Berechnungsschema,
<https://www.destatis.de/DE/Themen/Staat/Steuern/Lohnsteuer-Einkommensteuer/Tabellen/berechnungsschema.html>):
nichtselbständige Arbeit 1.593,7; sonstige Einkünfte (v. a. Renten) 151,1; Gewerbebetrieb 196,6; selbständige
Arbeit 100,7; Vermietung und Verpachtung 44,4; Land- und Forstwirtschaft 13,5; Kapitalvermögen (nur veranlagte,
ohne Abgeltungsteuer) 7,0. Für 2020: 42,7 Millionen Steuerpflichtige, 9,9 Millionen mit Lohnersatzleistungen
(Pressemitteilung 239/2024). Fallzahlen je Einkunftsart konnten nicht gelesen werden; die Spalte „Häufigkeit“ ist
daher eine Einschätzung auf Basis dieser Beträge und der Anleitung.

| Nr. | Lücke | Häufigkeit | Aufwand | Begründung |
|---|---|---|---|---|
| G-1 | Werbungskosten strukturiert: Arbeitsmittel/GWG, Arbeitszimmer, Fortbildung, Reisekosten, Verpflegungspauschalen, Gewerkschaft, Bewerbung | hoch | M | Erledigt in E3b-1 (`docs/engine/e3b-work-expenses.md`); Umzugskosten in E3j, Auslandsreisen in E3h. |
| G-2 | Vermietung und Verpachtung: Anlage V, V-FeWo, V-Sonstige mit AfA, Erhaltungsaufwand, Schuldzinsen | hoch (Einkünfte 44,4 Mrd. €) | L | Mit E3f weitgehend gedeckt (Abschnitt 3.6). |
| G-3 | Rentner: Besteuerung aller Rentenarten (Zeitrente, Betriebsrente, Riester-Auszahlung, Zulagen), Pflichtveranlagung, EZVA | hoch (Sonstige 151,1 Mrd. €) | M | Erledigt in E3d bis auf Kapitalauszahlungen und EZVA (NotSupported oder Startprüfung). |
| G-4 | Riester: Anlage AV (§ 10a Günstigerprüfung, Kinderzulage) | mittel | M | Erledigt in E3d (`docs/engine/e3d-pensions.md`). |
| G-5 | § 34 Fünftelregelung (Abfindungen, mehrjährige Vergütungen) | mittel | M | Erledigt in E3e; offen: Veräußerungsgewinne (§ 34 Abs. 3), Renten-/Versorgungsnachzahlungen. |
| G-6 | Familienstand: Witwensplitting/Gnadensplitting, Heirat und Trennung im Jahr, Einzelveranlagung § 26a (Aufteilung), Kinderfreibetrag-Übertragung, Pflege-/Stiefkinder | mittel | M | Jeweils Randfälle, zusammen viele Haushalte. Witwensplitting ist ein reiner Tarifeintrag (S). |
| G-7 | Anlage Unterhalt (§ 33a Abs. 1), Hinterbliebenen-Pauschbetrag, Berufsausbildung eigene, Versorgungsleistungen, Versorgungsausgleich, Stiftungsspenden | mittel | S–M | Erledigt in E3b-2, E3j (Stiftungsspenden) und E3h (Unterhalt ins Ausland), siehe `docs/engine/e3b-deductions.md` und `e3j-small-gaps.md`. |
| G-8 | Beamte und Versorgungsbezüge (Versorgungsfreibetrag, gekürzte Vorsorgepauschale, Beamtenpension, Beihilfe) | mittel | M | Erledigt in E3d (Beamtenkürzung, Versorgungsfreibetrag, Beihilfe-Höchstbetrag). |
| G-9 | Gewerbe/Selbständige: EÜR/Bilanz-Gewinnermittlung, § 7g, Umsatzsteuer, Veräußerungsgewinn § 16/34, § 34a, Teileinkünfte | mittel (Einkünfte 297 Mrd. €) | L | E3g: EÜR, § 7g und §§ 16/34 gerechnet (`docs/engine/e3g-business.md`). E3k: Firmenwagen, Pauschalen, § 4 Abs. 4a, Gebäude-AfA, Einlagen (`docs/engine/e3k-business-leftovers.md`). Offen: Bilanz, § 34a, §§ 6b/6c. |
| G-10 | Auslandsbezug: Anlage AUS, § 34c, N-AUS, Grenzgänger, WA-ESt, ESt 1 C, ausländische Kapitalerträge | mittel | L | Erledigt in E3h (`docs/engine/e3h-foreign.md`) bis auf ATE (abgelehnt); Grenzgänger und ESt 1 C in E3r. |
| G-11 | Kapital: § 32d Abs. 2 Optionen, KAP-BET, KAP-INV-Ermittlung, Altanteile, Teileinkünfte, ausländische Quellensteuer | mittel | M | E3e erledigt § 32d Abs. 2 Nr. 1 und 3, Vorabpauschale, Teileinkünfte, Quellensteuer; E3j KAP-BET, Lebensversicherungen (§ 32d Abs. 2 Nr. 2) und bestandsgeschützte Fondsanteile; offen: Veräußerungsgewinn aus Anschaffungskosten, verdeckte Gewinnausschüttung (Startprüfung `capital_special`). |
| G-12 | § 35c Energetische Maßnahmen | mittel | S–M | Erledigt in E3b-2 und E3j (Miteigentum nach Anteil, Energieberater im Jahreshöchstbetrag; Eigentümerwechsel im Dreijahreszeitraum NotSupported). |
| G-13 | Mobilitätsprämie, Sparzulage (VL), Übungsleiter/Ehrenamt, Aktivrente | niedrig bis mittel | S | Übungsleiter/Ehrenamt mit E3g gerechnet (außer Arbeitslohn); Mobilitätsprämie, Sparzulage und Aktivrente mit E3j (`docs/engine/e3j-small-gaps.md`). |
| G-14 | Kirchensteuer: gemischte Konfessionen, Halbteilung, Kappung, Religionswechsel, Bundesländerwechsel | niedrig | M | E3j: gerechnet, wo Landesrecht belegt ist; offen: ein Mitglied in HE, RP, SL, HB, katholisch in ST, TH, MV, HH, SH, Niedersachsen 2026. |
| G-15 | Land- und Forstwirtschaft (Anlage L, § 32c, 34b), Zinsschranke, Forschungszulage, § 10e/f FW, § 35b, § 10g | niedrig | L | Randgruppen. E3l deckt den Kern ab; die Forschungszulage hat ein eigenes Verfahren und ändert die Steuererklärung nicht. Offen: § 32c für 2025, Zinsschranke. |

## 10. Vorgeschlagene Stufen

Stufen nach Nutzen je Fall und Abhängigkeiten; Aufwand grob, in Klammern die Lücken.

- **E3a, Sicherheitsnetz (S).** Zuerst die stillen Lücken schließen (7.1, 7.2): Prüfungen für `remarried_in_year`,
  `eu_spouse_or_unlimited_by_application`, `support_paid`; Startprüfung um fehlende Fälle erweitern (G-5, G-7, G-12,
  G-13 u. a.). Keine neue Steuerlogik, aber das System hört auf, falsche Zahlen zu liefern.
- **E3b, Arbeitnehmer-Werbungskosten und Kleinposten (M).** G-1, G-13, Sonderausgaben und Belastungen ohne
  Wechselwirkung: Berufsausbildung, Unterhalt, Hinterbliebenen-Pauschbetrag, Versorgungsleistungen, Spenden in
  Stiftungen, § 35c (G-7, G-12). Katalog und Knoten je Block.
- **E3c, Familie und Tarif (M).** G-6: Witwensplitting, Familienstandsdaten, § 26a-Aufteilung, Freibetragsübertragung,
  Pflege-/Stiefkinder, behindertes Kind über 25, Kinderbetreuung im Jahr des 14. Geburtstags.
- **E3d, Rente und Altersvorsorge (M). Erledigt** (`docs/engine/e3d-pensions.md`). G-3, G-4, G-8: alle Rentenarten,
  Versorgungsbezüge, Beamte, Anlage AV. Offen: Pflichtveranlagung der Rentner, EZVA.
- **E3e, Entschädigungen und Kapital (M). Erledigt** (`docs/engine/e3e-extraordinary-and-capital.md`). G-5, G-11
  bis auf § 34 Abs. 3 (KAP-BET und Altanteile: E3j).
- **E3f, Vermietung und Verpachtung (L).** G-2: Anlage V, V-FeWo, V-Sonstige mit AfA, Erhaltungsaufwand, Verteilung,
  Gemeinschaften, Photovoltaik.
- **E3g, Gewinneinkünfte (L).** G-9, G-15: EÜR-Ermittlung, § 7g, Veräußerungsgewinn, § 34a, Anlage L.
- **E3h, Ausland (L). Erledigt** (`docs/engine/e3h-foreign.md`). G-10: AUS, § 34c, N-AUS, WA-ESt, Ländergruppen,
  Auslandspauschalen. Offen: ATE.
- **E3i, Mehrjahr (M, parallel).** Regeln 2021–2024 (alle Themendateien), Fragenkatalog 2025, Formfeldregister je
  Jahr, jahresunabhängige Texte (Abschnitt 8). Nötig, sobald Nachholfälle angeboten werden.
- **E3j, kleinere Lücken für Privatpersonen (M). Erledigt** (`docs/engine/e3j-small-gaps.md`): G-14, G-13, Umzug,
  KAP-BET, Altanteile, Versicherungen, Stiftungsspenden, Miteigentum § 35c.

## 11. Quellen

Vordrucke 2025 (gelesen am 22.12.2026, Kopien der amtlichen Druckfassung mit Druckvermerk):

- Sammeldatei aller Vordrucke 2025: <https://www.buhl.de/steuer/wp-content/uploads/sites/31/2026/06/alle-formulare-2025.pdf>
- Vordrucke 2024, einzelne Dateien mit Druckvermerk: <https://www.smartsteuer.de/online/steuerformulare-2023-2022-2021-2020/>
- BMF-Schreiben zur Anlage EÜR 2024 (Abdruck): <https://www.ihk-muenchen.de/ihk/documents/Recht-Steuern/Steuerrecht/BMF-Schreiben-2024.pdf>
- BMF-Schreiben vom 18.09.2025, Anlage 13a (GZ IV D 4 - S 2149/00010/012/054):
  <https://www.steuerschroeder.de/blog/wp-content/uploads/2025/09/2025-09-18-standardisierte-gewinnermittlung.pdf>

Amtliche Quellen (gelesen):

- Hauptvordruck ESt 1 A 2025, Stand September 2025 (`2025ESt1A011NET`), Anleitung zur Einkommensteuererklärung 2025:
  <https://www.finanzamt-rente-im-ausland.de/export/sites/fmria/de/.galleries/formulare/Formulare-2025-Einkommensteuer/ESt-1_A_2025-RiA-komplett.pdf>
  und <https://www.finanzamt-rente-im-ausland.de/export/sites/fmria/de/.galleries/formulare/Formulare-2025-Einkommensteuer/ESt_1_A_2025_Anleitung.pdf>
- ELSTER-Hilfe, Anleitung zur Einkommensteuererklärung 2025 (alle Anlagen, Zeilenbereiche):
  <https://www.elster.de/eportal/helpGlobal?themaGlobal=help_est_ufa_10_2025>
- BMF-Schreiben vom 29.08.2025, Anlage EÜR 2025 (GZ IV C 6 - S 2142/00023/010/001):
  <https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Einkommensteuer/2025-08-29-anlage-EUER-2025.pdf?__blob=publicationFile&v=3>
- Anlage EÜR 2026 (gelesen am 01.01.2027):
  <https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Einkommensteuer/2026-09-01-anlage-EUER-2026.pdf?__blob=publicationFile&v=4>
- EZVA 2025 (nur Fundstelle, nicht gelesen):
  <https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Weitere_Steuerthemen/Altersvorsorge/2025-10-17-vordruck-ezva.pdf?__blob=publicationFile&v=2>
- Formular-Management-System (liefert nur die Suchmaske): <https://www.formulare-bfinv.de/>

Weitere Quellen:

- Haufe, Änderungen in den Vordrucken der Überschusseinkünfte 2025 (siehe Abschnitt 6).
- Destatis, Einkommensteuerstatistik, Berechnungsschema 2021/2022:
  <https://www.destatis.de/DE/Themen/Staat/Steuern/Lohnsteuer-Einkommensteuer/Tabellen/berechnungsschema.html>
- Destatis, Pressemitteilung 239/2024 (VZ 2020):
  <https://www.destatis.de/DE/Presse/Pressemitteilungen/2024/06/PD24_239_73111.html>
- GENESIS 73111-0005 (Steuerpflichtige je Einkunftsart, nicht ausgewertet): <https://genesis.destatis.de/datenbank/online/statistic/731*/table/73111-0005>

Code (Stand `8bc1e99`): `pakete/steuerkern/src/steuerkern/nodes/*.py`, `docs/engine/e1a-employees.md`,
`docs/engine/e1b-business-and-calibration.md`, `docs/engine/e1c-carryforwards.md`,
`pakete/app/src/opensteuer_app/catalogue/base.yaml` und `catalogue/de/base.yaml`, `regeln/QUELLE.md`.
