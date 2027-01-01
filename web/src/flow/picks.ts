// The picture walls: what people actually have ("Zahnzusatz", "Gewerkschaft") instead of the sum a form line wants.
// Every picture leads to a question of the catalogue; the wall adds up what belongs to the same one.

import { formatMoneyPlain, fromCents, parseMoney, toCents } from '../money';
import type { Interview, PickEntry, Question } from '../types';
import type { ThingName } from '../ui';

export interface Pick {
  id: string;
  thing: ThingName;
  label: string;
  hint?: string;
  /** Last part of the question its amount belongs to. */
  to?: string;
  /** The question for it in years that do not ask `to` yet. */
  before?: string;
  /** How people usually pay it. */
  per?: 'month' | 'year';
  /** A yes or no question that is answered by choosing the picture. */
  yes?: string;
  /** Nearly everybody may claim it, so it is chosen from the start. */
  usual?: boolean;
  /** Questions shown as they are. */
  fields?: string[];
  /** Has a page of its own, one entry per thing. */
  opens?: string;
  /** Works the amount out. */
  tool?: 'laundry';
  /** Does not count, and why; shown when somebody taps it. */
  no?: string;
}

export interface Wall {
  picks: Pick[];
}

export const WALLS: Record<string, Wall> = {
  other_insurance: {
    picks: [
      { id: 'liability', thing: 'window', label: 'Haftpflicht', hint: 'Privat, zahlt Schäden bei anderen', to: 'other_insurance', per: 'year' },
      { id: 'car', thing: 'car', label: 'Auto-Haftpflicht', hint: 'Nur dieser Teil, ohne Kasko', to: 'other_insurance', per: 'year' },
      { id: 'accident', thing: 'plaster', label: 'Unfall', to: 'other_insurance', per: 'month' },
      { id: 'disability', thing: 'chair', label: 'Berufs­unfähigkeit', to: 'disability_insurance', per: 'month' },
      { id: 'dental', thing: 'tooth', label: 'Zahnzusatz', to: 'extra_private_health', per: 'month' },
      { id: 'life', thing: 'lifebuoy', label: 'Risikoleben', hint: 'Zahlt nur, wenn du stirbst', to: 'other_insurance', per: 'month' },
      { id: 'travel', thing: 'suitcase', label: 'Auslands­reise', hint: 'Krankenversicherung für den Urlaub', to: 'extra_private_health', per: 'year' },
      { id: 'pet', thing: 'bowl', label: 'Tierhalter-Haft­pflicht', hint: 'Für Hund oder Pferd', to: 'other_insurance', per: 'year' },
      { id: 'hospital', thing: 'bed', label: 'Kranken­haus-Zusatz', hint: 'Chefarzt oder Einzelzimmer', to: 'extra_private_health', per: 'month' },
      { id: 'sick_pay', thing: 'thermometer', label: 'Kranken­tagegeld', to: 'extra_private_health', per: 'month' },
      { id: 'care', thing: 'wheelchair', label: 'Pflege-Zusatz', to: 'extra_private_health', per: 'month' },
      { id: 'tariff', thing: 'healthcard', label: 'Extra-Tarif der Kasse', hint: 'Heißt oft Wahltarif', to: 'extra_statutory_health', per: 'month' },
      { id: 'unemployment', thing: 'box', label: 'Arbeits­losigkeit', hint: 'Nur freiwillige Beiträge', to: 'private_unemployment_insurance', per: 'month' },
      { id: 'contents', thing: 'sofa', label: 'Hausrat', no: 'Hausrat spart leider keine Steuern.' },
      { id: 'legal', thing: 'scales', label: 'Rechts­schutz', no: 'Nur der Teil für den Beruf zählt. Er gehört zu den Arbeitskosten.' },
      { id: 'casco', thing: 'crash', label: 'Kasko', no: 'Kasko spart leider keine Steuern.' },
      { id: 'device', thing: 'brokenphone', label: 'Handy und Geräte', no: 'Versicherungen für Geräte sparen leider keine Steuern.' },
    ],
  },
  work_costs: {
    picks: [
      { id: 'union', thing: 'megaphone', label: 'Gewerk­schaft', hint: 'Zum Beispiel ver.di oder IG Metall', to: 'union_fees', per: 'month' },
      { id: 'association', thing: 'certificate', label: 'Berufs­verband', hint: 'Verband oder Kammer', to: 'association_fees', before: 'union_fees', per: 'year' },
      { id: 'clothes', thing: 'vest', label: 'Arbeits­kleidung', hint: 'Uniform, Kittel, Sicherheitsschuhe', to: 'other_work_expenses', per: 'year' },
      { id: 'laundry', thing: 'washer', label: 'Arbeits­kleidung waschen', hint: 'Zählt auch zu Hause', to: 'other_work_expenses', per: 'year', tool: 'laundry' },
      { id: 'devices', thing: 'laptop', label: 'Geräte und Möbel', hint: 'Laptop, Schreibtisch, Werkzeug', opens: 'equipment' },
      { id: 'phone', thing: 'phone', label: 'Handy und Internet', hint: 'Privat bezahlt, für den Job genutzt', fields: ['work_phone_monthly_costs', 'work_phone_months'] },
      { id: 'courses', thing: 'cap', label: 'Kurse und Prüfungen', hint: 'Für den jetzigen oder nächsten Beruf', fields: ['training_costs', 'training_reimbursement'] },
      { id: 'books', thing: 'books', label: 'Fachbücher', hint: 'Auch Fachzeitschriften', to: 'other_work_expenses', per: 'year' },
      { id: 'application', thing: 'application', label: 'Bewer­bungen', hint: 'Auch Fahrten zum Gespräch', to: 'application_costs', per: 'year' },
      { id: 'account', thing: 'bankcard', label: 'Gehalts­konto', hint: 'Fester Betrag, ohne Beleg', yes: 'account_fee_flat', usual: true },
      { id: 'legal', thing: 'scales', label: 'Rechts­schutz', hint: 'Nur der Teil für den Beruf', to: 'other_work_expenses', per: 'year' },
      { id: 'other', thing: 'receipts', label: 'Etwas anderes', to: 'other_work_expenses', per: 'year' },
      { id: 'suit', thing: 'suit', label: 'Anzug oder Kostüm', no: 'Normale Kleidung zählt nicht, auch wenn du sie nur bei der Arbeit trägst.' },
      { id: 'lunch', thing: 'plate', label: 'Mittag­essen', no: 'Essen an einem normalen Arbeitstag zählt nicht. Auf Dienstreisen gibt es Geld dafür.' },
    ],
  },
  services: {
    picks: [
      { id: 'cleaning', thing: 'bucket', label: 'Putzhilfe', hint: 'Firma mit Rechnung', to: 'household_services', per: 'month' },
      { id: 'garden', thing: 'wateringcan', label: 'Garten', to: 'household_services', per: 'year' },
      { id: 'stairs', thing: 'stairs', label: 'Haus­meister, Treppen­haus', hint: 'Steht auch in der Nebenkostenabrechnung', to: 'household_services', per: 'year' },
      { id: 'winter', thing: 'snow', label: 'Winter­dienst', to: 'household_services', per: 'year' },
      { id: 'windows', thing: 'window', label: 'Fenster­putzer', to: 'household_services', per: 'year' },
      { id: 'moving', thing: 'truck', label: 'Umzugsfirma', hint: 'Privater Umzug', to: 'household_services', per: 'year' },
      { id: 'pet', thing: 'bowl', label: 'Tier­betreuung', hint: 'Nur bei dir zu Hause', to: 'household_services', per: 'year' },
      { id: 'care', thing: 'carebag', label: 'Pflegedienst', to: 'household_services', per: 'month' },
      { id: 'minijob', thing: 'gloves', label: 'Hilfe im Minijob', hint: 'Bei der Minijob-Zentrale angemeldet', to: 'household_minijob', per: 'month' },
      { id: 'other', thing: 'receipts', label: 'Etwas anderes', to: 'household_services', per: 'year' },
    ],
  },
  craftsmen: {
    picks: [
      { id: 'statement', thing: 'flats', label: 'Neben­kosten der Miete', hint: 'Lohnanteile stehen in der Abrechnung', to: 'craftsmen_labour', per: 'year' },
      { id: 'chimney', thing: 'chimney', label: 'Schornstein­feger', to: 'craftsmen_labour', per: 'year' },
      { id: 'heating', thing: 'heating', label: 'Heizung', hint: 'Wartung oder Reparatur', to: 'craftsmen_labour', per: 'year' },
      { id: 'painter', thing: 'roller', label: 'Maler', to: 'craftsmen_labour', per: 'year' },
      { id: 'plumber', thing: 'tap', label: 'Bad und Wasser', to: 'craftsmen_labour', per: 'year' },
      { id: 'electric', thing: 'bulb', label: 'Elektriker', to: 'craftsmen_labour', per: 'year' },
      { id: 'floor', thing: 'floor', label: 'Fußboden', to: 'craftsmen_labour', per: 'year' },
      { id: 'kitchen', thing: 'kitchen', label: 'Küche', hint: 'Einbau oder Reparatur bei dir', to: 'craftsmen_labour', per: 'year' },
      { id: 'other', thing: 'wrench', label: 'Etwas anderes', to: 'craftsmen_labour', per: 'year' },
      { id: 'material', thing: 'bricks', label: 'Material', no: 'Material zählt nicht. Nimm nur Lohn, Anfahrt und Maschinen von der Rechnung.' },
      { id: 'new', thing: 'crane', label: 'Neubau', no: 'Ein neues Haus zählt nicht. Erst nach dem Einzug zählen die Handwerker.' },
    ],
  },
  illness: {
    picks: [
      { id: 'glasses', thing: 'glasses', label: 'Brille, Kontakt­linsen', hint: 'Mit Rezept oder Sehtest', to: 'illness_costs', per: 'year' },
      { id: 'dentist', thing: 'tooth', label: 'Zahnarzt', to: 'illness_costs', per: 'year' },
      { id: 'medicine', thing: 'medicine', label: 'Medika­mente', hint: 'Nur mit Rezept', to: 'illness_costs', per: 'year' },
      { id: 'physio', thing: 'massage', label: 'Physio­therapie', hint: 'Nur mit Rezept', to: 'illness_costs', per: 'year' },
      { id: 'hospital', thing: 'bed', label: 'Kranken­haus', hint: 'Deine Zuzahlung', to: 'illness_costs', per: 'year' },
      { id: 'aids', thing: 'crutches', label: 'Hilfsmittel', hint: 'Hörgerät, Einlagen, Krücken', to: 'illness_costs', per: 'year' },
      { id: 'trips', thing: 'doctorcar', label: 'Fahrten zum Arzt', to: 'illness_costs', per: 'year' },
      { id: 'therapy', thing: 'couch', label: 'Psycho­therapie', to: 'illness_costs', per: 'year' },
      { id: 'other', thing: 'receipts', label: 'Etwas anderes', to: 'illness_costs', per: 'year' },
      { id: 'vitamins', thing: 'vitamins', label: 'Vitamine', no: 'Vitamine und Mittel ohne Rezept zählen nicht.' },
      { id: 'sport', thing: 'dumbbell', label: 'Fitness­studio', no: 'Sport zur Vorsorge zählt fast nie.' },
    ],
  },
};

