// Texts of the suggestions. Plain language: docs/app/plain-language.md. Amounts come from the kernel, already
// written out; days and fees from the rules of the year.

export const g = {
  title: 'Das könnte zu dir passen',
  notMine: 'Passt nicht',
  notMineFor: (title: string) => `Passt nicht: ${title}`,
  look: 'Ansehen',
  /** In the flow: the reason, then what to look at. */
  atTile: (why: string, tile: string) => `${why} Schau dir „${tile}“ an.`,
  atQuestion: (why: string, title: string) => `${why} Denk auch an „${title}“.`,

  burden: {
    title: 'Kosten für deine Gesundheit',
    near: (gap: string) => `Dir fehlen noch ${gap}`,
    nearText: 'Ab dann bringen dir Kosten für Arzt und Medikamente Geld zurück.',
    meter: (costs: string, share: string) => `${costs} von ${share}`,
    gap: (gap: string) => `Dir fehlen noch ${gap}. Ab dann zählt jeder weitere Euro.`,
    over: 'Du liegst über deinem eigenen Anteil. Jeder weitere Euro zählt.',
    rate: (amount: string) => `Von 100 € darüber bekommst du etwa ${amount} zurück.`,
    where: 'Hier findest du oft noch etwas',
    only: (year: number) => `Es zählt nur, was du ${year} bezahlt und nicht erstattet bekommen hast.`,
    ideas: [
      'Apotheke: Frag nach einer Liste deiner Zuzahlungen im ganzen Jahr. Medikamente zählen mit Rezept.',
      'Krankenkasse: Frag nach einer Übersicht über deine Zuzahlungen.',
      'Zahnarzt, Brille und Hörgerät: Such die Rechnungen, die du selbst bezahlt hast.',
      'Krankenhaus, Massage und Krankengymnastik: Auch deine Zuzahlung zählt.',
      'Fahrten zu Arzt und Therapie: Fahrkarten zählen. Mit dem Auto zählt meist nur, was Bus und Bahn gekostet hätten.',
    ],
  },
  work: {
    near: (gap: string) => `Dir fehlen noch ${gap}`,
    nearText: 'Ab dann bringen dir deine Kosten für die Arbeit mehr als der feste Betrag.',
    where: 'Hier findest du oft noch etwas',
    only: (year: number) => `Es zählt nur, was du ${year} bezahlt und nicht erstattet bekommen hast.`,
    ideas: [
      'Kontoauszüge: Such nach Fachbüchern, Werkzeug, Arbeitskleidung und Kursen.',
      'Handy und Internet: Ein Teil der Rechnung zählt, wenn du beides für die Arbeit brauchst.',
      'Kalender: Zähl die Tage im Homeoffice und die Tage auf Dienstreise.',
      'E-Mails: Such nach Rechnungen für Laptop, Bildschirm oder Schreibtisch.',
    ],
  },
  special: {
    title: 'Spenden und Kirchensteuer',
    gap: (gap: string) => `Dir fehlen noch ${gap}. Ab dann zählt jeder weitere Euro.`,
    ideas: 'Denk auch an kleine Spenden und Mitgliedsbeiträge. Bei kleinen Beträgen reicht der Kontoauszug.',
  },
  capital: {
    title: 'Zinsen günstiger versteuern',
    near: (amount: string) => `Etwa ${amount} mehr für dich`,
    text: (amount: string) => `Deine Zinsen und Gewinne können wie dein Lohn besteuert werden. Das bringt dir etwa ${amount}.`,
    done: (amount: string) => `Deine Zinsen und Gewinne werden jetzt wie dein Lohn besteuert. Das bringt dir etwa ${amount}.`,
    take: 'So rechnen',
    undo: 'Zurücknehmen',
    failed: 'Das hat nicht geklappt. Versuch es noch einmal.',
  },
  computed: {
    burdenLastYear: (year: number, gap: string) => `${year} fehlten dir noch ${gap}, bis deine Kosten zählen.`,
    workOver: 'Deine Kosten für die Arbeit liegen über dem festen Betrag.',
    lowRate: 'Dein eigener Steuersatz liegt wohl unter dem der Bank.',
  },

  years: {
    title: 'Hast du für frühere Jahre schon abgegeben?',
    intro: 'Wenn nicht, kannst du das nachholen. Deine Angaben übernehmen wir, soweit sie passen.',
    refund: (year: number, amount: string) => `Für ${year} bekommst du nach unserer Rechnung etwa ${amount} zurück. Ein früheres Jahr rechnen wir genauso aus.`,
    until: (day: string) => `Möglich bis ${day}`,
    daysLeft: (n: number) => (n === 1 ? 'Noch 1 Tag' : `Noch ${n} Tage`),
    filed: 'Schon abgegeben',
    filedFor: (year: number) => `${year} schon abgegeben`,
    start: 'Nachholen',
    startFor: (year: number) => `${year} nachholen`,
    goOn: 'Weitermachen',
    goOnFor: (year: number) => `${year} weitermachen`,
    duty: 'Wenn du abgeben musstest',
    dutyText: (years: string, fee: string) => `Dann ist die Frist für ${years} vorbei. Gib bald ab: Für jeden angefangenen Monat kann das Finanzamt mindestens ${fee} verlangen.`,
    closed: (year: number) => `Für ${year} und die Jahre davor ist es zu spät, wenn du freiwillig abgibst.`,
    undo: 'Doch nicht abgegeben',
    allDone: (years: string) => `Schon abgegeben: ${years}.`,
  },

  duty: {
    free: 'Du musst das nicht abgeben',
    freeText: 'Nach deinen Angaben gibst du freiwillig ab. Ausrechnen verpflichtet dich zu nichts.',
    freeBut: 'Anders ist es, wenn das Finanzamt dich zur Abgabe aufgefordert hat.',
    must: 'Diese Erklärung musst du abgeben',
    mustText: 'Das gilt auch, wenn du nachzahlst.',
    unknown: 'Musst du abgeben?',
    unknownText: 'Das können wir aus deinen Angaben nicht sicher sagen. Ausrechnen verpflichtet dich zu nichts. Frag im Zweifel beim Finanzamt nach.',
    because: (sections: string) => `Grund: ${sections}`,
  },
};
