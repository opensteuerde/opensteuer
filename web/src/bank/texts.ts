// German texts for the tax certificates of banks; see docs/app/plain-language.md.

import type { IconName } from '../ui/Icon';

const list = (names: string[]) => (names.length > 1 ? `${names.slice(0, -1).join(', ')} und ${names.at(-1)}` : (names[0] ?? ''));

export const bt = {
  title: 'Steuerbescheinigung der Bank',
  text: 'Lade das PDF hoch, dann füllen wir die Felder aus.',
  another: 'Noch eine Bank? Wir zählen alles zusammen.',
  choose: 'PDF wählen',
  reading: 'Wird gelesen …',
  points: [
    ['find', 'Sie liegt im Postfach deiner Bank.'],
    ['remove', 'Wir speichern nur die Beträge, nicht die Datei.'],
  ] satisfies Array<[IconName, string]>,
  list: 'Übernommene Bescheinigungen',
  nameless: 'Bank ohne Namen',
  part: (part: [number, number]) => `Teil ${part[0]} von ${part[1]}`,
  shared: 'je zur Hälfte',
  remove: (bank: string) => `${bank} entfernen`,
  removed: (bank: string) => `${bank} ist wieder abgezogen.`,
  kept: (labels: string[]) => `Selbst geändert, deshalb nicht angetastet: ${list(labels)}. Bitte prüfe das.`,
  taken: 'Eingetragen. Unten siehst du die Summen.',
  failed: 'Das hat nicht geklappt. Versuch es noch einmal.',

  found: 'Stimmt das so?',
  accept: 'Übernehmen',
  cancel: 'Abbrechen',
  zeile: (zeile: string) => `Zeile ${zeile}`,
  minus: 'minus',
  owner: 'Wessen Konto ist das?',
  both: 'Beide',
  person: (n: number) => `Person ${n}`,
  halves: 'Jeder bekommt die Hälfte.',
  church: (name: string) => `Die Kirchensteuer zählt ganz bei ${name}.`,
  typed: (amounts: string) => `Du hast schon etwas eingetragen: ${amounts}. Woher kommt das?`,
  other: 'Von einer anderen Bank',
  otherHint: 'Wir zählen zusammen.',
  same: 'Von dieser Bank',
  sameHint: 'Wir ersetzen deine Zahlen.',
  pick: 'Bitte wähl eine Antwort.',
  nothing: 'Auf dieser Bescheinigung steht nichts, was du eintragen musst.',

  attention: 'Darum musst du dich selbst kümmern',
  unknown: 'Das kennen wir nicht',
  unknownText: 'Diese Zeilen übernehmen wir nicht. Frag deine Bank, was sie bedeuten.',
  aside: 'Das brauchst du nicht',
  notes: {
    corrected: 'Das ist eine berichtigte Bescheinigung. Hast du die alten Zahlen schon eingetragen, ersetze sie.',
    trust_box: 'Ist oben Treuhand oder Nießbrauch angekreuzt? Dann übernimm die Zahlen nicht.',
    tax_unusual: 'Steuer und Erträge passen nicht wie üblich zusammen. Vergleiche mit dem Papier.',
  } as Record<string, string>,
  partNote: (part: [number, number]) => `Das ist Teil ${part[0]} von ${part[1]}. Lade danach auch die anderen Teile hoch.`,

  /** Why a certificate is not taken, each with the way out. */
  blocked: {
    other_pattern: 'Das ist eine Bescheinigung für Firmen oder einzelne Dividenden. Wir lesen nur die Jahresbescheinigung deiner Bank.',
    single_payment: 'Das gilt nur für eine einzelne Zahlung. Nimm die Bescheinigung für das ganze Jahr.',
    several_years: 'Darauf stehen mehrere Jahre. Wir können nur ein Jahr lesen. Trag die Zahlen unten selbst ein.',
    year_unclear: 'Das Jahr war nicht lesbar. Nimm das PDF aus dem Postfach deiner Bank.',
    held_for_others: 'Das Konto führst du für jemand anderen. Frag die Bank oder das Finanzamt.',
    pages_missing: 'Es fehlen Seiten. Lade die Bescheinigung mit allen Seiten hoch.',
    known: 'Diese Bescheinigung ist schon eingetragen.',
    corrected: 'Das ist eine Berichtigung. Entferne erst die alte Bescheinigung dieser Bank.',
    two_people: 'Darauf stehen zwei Namen. Trag unten nur deinen Anteil ein, meist die Hälfte.',
    incomplete: 'Die „Höhe der Kapitalerträge“ war nicht zu finden. Trag die Zahlen unten selbst ein.',
    sums: 'Die Zahlen passen nicht zusammen, vielleicht haben wir uns verlesen. Trag sie unten selbst ein.',
  } as Record<string, string>,
  unread: (lines: string[]) => `Das konnten wir nicht sicher lesen: ${list(lines)}. Trag die Zahlen unten selbst ein.`,
  otherYear: (printed: number, year: number) => `Diese Bescheinigung ist für ${printed}, du machst gerade ${year}.`,
  errors: {
    unsupported_type: 'Diese Datei lässt sich nicht öffnen. Wir brauchen das PDF deiner Bank.',
    not_a_certificate: 'Das ist wohl keine Steuerbescheinigung. Such im Postfach deiner Bank danach.',
    too_large: 'Die Datei ist zu groß. Erlaubt sind 10 MB und 8 Seiten.',
    encrypted: 'Das PDF ist mit einem Passwort geschützt. Speichere es ohne Passwort.',
    no_text: 'Darauf war nichts zu lesen. Nimm das PDF aus dem Postfach deiner Bank.',
    too_slow: 'Das hat zu lange gedauert. Versuch es gleich noch einmal oder trag die Zahlen selbst ein.',
  } as Record<string, string>,
};
