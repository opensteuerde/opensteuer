// German texts of the blocks.

import { formatMoney, signOf } from '../../money';

/** "42000.00" -> "42.000 €"; cents only where there are some. */
export const euros = (amount: string) => formatMoney(amount).replace(',00', '');

const plain = (amount: string) => euros(amount.replace('-', ''));

/** "Erstattung" for what comes back; the amount beside it needs no sign then. */
export const balanceWord = (balance: string) => (signOf(balance) < 0 ? 'Erstattung' : signOf(balance) > 0 ? 'Nachzahlung' : 'Weder Erstattung noch Nachzahlung');

export const balanceText = (balance: string) => (signOf(balance) === 0 ? balanceWord(balance) : `${balanceWord(balance)} ${plain(balance)}`);

const count = (days: number) => (days === 1 ? '1 Tag' : `${days.toLocaleString('de-DE')} Tage`);

/** Days up to three months, then "gut 3 Jahre", "über 3 Jahre" or "fast 4 Jahre": nobody can picture 1,103 days. */
function span(days: number): string {
  if (days <= 90) return count(days);
  const [unit, length] = days < 2 * 365.25 ? ['Monate', 365.25 / 12] : ['Jahre', 365.25];
  const whole = Math.floor(days / length);
  const rest = days / length - whole;
  if (rest > 0.75) return `fast ${whole + 1} ${unit}`;
  return `${rest < 0.25 ? 'gut' : 'über'} ${whole} ${unit}`;
}

export const b = {
  result: {
    title: (balance: string, year: number) => `${balanceWord(balance)} für ${year}`,
    tax: 'Deine Steuer',
    paid: 'Schon gezahlt',
    deductions: 'Das senkt dein Einkommen am meisten',
    open: 'Zur Übersicht',
  },
  breakdown: {
    minus: 'minus',
    plus: 'plus',
    hidden: 'Ein Teil ist ausgeblendet, weil du ihn nicht freigegeben hast.',
    why: 'Regel dazu',
  },
  compare: {
    title: 'Deine Annahme im Vergleich',
    assumed: 'Angenommen',
    now: 'Heute',
    then: 'Mit der Änderung',
    better: 'mehr für dich',
    worse: 'weniger für dich',
    same: 'Das ändert nichts',
  },
  try: {
    slider: (question: string) => `Regler: ${question}`,
    result: 'Dein Ergebnis dann',
    same: 'Kein Unterschied',
    incomplete: 'Damit gibt es kein Ergebnis, weil Angaben fehlen.',
    failed: 'Das ließ sich nicht ausrechnen. Versuch es noch einmal.',
  },
  topics: {
    missing: 'Das fehlt mir noch',
    form: 'Eintragen:',
    law: 'Das steht im Gesetz',
    read: 'Im Original lesen',
  },
  questions: {
    title: 'Offene Fragen',
    at: (at: number, of: number) => `${at} von ${of}`,
    next: 'Weiter',
    later: 'Später',
    elsewhere: 'Auf der eigenen Seite geht das leichter.',
    open: 'Seite öffnen',
    busy: 'Batzi rechnet',
    skipped: (left: number) => (left === 1 ? 'Eine Frage ist noch offen.' : `${left} Fragen sind noch offen.`),
    again: 'Jetzt beantworten',
    noResult: 'Danke, das war alles. Ausrechnen lässt es sich trotzdem noch nicht. Warum, steht in der Übersicht.',
  },
  unsettled: {
    title: 'Der Betrag steht noch aus',
    certificate: 'Auf deinem Lohnzettel fehlen noch Angaben.',
    other: 'Warum, steht in der Übersicht.',
    goOn: 'Weitermachen',
  },
  deadline: {
    must: (year: number) => `Letzter Tag für ${year}`,
    voluntary: (year: number) => `Freiwillig für ${year} bis`,
    ifMust: 'Falls du abgeben musst, bis',
    otherwise: 'Freiwillig bis',
    left: (days: number) => {
      if (days === 0) return 'Das ist heute';
      if (days === 1) return 'Das ist morgen';
      if (days > 1) return `Noch ${span(days)}`;
      return days === -1 ? 'Seit gestern vorbei' : `Seit ${span(-days)}n vorbei`;
    },
    why: 'Wo das steht',
  },
  followups: 'Das kannst du als Nächstes fragen',
};
