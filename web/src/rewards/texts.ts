// Texts of the receipt and of a finished area. Plain language: docs/app/plain-language.md.

export const w = {
  title: 'Das bringen deine Ausgaben',
  total: 'Zusammen',
  note: 'So viel weniger Steuern zahlst du dadurch.',
  areaDone: (area: string) => `${area} ist fertig`,
  allDone: (all: number) => `Geschafft. Alle ${all} Themen sind fertig.`,
  areaBrought: (amount: string) => `${amount} weniger Steuern`,
};
