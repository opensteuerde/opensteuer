// Works out what a step stores; `useStore` sends it in one request. Only answers the user gave are stored.

import { factKeysOfTopic, HOUSEHOLD, sourceMatches, sourcesOfTopic, topicIdOf, type Case, type GroupStep, type NewSource } from './plan';
import type { Changes, Entity, Interview, Topic } from './types';

/** Several changes as one; for the same fact the last one counts. */
export function together(...parts: Changes[]): Changes {
  return {
    add: parts.flatMap((p) => p.add ?? []),
    facts: Object.assign({}, ...parts.map((p) => p.facts)) as Changes['facts'],
    spoken: parts.flatMap((p) => p.spoken ?? []),
    addresses: Object.assign({}, ...parts.map((p) => p.addresses)) as Changes['addresses'],
    remove: parts.flatMap((p) => p.remove ?? []),
    remove_items: parts.flatMap((p) => p.remove_items ?? []),
    interview: parts.map((p) => p.interview).filter(Boolean).pop(),
  };
}

/** The tiles that are only offered because of one of these. */
const openedBy = (topics: Topic[], gone: Topic[]) => topics.filter((t) => gone.some((g) => g.id === t.requires && g.entity === t.entity));

/** Topics that were selected before and are no longer, together with what would be deleted. */
export function droppedTopics(c: Case, step: GroupStep, chosen: string[]): { topic: Topic; keys: string[]; sources: string[] }[] {
  const gone = step.topics.filter((topic) => !chosen.includes(topic.id));
  return [...gone, ...openedBy(c.catalogue.topics, gone)]
    .map((topic) => ({
      topic,
      keys: factKeysOfTopic(c, topic, step.owner),
      sources: sourcesOfTopic(c.assessment, topic, step.owner).map((s) => s.id),
    }))
    .filter((d) => d.keys.length > 0 || d.sources.length > 0);
}

export const withSeen = (interview: Interview, step: string): Interview => ({
  ...interview,
  seen: [...new Set([...(interview.seen ?? []), step])],
});

/** Switches a tile on for one person, as if it had been chosen. */
export const withTopic = (interview: Interview, owner: string, topic: string): Interview => ({
  ...interview,
  topics: { ...interview.topics, [owner]: { ...interview.topics?.[owner], [topic]: true } },
});

export function withTopics(interview: Interview, step: GroupStep, chosen: string[], topics: Topic[]): Interview {
  const choices = Object.fromEntries(step.topics.map((t) => [t.id, chosen.includes(t.id)]));
  const before = interview.topics?.[step.owner] ?? {};
  // Without the tile that opens them, the tiles behind it are no longer chosen either.
  for (const topic of openedBy(topics, step.topics.filter((t) => !chosen.includes(t.id)))) if (before[topic.id]) choices[topic.id] = false;
  return withSeen(
    { ...interview, topics: { ...interview.topics, [step.owner]: { ...before, ...choices } } },
    step.id,
  );
}

export function groupChanges(c: Case, step: GroupStep, chosen: string[]): Changes {
  const facts: Changes['facts'] = {};
  const dropped = droppedTopics(c, step, chosen);
  const remove = dropped.flatMap((d) => d.sources);
  // The answers about a source go with it.
  for (const key of dropped.flatMap((d) => d.keys)) if (!remove.includes(key.split('.')[1] ?? '')) facts[key] = null;
  // A tile such as "Schwerbehinderung" is itself the yes to the matching question about the person.
  for (const topic of step.topics.filter((t) => chosen.includes(t.id))) {
    for (const pattern of confirmed(c, topic, 'household')) facts[pattern.key] = true;
    for (const pattern of confirmed(c, topic, 'taxpayer')) facts[pattern.key.replace('{taxpayer}', step.owner)] = true;
    // The employer or property may exist already; with several, each of them is asked instead.
    for (const pattern of confirmed(c, topic, 'source')) {
      const sources = c.assessment.entities.filter((e) => e.kind === 'source' && (topic.entity === 'household' || e.taxpayer_id === step.owner) && sourceMatches(pattern, e) && topicIdOf(c.catalogue.topics, pattern, e) === topic.id);
      if (sources.length === 1) facts[pattern.key.replace('{source}', sources[0]?.id ?? '')] = true;
    }
  }
  return { ...factChanges(c, facts), remove, interview: withTopics(c.assessment.interview, step, chosen, c.catalogue.topics) };
}

/** The questions a tile answers with yes by being chosen. */
function confirmed(c: Case, topic: Topic, entity: 'taxpayer' | 'source' | 'household') {
  return c.catalogue.questions.filter((q) => q.entity === entity && q.topic === (topic.reuses ?? topic.id) && topic.confirms.includes(q.key.split('.').pop() as string));
}

/**
 * Creates an employer, pension, business or property. With the first one the chosen tiles that answer
 * a question by themselves are stored for it; with several, each of them is asked.
 */
export function sourceChanges(c: Case, source: NewSource, name: string): Changes {
  const add = [{ kind: 'source' as const, id: source.id, taxpayer_id: source.owner, source_kind: source.kind, label: name.trim() || null }];
  const others = c.assessment.entities.filter((e) => e.source_kind === source.kind);
  const facts: Changes['facts'] = {};
  const created: Entity = { id: source.id, kind: 'source', label: null, taxpayer_id: source.owner, source_kind: source.kind };
  for (const topic of c.catalogue.topics.filter((t) => c.assessment.interview.topics?.[t.entity === 'household' ? HOUSEHOLD : source.owner]?.[t.id] === true)) {
    if (others.some((e) => topic.entity === 'household' || e.taxpayer_id === source.owner)) continue;
    for (const pattern of confirmed(c, topic, 'source').filter((q) => sourceMatches(q, created) && topicIdOf(c.catalogue.topics, q, created) === topic.id)) facts[pattern.key.replace('{source}', source.id)] = true;
  }
  return { add, facts };
}

/** The values that differ from what is stored; an emptied field removes its value. */
export function factChanges(c: Case, values: Record<string, boolean | string | null>): Changes {
  return { facts: Object.fromEntries(Object.entries(values).filter(([key, value]) => (value === null ? c.values[key] !== undefined : c.values[key] !== value))) };
}
