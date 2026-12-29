// What came along from another year, by area, and what the look at it stores. Pure logic of the check list.

import { collect, draftsOf, type Drafts } from '../flow/drafts';
import { CHECK, childCount, HOUSEHOLD, isChosen, sectionsOf, type Case, type GroupStep, type Step } from '../plan';
import { labelOf } from '../questions';
import { factChanges, groupChanges, together, withSeen } from '../save';
import type { Changes, Entity, Question, Topic } from '../types';

/** A person, employer, child or entry of a list, with the answers that came along. */
export interface Subject {
  key: string;
  /** Null for the person or household the area is about anyway. */
  name: string | null;
  entity: Entity | null;
  item: { key: string; n: number } | null;
  questions: Question[];
}

export interface Area {
  key: string;
  group: string;
  /** Person the area belongs to, or the household. */
  owner: string;
  /** Name of the person in a joint return. */
  person: string | null;
  step: GroupStep | null;
  chosen: Topic[];
  subjects: Subject[];
}

export function areasOf(c: Case, steps: Step[]): Area[] {
  const { assessment } = c;
  return sectionsOf(c, steps, null).map((section) => {
    const step = section.steps.find((s): s is GroupStep => s.kind === 'group') ?? null;
    const subjects = new Map<string, Subject>();
    for (const s of section.steps) {
      if (s.kind !== 'fields') continue;
      const entity = assessment.entities.find((e) => e.id === s.unit && e.kind !== 'taxpayer') ?? null;
      const n = Number(s.id.split(':')[3] ?? 0);
      const repeat = s.questions.find((q) => q.repeat)?.repeat;
      const first = s.questions[0];
      const item = n > 0 && repeat && first ? { key: first.key.slice(0, first.key.lastIndexOf('.') + 1) + repeat, n } : null;
      const key = item ? `${item.key}:${n}` : s.unit;
      const known = subjects.get(key) ?? { key, name: null, entity: item ? null : entity, item, questions: [] };
      if (known.name === null) known.name = item ? `${s.short} ${n}` : entity && labelOf(entity, assessment.entities);
      known.questions.push(...s.questions.filter((q) => q.lasting && c.values[q.key] !== undefined));
      subjects.set(key, known);
    }
    const person = assessment.filing === 'joint' ? assessment.entities.find((e) => e.id === section.owner) : undefined;
    return {
      key: section.key,
      group: section.group,
      owner: section.owner,
      person: person ? labelOf(person, assessment.entities) : null,
      step,
      chosen: step ? step.topics.filter((topic) => isChosen(c, topic, step.owner)) : [],
      subjects: [...subjects.values()].filter((s) => s.questions.length > 0 || s.entity !== null),
    };
  });
}

export const isEmpty = (area: Area): boolean => area.chosen.length === 0 && area.subjects.length === 0;

/** The answers of one area after a change; an error keeps everything as it was. */
export function areaChanges(c: Case, area: Area, chosen: string[], drafts: Drafts): { changes: Changes; errors: Record<string, string> } {
  const questions = area.subjects.flatMap((s) => s.questions);
  const { changes, errors } = collect(questions, drafts, c.values, 'later');
  const tiles: Changes = area.step ? groupChanges(c, area.step, chosen) : {};
  // Only what was changed counts as an own answer, and what goes with a tile is not written again.
  const before = draftsOf(questions, c.values);
  const left = Object.entries(changes).filter(([key]) => drafts[key] !== before[key] && tiles.facts?.[key] === undefined && !tiles.remove?.includes(key.split('.')[1] ?? ''));
  return { changes: together(tiles, factChanges(c, Object.fromEntries(left))), errors };
}

/** Something that is over: an employer, a child, an entry of a list. */
export function removal(c: Case, subject: Subject): Changes {
  if (subject.item) return { remove_items: [subject.item] };
  const { entity } = subject;
  if (!entity) return {};
  const { interview, entities } = c.assessment;
  if (entity.kind === 'child') return { remove: [entity.id], interview: { ...interview, children: Math.max(0, childCount(c.assessment) - 1) } };
  const owner = entity.taxpayer_id ?? HOUSEHOLD;
  const last = !entities.some((e) => e.id !== entity.id && e.taxpayer_id === owner && e.source_kind === entity.source_kind);
  const kind = entity.source_kind === 'self_employed' ? 'business' : entity.source_kind;
  const tile = c.catalogue.topics.find((topic) => topic.source !== null && topic.source === kind);
  if (!last || !tile) return { remove: [entity.id] };
  // Without its last employer the tile would ask for a new one.
  return { remove: [entity.id], interview: { ...interview, topics: { ...interview.topics, [owner]: { ...interview.topics?.[owner], [tile.id]: false } } } };
}

/** Everything is right: the tiles of all areas count as answered, and the check does not come back. */
export function confirmation(c: Case, areas: Area[]): Changes {
  let current = c;
  const parts: Changes[] = [];
  for (const { step, chosen } of areas) {
    if (!step) continue;
    const changes = groupChanges(current, step, chosen.map((topic) => topic.id));
    current = { ...current, assessment: { ...current.assessment, interview: changes.interview ?? current.assessment.interview } };
    parts.push(changes);
  }
  return together(...parts, { interview: withSeen(current.assessment.interview, CHECK.id) });
}
