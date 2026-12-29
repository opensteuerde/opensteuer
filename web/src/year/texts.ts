// Texts of the page that asks for the whole year at once. Plain language: docs/app/plain-language.md.

export const y = {
  title: (year: number) => `Was war ${year} bei dir los?`,
  titleOf: (name: string, year: number) => `Was war ${year} bei ${name} los?`,
  intro: 'Tipp an, was passt. Mehr fragen wir danach nicht.',
  tell: 'Oder in einem Satz',
  example: 'Ich pendle, war im Homeoffice und habe gespendet.',
  take: 'Ankreuzen',
  found: (n: number) => (n === 1 ? '1 Punkt angekreuzt' : `${n} Punkte angekreuzt`),
  nothing: 'Dazu haben wir nichts gefunden. Tipp es unten an.',
  both: 'Bei euch beiden zusammen',
  more: 'Seltener',
  chosen: (n: number) => `${n} gewählt`,
  go: (n: number) => (n === 0 ? 'Nichts davon' : n === 1 ? 'Weiter mit 1 Punkt' : `Weiter mit ${n} Punkten`),
  each: 'Lieber einzeln durchgehen',
  voice: {
    question: (year: number) => `Erzähl mal: Was war ${year} bei dir los?`,
    questionOf: (name: string, year: number) => `Was war ${year} bei ${name} los?`,
    hint: 'Zum Beispiel: Ich pendle, war im Homeoffice und habe gespendet.',
    unclear: 'Das habe ich nicht zugeordnet. Nenn mir zum Beispiel Homeoffice, Spenden oder Handwerker.',
  },
};
