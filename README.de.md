# opensteuer

**Deine Steuererklärung, eine Frage nach der anderen. Kostenlos, quelloffen, und deine Daten bleiben bei dir.**

[English](README.md) · [Installieren](#installieren) · [Welche Fälle gehen](docs/ABDECKUNG.md) · [Mitmachen](CONTRIBUTING.md)

![Vier Bildschirme: ankreuzen, was zutrifft, der Lohnzettel vom Foto gelesen, der Arbeitsweg, die Erstattung](docs/images/overview.png)

opensteuer fragt in einfachem Deutsch und rechnet mit, während du antwortest. Du siehst bei jedem Betrag, woher er kommt.
Am Ende hast du alle Zeilen der Formulare, zum Übertragen in Mein ELSTER oder für Papier.

> **Noch nicht fertig.** Das ist eine Testversion. Sie kann Fehler enthalten, ersetzt keine Steuerberatung und ist noch
> von niemandem unabhängig geprüft. Prüfe jeden Wert, bevor du abgibst.

## Was es kann

- **Steuerjahre 2023 bis 2026**: Angestellte, Familien, Renten, Kapitalerträge, Miete, Gewerbe, Krypto, Ausland
- **Zeigt den Rechenweg**: jeder Betrag mit seinen Angaben und dem Paragrafen
- **Rät nie**: Geht ein Fall nicht, sagt das Programm es und nennt keinen Betrag
- **Liest Papiere**: Lohnzettel und Steuerbescheinigung der Bank als PDF oder Foto, Kalender, Krypto-Exporte
- **Findet Abzüge**: über 100 Tipps mit Bedingung und Quelle
- **Nächstes Jahr geht es schneller**: Was gleich bleibt, übernimmst du
- **Auf Wunsch mit KI**: auf deinem Gerät, deinem Server oder mit deinem eigenen Schlüssel. Am Anfang ist sie aus

Was es nicht macht: etwas ans Finanzamt schicken. Du gibst mit deinem eigenen ELSTER-Zugang ab, oder auf Papier, wenn du darfst.

## Installieren

Du brauchst [Docker Desktop](https://www.docker.com/products/docker-desktop/).

1. Dieses Repository herunterladen („Code“, „Download ZIP“) und entpacken.
2. Im Ordner ein Terminal öffnen und `docker compose up -d` eingeben.
3. <http://localhost:8000> öffnen und ein Passwort festlegen.

Sichern, aktualisieren und auf mehreren Geräten nutzen: [docs/app/e5c-home-install.md](docs/app/e5c-home-install.md) (englisch).

## Deine Daten

- Alles liegt in einer Datei auf deinem Computer, oder im Browser oder in der App. Es gibt kein Konto und keine Auswertung.
- Ins Internet geht das Programm nur, wenn du es willst: für den Arbeitsweg, neue Steuerregeln oder eine KI, die du einrichtest.
- Sichern musst du selbst: „Fall als Datei speichern“.

Was wann dein Gerät verlässt: [docs/PRIVACY.md](docs/PRIVACY.md) (englisch).

## Mitmachen

Du musst nicht programmieren können. Ein falscher Betrag, eine unklare Frage oder ein fehlender Fall helfen genauso:
[CONTRIBUTING.md](CONTRIBUTING.md). Schreib gern auf Deutsch. **Bitte nie echte Steuerdaten posten.**

## Lizenz

Programm und Rechenkern: [AGPL-3.0-or-later](LICENSES/AGPL-3.0-or-later.txt) mit [Zusatzerlaubnis für ERiC](ERIC-AUSNAHME.md).
Regeldaten: CC0-1.0. Tipps: CC-BY-SA-4.0. Fremdes Material: [THIRD_PARTY.md](THIRD_PARTY.md).

opensteuer ist ein Projekt von QAD Soft und hat nichts mit ELSTER oder der Finanzverwaltung zu tun.
