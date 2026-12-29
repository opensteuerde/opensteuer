# Schema des Tippkatalogs

Jede Datei `tipps/<bereich>.yaml` enthält eine Liste `tipps:`. Ein Tipp ist eine Regel, die der
Optimierer später gegen die Daten eines Falls prüft. Deshalb trennt das Schema die Bedingung für Menschen
(`wann`) von einer Skizze für die Maschine (`erkennung`).

```yaml
tipps:
  - id: wk-entfernungspauschale          # eindeutig, kebab-case, Präfix je Bereich
    titel: "Fahrten zur Arbeit absetzen (Entfernungspauschale)"
    bereich: werbungskosten              # siehe Liste unten
    vordruck: [N]                        # Anlage(n): Hauptvordruck, N, S, G, EÜR, KAP, SO, R, V, Kind, Vorsorgeaufwand, AV, Haushaltsnahe, AgB, Unterhalt, ...
    zielgruppe: [arbeitnehmer]           # arbeitnehmer, selbststaendige, rentner, eltern, studierende, vermieter, anleger, alle, paare
    laientext: >                         # 1–3 Sätze, ohne Fachbegriffe, Du-Form
      Für jeden Arbeitstag, an dem du zur Arbeit fährst, zählt die einfache Strecke ...
    wann: >                              # Bedingung in Worten
      An Tagen mit Fahrt zur ersten Tätigkeitsstätte; unabhängig vom Verkehrsmittel.
    wirkung: >                           # was es bringt, mit Zahl und Jahr
      0,38 € je Entfernungskilometer ab dem ersten km (ab VZ 2026); Höchstbetrag 4.500 € außer bei Auto.
    werte:                               # harte Zahlen je Veranlagungsjahr (Strings, Dezimalpunkt)
      - {jahr: 2025, name: satz_bis_20km, wert: "0.30", einheit: EUR/km}
      - {jahr: 2026, name: satz, wert: "0.38", einheit: EUR/km}
    belege: ["Arbeitstage-Aufstellung", "ggf. Jobticket-Bescheinigung"]
    erkennung:                           # woraus der Assistent erkennt, dass der Tipp passt
      daten: ["lohnsteuerbescheinigung", "frage:arbeitsweg_km", "kontor:fahrten"]
      skizze: "anlage_n.arbeitstage > 0 and arbeitsweg_km > 0"
    fallen: ["Nur einfache Strecke", "Steuerfreie Jobticket-Zuschüsse mindern die Pauschale"]
    rechtsgrundlage: "§ 9 Abs. 1 Satz 3 Nr. 4, Abs. 2 EStG"
    quellen:
      - {titel: "…", url: "https://…", herausgeber: "Finanztip", abgerufen: "2026-12-16"}
    gueltig_ab: 2004                     # Veranlagungsjahr, optional
    gueltig_bis: null
    prioritaet: hoch                     # hoch (betrifft viele, viel Geld) | mittel | niedrig
    status: ungeprueft                   # ungeprueft | gegen_gesetz_geprueft
```

## Bereiche und ID-Präfixe

| Bereich | Präfix |
|---|---|
| werbungskosten (Arbeitnehmer, Anlage N) | `wk-` |
| arbeitnehmer-sonstiges (Lohnsteuer, Steuerklasse, Freibetrag, Abfindung, Progressionsvorbehalt) | `an-` |
| sonderausgaben (Kirchensteuer, Spenden, Ausbildung, Unterhalt Ex-Partner, Schulgeld) | `sa-` |
| vorsorge (Kranken-/Pflege-/Renten-/Rürup-/Riester-/Haftpflicht) | `vs-` |
| haushaltsnahe (§ 35a: Dienstleistungen, Handwerker, Minijob) | `hh-` |
| belastungen (außergewöhnliche Belastungen, Pauschbeträge Behinderung/Pflege, Unterhalt) | `ab-` |
| familie (Kinder, Kinderbetreuung, Alleinerziehende, Zusammenveranlagung, Splitting) | `fa-` |
| kapital (KAP, Günstigerprüfung, Verluste, Freistellungsauftrag, Krypto/private Veräußerung § 23) | `ka-` |
| selbststaendige (EÜR, IAB, GWG, Arbeitszimmer, Kfz, Gewerbesteuer-Anrechnung) | `se-` |
| vermietung (Anlage V) | `vm-` |
| rente (Anlage R, Aktivrente, Altersentlastungsbetrag) | `re-` |
| sonstige-einkuenfte (Anlage SO, Ehrenamt, Übungsleiter, Unterhalt-Empfang) | `so-` |
| verfahren (Fristen, Antragsveranlagung, Einspruch, Vorläufigkeit, Vorauszahlungen, Belegabruf) | `vf-` |
