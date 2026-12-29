/** Words of the pages about the company car. */
export const ct = {
  days: {
    weekdays: ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'],
    short: ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'],
    shortMonths: ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'],
    usual: 'An welchen Wochentagen meistens?',
    usualHint: 'Das füllt den Kalender ohne Feiertage. Tipp danach Urlaub, Krankheit und Homeoffice weg.',
    month: 'Monat',
    unit: (n: number) => (n === 1 ? 'Tag' : 'Tage'),
    holiday: 'Feiertag',
    total: (n: number) => (n === 1 ? '1 Tag im Jahr' : `${n} Tage im Jahr`),
    none: 'An keinem Tag',
    calendar: 'Aus einer Kalenderdatei lesen wir, wann du im Betrieb warst. Du prüfst die Tage, bevor sie gelten.',
  },
  result: {
    busy: 'Wird gerechnet …',
    failed: 'Das Rechnen hat nicht geklappt. Deine Antworten bleiben stehen.',
    open: 'Wähl deine Tage, dann siehst du hier, was es bringt.',
    openPaid: 'Trag die Beträge ein, dann siehst du hier, was es bringt.',
    saves: 'Das spart dir',
    wage: (amount: string) => `Dein Lohn sinkt um ${amount}.`,
    trips: (n: number, taxed: number) => `Deine Firma hat mit ${taxed} Fahrten gerechnet. Es waren ${n}.`,
    later: 'Wie viel Steuer das spart, siehst du am Ende.',
    noTax: 'Steuern spart das diesmal nicht.',
    nothing: 'Hier ändert sich nichts',
    nothingText: 'Was deine Firma gerechnet hat, ist für dich am günstigsten.',
    commute: 'Den Weg zur Arbeit kannst du trotzdem absetzen.',
    proof: 'Rechnung fürs Finanzamt ansehen',
  },
  tips: {
    unknown: {
      title: 'Frag deine Firma nach den Beträgen',
      text: 'Selten im Büro? Dann zahlst du oft zu viel. Mit der Abrechnung rechnen wir es aus.',
    },
    logbook: {
      title: 'Mit Fahrtenbuch stimmt der Betrag meist',
      text: 'Deine Firma rechnet dann mit deinen echten Fahrten. Wir ändern hier nichts.',
    },
    payslips: {
      title: 'Hol dir die Abrechnungen, es kann sich lohnen',
      text: 'Selten im Büro? Dann zahlst du oft zu viel. Dafür brauchen wir die Beträge deiner Firma.',
    },
    special: {
      title: 'Hier ändern wir nichts',
      text: 'Das rechnen wir nicht. Es bleibt beim Betrag deiner Firma. Eine Steuerberatung kann mehr prüfen.',
    },
    flat_tax: {
      title: 'Hier ändern wir nichts',
      text: 'In Nr. 18 der Lohnsteuerbescheinigung steht ein Betrag. Dann können wir nicht sicher umrechnen.',
    },
  },
  print: {
    title: (year: number) => `Firmenwagen ${year}: geldwerter Vorteil`,
    back: 'Zurück zu deinen Antworten',
    nothing: 'Für diesen Firmenwagen gibt es nichts zu berichtigen.',
    head: { when: 'Zeitraum', private: 'Privatfahrten', commute: (percent: string) => `Arbeitsweg mit ${percent} %`, trips: 'Fahrten', byTrips: (percent: string) => `Arbeitsweg mit ${percent} %`, deducted: 'Vom Arbeitgeber abgezogen', paid: 'Selbst gezahlt', before: 'Versteuert', after: 'Richtig' },
    total: 'Zu viel versteuert',
    days: (n: number) => `Fahrten zur ersten Tätigkeitsstätte (${n})`,
    method: (trip: string, month: string, perMonth: string, most: string) =>
      `Einzelbewertung mit ${trip} % des Listenpreises je Kilometer und Fahrt, für das ganze Jahr und alle Firmenwagen. Umgerechnet aus dem Monatsbetrag mit ${month} %, der ${perMonth} Fahrten entspricht. Es zählen höchstens ${most} Fahrten im Jahr.`,
    paidNote: 'Selbst getragene Kosten mindern den Nutzungswert höchstens bis auf 0 Euro.',
    source: 'Grundlage: § 8 Abs. 2 Satz 2 und 3 EStG, BMF-Schreiben vom 3. März 2022, Randnummern 13 und 52 bis 56.',
    proof: 'Nachweise: Gehaltsabrechnungen aller Monate mit dem Firmenwagen',
    proofPaid: 'Vertrag zum Firmenwagen, Belege der selbst getragenen Kosten und Gesamtkilometer des Jahres',
  },
};
