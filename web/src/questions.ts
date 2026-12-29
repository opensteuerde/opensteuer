import { t } from './texts';
import type { Entity, Question } from './types';
import type { FactValues } from './conditions';

/** Most entries of a list. */
export const MAX_ITEMS = 30;
/** Ending of a key that means the rest of a country, and the answer that the country is missing in the list. */
export const REST = '__im_uebrigen';
const NOT_LISTED = 'not_listed';

function fill(question: Question, key: string, replacements: Record<string, string>, name: string | null): Question {
  let text = question.text;
  if (text) {
    const swap = (s: string) => Object.entries(replacements).reduce((r, [k, v]) => r.replaceAll(`{${k}}`, v), s);
    // With a name the personal wording is used: "Wann ist Anna geboren?" instead of "Wann bist du geboren?".
    const asked = name !== null && text.question_named ? text.question_named.replaceAll('{name}', name) : text.question;
    text = { ...text, label: swap(text.label), question: swap(asked), help: swap(text.help), hint: text.hint ? swap(text.hint) : text.hint, where_to_find: swap(text.where_to_find), form: swap(text.form) };
  }
  return { ...question, key, text };
}

/**
 * The question of one concrete entity (and item); `name` is set when the wording has to name it, `item` is the
 * name of the entry that stands in the text instead of its number.
 */
export function expand(question: Question, ids: Record<string, string>, name: string | null = null, item: string | null = null): Question {
  let key = question.key;
  for (const [id, value] of Object.entries(ids)) key = key.replaceAll(`{${id}}`, value);
  return fill(question, key, item ? { ...ids, n: `„${item}“` } : ids, name);
}

function regexOf(pattern: string): RegExp {
  const source = pattern
    .split(/(\{\w+\})/)
    .map((part) => {
      const name = /^\{(\w+)\}$/.exec(part)?.[1];
      return name ? `(?<${name}>${name === 'n' ? '\\d+' : '[^.]+?'})` : part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    })
    .join('');
  return new RegExp(`^${source}$`);
}

/** The catalogue pattern a concrete fact key belongs to, with the ids it names. */
type Match = { pattern: Question; ids: Record<string, string> } | null;

/** The flow asks for the same keys again and again; one catalogue never matches them differently. */
const matches = new WeakMap<Question[], Map<string, Match>>();

export function matchKey(patterns: Question[], key: string): Match {
  let known = matches.get(patterns);
  if (!known) matches.set(patterns, (known = new Map()));
  const before = known.get(key);
  if (before !== undefined) return before;
  let match: Match = null;
  for (const pattern of patterns) {
    const found = regexOf(pattern.key).exec(key);
    if (found) {
      match = { pattern, ids: { ...found.groups } };
      break;
    }
  }
  known.set(key, match);
  return match;
}

/**
 * Name of a list entry whose first question is a country or place: "Schweiz", "Paris". Entries of the same
 * name also get their number. Null for the question about the place itself and for lists without a place.
 */
export function entryName(patterns: Question[], key: string, values: FactValues): string | null {
  const found = matchKey(patterns, key);
  const { repeat, key: pattern } = found?.pattern ?? {};
  if (!found?.ids.n || !repeat) return null;
  const naming = patterns.find((p) => p.repeat === repeat && p.places && p.required === true);
  if (!naming || naming.key === pattern) return null;
  const valueAt = (n: string | number) => values[expand(naming, { ...found.ids, n: String(n) }).key];
  const value = valueAt(found.ids.n);
  if (value === undefined || value === NOT_LISTED) return null;
  const [state, place] = (naming.options.find((o) => o.value === value)?.label ?? '').split(', ');
  if (!state) return null;
  const name = !place || String(value).endsWith(REST) ? state : place;
  const same = Array.from({ length: MAX_ITEMS }, (_, i) => valueAt(i + 1)).filter((v) => v === value).length > 1;
  return same ? `${name} (${found.ids.n})` : name;
}

export function labelOf(entity: Entity, all: Entity[]): string {
  if (entity.label) return entity.label;
  const same = all.filter((e) => e.kind === entity.kind);
  const word = entity.kind === 'source' ? (t.sourceKinds[entity.source_kind ?? ''] ?? t.sourceKinds.employment) : t.kinds[entity.kind];
  return same.length > 1 ? `${word} ${same.indexOf(entity) + 1}` : (word as string);
}

/**
 * The concrete question behind a fact key, or null for keys without a catalogue entry. Like the interview,
 * it names children always and taxpayers only in joint filing; otherwise it keeps the "du" wording.
 * Entity ids are only looked up for the name, never shown.
 */
export function questionOfKey(patterns: Question[], key: string, entities: Entity[], joint: boolean): Question | null {
  const found = matchKey(patterns, key);
  if (!found) return null;
  const { ids } = found;
  const owner = entities.find((e) => e.id === (ids.child ?? ids.taxpayer ?? ids.source));
  const named = owner !== undefined && (owner.kind === 'child' || (owner.kind === 'taxpayer' && joint));
  return expand(found.pattern, ids, named ? labelOf(owner, entities) : null);
}

/** Address of the step that asks a question; the flow opens it and focuses the field. */
export function questionLink(assessmentId: number, question: Question): string {
  return `/fall/${assessmentId}/los?frage=${encodeURIComponent(question.key)}`;
}