export type Picked = Record<string, PickEntry>;

/** One amount of the step that was entered before without saying what it was for. */
const REST = 'rest:';

export const lastPart = (key: string) => key.slice(key.lastIndexOf('.') + 1);
const questionOf = (questions: Question[], suffix: string | undefined) => (suffix === undefined ? undefined : questions.find((q) => lastPart(q.key) === suffix));

/** The parts of a wall this case can use: a question that does not exist in the year takes its picture with it. */
export function wallOf(screen: string, questions: Question[], lists: { screen: string }[]): Pick[] {
  const has = (suffix: string) => questionOf(questions, suffix) !== undefined;
  const picks = (WALLS[screen]?.picks ?? []).map((p) => (p.to && p.before && !has(p.to) ? { ...p, to: p.before } : p));
  return picks.filter((p) => p.no !== undefined || (p.to ? has(p.to) : p.yes ? has(p.yes) : p.opens ? lists.some((l) => l.screen === p.opens) : (p.fields ?? []).some(has)));
}

/** Last parts of the questions the wall asks in its own way. */
export const wallTargets = (picks: Pick[]) => new Set(picks.flatMap((p) => [...(p.to ? [p.to] : []), ...(p.yes ? [p.yes] : []), ...(p.fields ?? [])]));

/** An amount for the whole year; an error for unreadable input, null while it is empty. */
export function yearly(entry: PickEntry): bigint | null | 'error' {
  const parsed = parseMoney(entry.amount);
  if (!parsed.ok) return parsed.error === 'empty' ? null : 'error';
  if (parsed.value.startsWith('-')) return 'error';
  return toCents(parsed.value) * (entry.per === 'month' ? 12n : 1n);
}

