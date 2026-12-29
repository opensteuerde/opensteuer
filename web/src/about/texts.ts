export const a = {
  title: 'Über opensteuer',
  lead: 'Freie Software für deine Steuererklärung.',
  version: (version: string) => `Version ${version}`,
  points: [
    ['check', 'Kostenlos und ohne Werbung.'],
    ['device', 'Deine Daten bleiben bei dir.'],
    ['find', 'Jeder kann nachsehen, wie gerechnet wird.'],
  ] as const,
  source: 'Quellcode ansehen',
  licence: 'Lizenz',
  licenceText: 'Du darfst das Programm nutzen, verändern und weitergeben. Gibst du es verändert weiter, bleibt es offen (AGPL-3.0-or-later).',
  others: 'Bausteine von anderen',
  othersText: 'Diese freien Programme stecken in der Oberfläche.',
  show: 'Lizenztexte zeigen',
  loading: 'Wird geladen …',
  failed: 'Die Lizenztexte sind in dieser Fassung nicht dabei.',
};
