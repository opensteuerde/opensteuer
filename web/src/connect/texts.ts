export type Assistant = 'claude' | 'chatgpt' | 'cursor' | 'vscode' | 'other';

/** The names the assistants give themselves when they connect. */
const NAMES: Array<[RegExp, string]> = [
  [/claude-code/i, 'Claude Code'],
  [/claude/i, 'Claude'],
  [/cursor/i, 'Cursor'],
  [/visual studio code|vscode/i, 'VS Code'],
  [/codex/i, 'Codex'],
];

export const c = {
  title: 'Mit deinem KI-Assistenten verbinden',
  intro: 'Erzähl ihm, was du weißt. Er füllt opensteuer aus, und du prüfst alles.',
  way: 'Wer soll dir helfen?',
  ways: [
    { value: 'assistant' as const, label: 'Mein KI-Assistent', hint: 'Claude, Cursor und andere. Deine Angaben gehen an den Hersteller.' },
    { value: 'private' as const, label: 'Lieber privat', hint: 'Ohne KI, mit eigener KI oder mit einer aus Deutschland.' },
  ],
  which: 'Welchen Assistenten nutzt du?',
  assistants: [
    { value: 'claude' as const, label: 'Claude' },
    { value: 'chatgpt' as const, label: 'ChatGPT' },
    { value: 'cursor' as const, label: 'Cursor' },
    { value: 'vscode' as const, label: 'VS Code' },
    { value: 'other' as const, label: 'Ein anderer' },
  ],
  /** What the assistant reads and who gets it. */
  sees: {
    claude: 'Claude liest deine Angaben und Beträge. Sie gehen an Anthropic in den USA.',
    cursor: 'Cursor liest deine Angaben und Beträge. Sie gehen an Cursor in den USA und an die Firma hinter dem gewählten Modell.',
    vscode: 'Copilot liest deine Angaben und Beträge. Sie gehen an GitHub in den USA.',
    other: 'Dein Assistent liest deine Angaben und Beträge. Sie gehen an die Firma, die ihn betreibt.',
    codex: 'Codex liest deine Angaben und Beträge. Sie gehen an OpenAI in den USA.',
  },
  keeps: 'Antworten zu Religion, Gesundheit, Gewerkschaft und Parteien zeigen wir ihm nicht. Die trägst du selbst ein. Aus dem Ergebnis lässt sich manches trotzdem erraten.',
  steps: {
    claude: {
      get: 'Lade opensteuer für Claude herunter. Du brauchst die App Claude auf diesem Computer.',
      button: 'Herunterladen',
      allow: 'Öffne die Datei und drück in Claude auf „Installieren“.',
    },
    cursor: { get: 'Öffne Cursor von hier aus.', button: 'In Cursor öffnen', allow: 'Drück in Cursor auf „Install“.' },
    vscode: { get: 'Öffne VS Code von hier aus. Du brauchst dort Copilot.', button: 'In VS Code öffnen', allow: 'Drück in VS Code auf „Install“.' },
    other: { get: 'Kopiere diesen Befehl.', allow: 'Füg ihn in deinem Assistenten als MCP-Server ein. So heißen dort solche Verbindungen.' },
    codex: { get: 'Kopiere diesen Befehl und führ ihn im Terminal aus.', allow: 'Starte Codex neu.' },
    ask: (year: number) => `Schreib ihm: „Mach mit mir die Steuererklärung für ${year}.“`,
  },
  command: 'Befehl',
  terminal: 'Du nutzt Claude Code?',
  terminalHint: 'Führ diesen Befehl im Terminal aus.',
  chatgpt: {
    title: 'ChatGPT kommt hier nicht heran',
    text: 'ChatGPT erreicht nur Programme im Internet. opensteuer läuft bei dir zu Hause.',
    instead: 'Codex von OpenAI läuft auf deinem Computer und kann es.',
    batzi: 'Batzi mit OpenAI nutzen',
  },
  waiting: 'Noch nicht verbunden. Das ändert sich hier von selbst.',
  connected: (name: string) => `Verbunden mit ${NAMES.find(([known]) => known.test(name))?.[1] ?? (name === '?' ? 'deinem Assistenten' : name)}`,
  last: (when: string) => `Zuletzt ${when}`,
  remove: 'Trennen kannst du die Verbindung im Assistenten. Entfern dort opensteuer.',
  otherDevice: {
    title: 'Geh an deinen Computer',
    text: 'Öffne diese Seite auf dem Computer, auf dem opensteuer läuft. Nur dort klappt die Verbindung.',
  },
  notHere: {
    title: 'Hier geht das nicht',
    browser: 'Dein Assistent braucht opensteuer als Programm auf deinem Computer. Hier läuft es nur im Browser.',
    server: 'Dein Assistent braucht opensteuer auf deinem eigenen Computer.',
  },
  privateIntro: 'Auch so hilft dir jemand: Batzi, direkt in opensteuer.',
  privateWays: [
    { to: '/assistent', title: 'Ganz ohne KI', text: 'Batzi antwortet aus geprüften Texten. Keine Frage verlässt opensteuer.', action: 'Eingebaute Hilfe' },
    {
      to: '/assistent?mit=local',
      title: 'KI bei dir zu Hause',
      text: 'Das Modell läuft auf deinem Computer oder deinem Server. Alles bleibt in deinem Netz.',
      action: 'Modell suchen',
    },
    {
      to: '/assistent?mit=ionos',
      title: 'KI aus Deutschland',
      text: 'Deine Fragen gehen an IONOS in Deutschland. Du brauchst dort einen Vertrag.',
      action: 'IONOS einrichten',
    },
  ],
  offer: {
    title: 'Du hast schon einen KI-Assistenten?',
    text: 'Claude, Cursor und andere können opensteuer für dich ausfüllen.',
    action: 'Assistenten verbinden',
  },
};
