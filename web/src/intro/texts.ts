// The introduction before the first question. What it says about the data has to stay true to docs/PRIVACY.md.

import type { EditionName } from '../privacy/texts';
import type { ThingName } from '../ui';

/** https://www.destatis.de/DE/Themen/Staat/Steuern/Lohnsteuer-Einkommensteuer/im-fokus-steuererklaerung.html, read on 1 January 2027. */
export const REFUNDS = { year: 2022, refunds: 13.2, payments: 1.8, average: '1.240 €' };

export const it = {
  label: 'Kurz erklärt',
  skip: 'Überspringen',
  close: 'Schließen',
  next: 'Weiter',
  back: 'Zurück',
  begin: 'Los geht’s',
  toOverview: 'Zur Übersicht',
  position: (n: number, total: number, title: string) => `${n} von ${total}: ${title}`,
  goTo: (title: string) => `Zu „${title}“`,
  what: {
    title: 'Deine Steuer, Frage für Frage',
    text: 'Du tippst an, was im Jahr vorkam, und trägst ein paar Beträge ein. opensteuer rechnet sofort mit.',
    result: 'Am Ende hast du dein Ergebnis und jede Zeile für ELSTER.',
  },
  worth: {
    title: 'Meistens gibt es Geld zurück',
    figure: REFUNDS.average,
    figureLabel: `im Schnitt für ${REFUNDS.year}`,
    text: `13,2 Millionen Erklärungen brachten Geld zurück. Bei 1,8 Millionen kam eine Nachzahlung.`,
    promise: 'Was bei dir herauskommt, zeigt die Rechnung. Ausrechnen verpflichtet dich zu nichts.',
    source: 'Statistisches Bundesamt, Einkommensteuer 2022',
    picture: 'Von zehn Erklärungen brachten fast neun Geld zurück.',
  },
  free: {
    title: 'Kostenlos, vom ersten Feld bis zum Ergebnis',
    text: 'Die Formulare versteht kaum jemand. Wir finden, dass du dafür nichts bezahlen solltest.',
    open: 'Der Quellcode ist offen. Wer sich auskennt, kann jede Rechnung nachprüfen.',
  },
  data: {
    title: { browser: 'Alles bleibt in diesem Browser', app: 'Alles bleibt auf diesem Gerät', server: 'Alles bleibt auf deinem Computer' } satisfies Record<EditionName, string>,
    text: {
      browser: 'Wir können nichts davon lesen. Raus geht nur, was du selbst einschaltest.',
      app: 'Wir können nichts davon lesen. Raus geht nur, was du selbst einschaltest.',
      server: 'Gemeint ist der, auf dem opensteuer läuft. Raus geht nur, was du selbst einschaltest.',
    } satisfies Record<EditionName, string>,
    backup: 'Eine Kopie haben wir nicht. Speichere darum ab und zu selbst eine Sicherung.',
    account: {
      browser: 'Die ganze Steuererklärung geht ohne Konto. Nur auf anderen Geräten siehst du sie dann nicht.',
      app: 'Die ganze Steuererklärung geht ohne Konto. Nur auf anderen Geräten siehst du sie dann nicht.',
      server: 'Ein Konto bei uns brauchst du nicht.',
    } satisfies Record<EditionName, string>,
    more: 'Genau erklärt',
  },
  ready: {
    title: 'Das legst du dir bereit',
    items: [
      ['certificate', 'Lohnsteuer­bescheinigung', 'Vom Arbeitgeber. Ein Foto oder PDF reicht.'],
      ['receipts', 'Rechnungen', 'Handwerker, Kurse, Dinge für die Arbeit.'],
      ['tin', 'Spenden und Versicherungen', 'Quittungen und die Beträge fürs Jahr.'],
    ] as ReadonlyArray<readonly [ThingName, string, string]>,
    missing: 'Fehlt etwas? Fang ruhig an. Alles wird gespeichert, und du machst später weiter.',
  },
};
