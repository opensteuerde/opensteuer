// What stays and what may leave, in the words of each edition. Every sentence has to be true of the program as it is:
// docs/PRIVACY.md is the list behind it. Nothing here may sound like encryption, because the data on the device has none.

import type { IconName } from '../ui';

export type EditionName = 'browser' | 'app' | 'server';

export interface Exit {
  icon: IconName;
  /** What a person does that sends something. */
  when: string;
  what: string;
  to: string;
}

const exits = {
  map: (to: string): Exit => ({
    icon: 'find',
    when: 'Du tippst beim Arbeitsweg auf „Ausrechnen“',
    what: 'Deine Adresse und die deiner Arbeit',
    to,
  }),
  model: {
    icon: 'help',
    when: 'Du trägst für Batzi einen KI-Anbieter ein',
    what: 'Deine Frage. Deine Angaben erst nach einem Ja, ohne Namen, Adressen und Nummern',
    to: 'Der Anbieter, den du wählst',
  },
  included: (operator: string): Exit => ({
    icon: 'help',
    when: 'Du schaltest die KI für Tester ein',
    what: 'Dasselbe wie bei einem eigenen Anbieter, beim Sprechen auch der Ton',
    to: operator,
  }),
  speech: {
    icon: 'speak',
    when: 'Du sprichst über einen Dienst, der nicht auf dem Gerät läuft',
    what: 'Der Ton und der Text zum Vorlesen',
    to: 'Der Dienst oder der Hersteller deines Browsers. Das steht vorher da',
  },
  assistant: {
    icon: 'people',
    when: 'Du verbindest deinen eigenen KI-Assistenten',
    what: 'Alles, was er liest, auch Namen und Beträge',
    to: 'Der Hersteller dieses Assistenten',
  },
} satisfies Record<string, Exit | ((to: string) => Exit)>;

const OSM = 'Kartendienste von OpenStreetMap';

export const pt = {
  title: 'Wo deine Daten bleiben',
  lead: 'Rechnen, Belege lesen und speichern geht ohne uns. Nach draußen geht nur, was du selbst einschaltest.',
  map: {
    stays: { browser: 'Bleibt in diesem Browser', app: 'Bleibt auf diesem Gerät', server: 'Bleibt auf dem Computer mit opensteuer' },
    items: [
      ['people', 'Namen, Geburtstage und Adressen'],
      ['entries', 'Alle Beträge und Antworten'],
      ['overview', 'Die ganze Rechnung'],
    ] as ReadonlyArray<readonly [IconName, string]>,
    receipts: ['form', 'Belege: wir lesen sie aus und behalten nur die Zahlen'] as readonly [IconName, string],
    leaves: 'Geht nur raus, wenn du es auslöst',
    off: 'Von selbst passiert davon nichts.',
    what: 'Was',
    to: 'An wen',
  },
  exits: (edition: EditionName, operator: string | undefined): Exit[] => [
    exits.map(edition === 'server' ? `${OSM} oder der Dienst, den dein Server nutzt` : OSM),
    exits.model,
    ...(operator ? [exits.included(operator)] : []),
    exits.speech,
    ...(edition === 'server' ? [exits.assistant] : []),
  ],
  sensitive: 'Religion, Krankheit, Gewerkschaft und Parteien gibt Batzi nur nach einem zweiten Ja weiter.',
  place: {
    title: 'Wo sie liegen',
    browser: ['Im Speicher dieses Browsers. Löschst du die Browserdaten, sind auch deine Angaben weg.', 'Wir verschlüsseln sie dort nicht. Wer dein entsperrtes Gerät hat, kann sie lesen.'],
    app: ['In den Dateien der App. Sie gehören zum Backup deines Geräts. Löschst du die App, sind sie weg.', 'Wir verschlüsseln sie dort nicht selbst. Wer dein entsperrtes Gerät hat, kann sie lesen.'],
    server: ['In einer Datei auf dem Computer, auf dem opensteuer läuft. Sie ist nicht verschlüsselt.', 'Wer diesen Computer betreut, kann sie lesen.'],
  },
  backup: {
    title: 'Deine Sicherung',
    device: 'Geht das Gerät verloren, kann niemand die Angaben zurückholen. Speichere ab und zu alles in einer Datei. Ein Passwort schützt sie.',
    server: 'Sichere jede Steuererklärung in der Übersicht als Datei. Darin steht alles lesbar, also bewahre sie gut auf.',
    toDevice: 'Zur Sicherung',
    toOverview: 'Zur Übersicht',
  },
  check: {
    title: 'So prüfst du das nach',
    browser: [
      ['find', 'Drück am Computer F12 und öffne „Netzwerk“. Gib etwas ein: Nichts davon geht an eine andere Adresse.'],
      ['device', 'Schalte das Internet aus. Fragen und Rechnung gehen weiter.'],
    ],
    app: [
      ['find', 'iPhone und iPad zeigen im App-Datenschutzbericht, mit welchen Adressen eine App spricht.'],
      ['device', 'Schalte das Internet aus. Fragen und Rechnung gehen weiter.'],
    ],
    server: [
      ['find', 'Drück am Computer F12 und öffne „Netzwerk“. Jede Zeile geht an die Adresse oben im Browser.'],
      ['device', 'Trenn den Computer vom Internet. Fragen und Rechnung gehen weiter.'],
    ],
    source: ['why', 'Der Quellcode ist offen. Jeder kann nachlesen, was das Programm verschickt.'],
    toSource: 'Quellcode ansehen',
  } as Record<EditionName, ReadonlyArray<readonly [IconName, string]>> & { title: string; source: readonly [IconName, string]; toSource: string },
  loads: {
    browser: 'Beim Öffnen lädt dein Browser das Programm von dieser Adresse, wie bei jeder Website. Deine Angaben gehen dabei nicht mit.',
    app: '',
    server: '',
  },
};
