// Texts of the charts. Plain language: docs/app/plain-language.md.

export const ch = {
  refundTitle: 'Woher die Erstattung kommt',
  paymentTitle: 'Woher die Nachzahlung kommt',
  refundText: 'Du hast mehr Steuern gezahlt, als du musst.',
  paymentText: 'Du hast bisher weniger Steuern gezahlt, als du musst.',
  paid: 'Schon gezahlt',
  tax: 'Deine Steuer',
  refund: 'Zu viel gezahlt',
  payment: 'Fehlt noch',

  yearsTitle: 'Deine Jahre im Vergleich',
  yearRefund: 'Erstattung',
  yearPayment: 'Nachzahlung',
  yearEven: 'Keine Zahlung',
  interim: 'Zwischenstand',
  none: 'Noch kein Ergebnis',
  more: (amount: string, year: number) => `${amount} mehr für dich als ${year}.`,
  less: (amount: string, year: number) => `${amount} weniger für dich als ${year}.`,
  same: (year: number) => `Genauso viel wie ${year}.`,

  areas: (done: number, all: number) => (done === all ? `Alle ${all} Themen sind fertig` : `${done} von ${all} Themen fertig`),
};
