export const a = {
  title: 'Über opensteuer',
  lead: 'opensteuer kommt von QAD Soft, das ist Dennis Bölling. Das Programm ist kostenlos, und der Quellcode ist offen.',
  version: (version: string) => `Version ${version}`,
  points: [
    ['device', 'Deine Angaben liegen nur auf deinem Gerät.'],
    ['find', 'Zu jedem Betrag kannst du dir den Rechenweg ansehen.'],
    ['alert', 'Es kann trotzdem Fehler enthalten. Prüfe alles, bevor du abgibst.'],
  ] as const,
  source: 'Quellcode ansehen',
  licence: 'Lizenz',
  licenceText: 'Du darfst das Programm benutzen, verändern und weitergeben. Wenn du eine veränderte Fassung weitergibst oder für andere betreibst, musst du auch deren Quellcode offenlegen (AGPL-3.0-or-later).',
  others: 'Bausteine von anderen',
  othersText: 'In der Oberfläche stecken auch freie Programme von anderen.',
  show: 'Lizenztexte zeigen',
  loading: 'Wird geladen …',
  failed: 'Die Lizenztexte sind in dieser Fassung nicht dabei.',
};