/** Entries of the wall that belong to one question. */
export function entriesOf(picks: Pick[], picked: Picked, suffix: string): [string, PickEntry][] {
  return Object.entries(picked).filter(([id]) => id === REST + suffix || picks.find((p) => p.id === id)?.to === suffix);
}

/** What the form line gets: the sum as typed text, an unreadable entry as it stands, nothing without entries. */
export function sumOf(picks: Pick[], picked: Picked, suffix: string): string {
  let total: bigint | null = null;
  for (const [, entry] of entriesOf(picks, picked, suffix)) {
    const cents = yearly(entry);
    if (cents === 'error') return entry.amount;
    if (cents !== null) total = (total ?? 0n) + cents;
  }
  return total === null ? '' : formatMoneyPlain(fromCents(total));
}

/**
 * The entries to show for what is stored. The amounts of the case are the truth: where the remembered parts do not add
 * up to them (an import, a change elsewhere), the amount stands there as one line without a name.
 */
export function pickedFrom(picks: Pick[], questions: Question[], values: Record<string, unknown>, remembered: Picked | undefined, first = false): Picked {
  const result: Picked = {};
  for (const suffix of new Set(picks.flatMap((p) => (p.to ? [p.to] : [])))) {
    const question = questionOf(questions, suffix);
    const stored = question && values[question.key];
    const known = entriesOf(picks, remembered ?? {}, suffix);
    const amount = typeof stored === 'string' ? stored : null;
    const sum = sumOf(picks, remembered ?? {}, suffix);
    const parsed = parseMoney(sum);
    if (amount === null ? sum === '' : parsed.ok && toCents(parsed.value) === toCents(amount)) Object.assign(result, Object.fromEntries(known));
    else if (amount !== null && toCents(amount) !== 0n) result[REST + suffix] = { amount: formatMoneyPlain(amount), per: 'year' };
  }
  const answered = (suffix: string) => {
    const value = values[questionOf(questions, suffix)?.key ?? ''];
    return value !== undefined && value !== false && value !== '0';
  };
  for (const pick of picks) {
    const open = pick.usual && first && pick.yes && values[questionOf(questions, pick.yes)?.key ?? ''] === undefined;
    if (open || (pick.yes ? [pick.yes] : (pick.fields ?? [])).some(answered)) result[pick.id] = { amount: '', per: 'year' };
  }
  return result;
}

export const isRest = (id: string) => id.startsWith(REST);
export const restSuffix = (id: string) => id.slice(REST.length);

/** Under this name the entries are remembered with the case. */
export const wallKey = (screen: string, unit: string) => `${screen}:${unit}`;

export function withPicks(interview: Interview, key: string, picked: Picked): Interview {
  const { [key]: _, ...others } = interview.picks ?? {};
  return { ...interview, picks: Object.keys(picked).length > 0 ? { ...others, [key]: picked } : others };
}
