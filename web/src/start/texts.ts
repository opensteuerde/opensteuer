// The first questions: why each of them is asked, and what comes before and after them.

const list = (years: number[]) => (years.length < 2 ? years.join() : `${years.slice(0, -1).join(', ')} und ${years.at(-1)}`);

export const st = {
  count: (n: number, total: number) => `Frage ${n} von ${total}`,
  back: 'Zurück',
  /** By the end of the key of the question. */
  why: {
    filing: 'Danach richtet sich, welche Fragen du bekommst.',
    name: 'So heißt deine Steuererklärung in der Übersicht.',
    partner: 'Damit du siehst, wessen Angaben gerade dran sind.',
    children: 'Kinder können die Steuer senken. Mehr dazu fragen wir später.',
    church_member: 'Davon hängt die Kirchensteuer ab.',
    state: 'Die Kirchensteuer ist je nach Bundesland verschieden hoch.',
    filed: 'Für diese Jahre kannst du freiwillig noch abgeben. Tipp an, was schon erledigt ist.',
  } as Record<string, string>,
  year: {
    running: 'läuft noch',
    until: (date: string) => `freiwillig bis ${date}`,
    over: 'freiwillig zu spät',
  },
  children: (n: number) => (n === 0 ? 'keine' : n === 1 ? 'Kind' : 'Kinder'),
  take: {
    title: 'Aus dem letzten Jahr übernehmen',
    from: (year: number, source: number) => `${year} mit den Angaben aus ${source} beginnen`,
    text: 'Name, Arbeitsweg und alles, was gleich bleibt. Beträge trägst du neu ein.',
    all: 'Alle Personen ansehen',
    file: 'Schon mal mit opensteuer gemacht?',
    fileText: 'Öffne die gespeicherte Datei. Was gleich bleibt, übernehmen wir.',
    fresh: 'Oder neu anfangen',
  },
  filed: {
    none: 'Noch keins davon',
    until: (date: string) => `geht noch bis ${date}`,
  },
  ready: {
    title: (year: number) => `Jetzt kommt dein Jahr ${year}`,
    text: 'Gleich tippst du an, was los war. Nur dazu stellen wir Fragen.',
    answers: 'Deine Antworten',
    free: 'Ausrechnen verpflichtet dich zu nichts. Musst du nicht abgeben und müsstest nachzahlen, lässt du es einfach.',
    earlier: (years: number[]) => `Für ${list(years)} geht es auch noch. Das findest du später in der Übersicht.`,
  },
};
