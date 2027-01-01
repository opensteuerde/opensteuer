# opensteuer

Ein kostenloses Programm für die deutsche Steuererklärung. Es läuft in deinem Browser oder auf deinem eigenen Computer.

**[Gleich loslegen: app.opensteuer.de](https://app.opensteuer.de)**, ohne Konto. Deine Angaben bleiben in deinem Browser.

[English](README.md) · [Installieren](#installieren) · [Welche Fälle gehen](docs/ABDECKUNG.md) · [Mitmachen](CONTRIBUTING.md)

![Vier Bildschirme: ankreuzen, was zutrifft, der Lohnzettel vom Foto gelesen, der Arbeitsweg, die Erstattung](docs/images/overview.png)

Die meisten Steuererklärungen sind eigentlich nicht schwer. Man muss nur wissen, was in welches Feld gehört, und das steht
nirgends so, dass man es versteht. opensteuer fragt deshalb nach Dingen, die du beantworten kannst: Wie weit ist es zur
Arbeit? Wen hast du für Reparaturen bezahlt? Aus den Antworten rechnet es deine Steuer aus und zeigt dir am Ende, was du bei
Mein ELSTER in welche Zeile einträgst.

> **opensteuer ist noch eine Testversion.** Bisher hat niemand von außen die Berechnung geprüft. Vergleiche das Ergebnis mit
> dem, was Mein ELSTER vor dem Abschicken ausrechnet. Eine Steuerberatung ersetzt das Programm nicht.

## Was schon geht

Du kannst Erklärungen für die Jahre 2023 bis 2026 machen. Lohn, Kinder, Rente, Miete, Aktien und Krypto gehen, ebenso
Selbstständigkeit mit Einnahmen-Überschuss-Rechnung und viele Fälle mit Ausland. Die genaue Liste steht in
[docs/ABDECKUNG.md](docs/ABDECKUNG.md), auch mit dem, was noch fehlt. Wenn das Programm einen Fall nicht rechnen kann, sagt es
das und zeigt kein Ergebnis an.

Die Lohnsteuerbescheinigung kannst du fotografieren oder als PDF hochladen, die Steuerbescheinigung der Bank auch. Zu jedem
Betrag kannst du dir ansehen, aus welchen Angaben er kommt und wo die Regel im Gesetz steht. Im nächsten Jahr übernimmst du,
was sich nicht geändert hat.

Wenn du magst, beantwortet eine KI deine Fragen. Sie ist am Anfang ausgeschaltet. Du entscheidest, ob sie auf deinem Gerät
läuft oder ob du einen Schlüssel von OpenAI, Anthropic oder IONOS einträgst.

Abschicken kann opensteuer die Erklärung noch nicht. Das machst du mit deinem ELSTER-Zugang.

## Installieren

Dafür brauchst du [Docker Desktop](https://www.docker.com/products/docker-desktop/).

1. Lade dieses Repository herunter („Code“, dann „Download ZIP“) und entpacke es.
2. Öffne in dem Ordner ein Terminal und gib `docker compose up -d` ein.
3. Öffne <http://localhost:8000> im Browser und leg ein Passwort fest.

Wie du deine Daten sicherst, das Programm aktualisierst und es am Handy öffnest, steht in
[docs/app/e5c-home-install.md](docs/app/e5c-home-install.md) (englisch).

## Was mit deinen Daten passiert

Deine Angaben liegen in einer Datei auf deinem Computer. Wir bekommen sie nicht, und wir messen auch nicht, wie du das Programm
benutzt. Ins Internet geht es nur, wenn du etwas anstößt, das ohne nicht geht, zum Beispiel den Arbeitsweg ausrechnen lässt.
Welche Daten dann wohin gehen, steht in [docs/PRIVACY.md](docs/PRIVACY.md) (englisch).

Weil es keine Kopie bei uns gibt, musst du selbst sichern. Dafür ist „Als Datei sichern“ da.

## Mithelfen

Am meisten hilft es, wenn du deine letzte Erklärung noch einmal in opensteuer eingibst und mit dem Bescheid vergleichst.
Kommt etwas anderes heraus oder verstehst du eine Frage nicht, schreib ein Issue, gern auf Deutsch. **Bitte immer mit
ausgedachten Zahlen, nie mit deinen echten Daten.** Wer programmieren will, findet alles in [CONTRIBUTING.md](CONTRIBUTING.md).

## Lizenz

Programm und Rechenkern: [AGPL-3.0-or-later](LICENSES/AGPL-3.0-or-later.txt) mit [Zusatzerlaubnis für ERiC](ERIC-AUSNAHME.md).
Regeldaten: CC0-1.0. Tipps: CC-BY-SA-4.0. Fremdes Material: [THIRD_PARTY.md](THIRD_PARTY.md).

Hinter opensteuer steht QAD Soft. Mit ELSTER oder den Finanzämtern hat das Projekt nichts zu tun.
