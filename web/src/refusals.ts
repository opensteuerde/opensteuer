// Why a case is refused: the texts come from the catalogue area of the server, this file only decides
// what they are about and which step leads to the answer.

import { stepPath } from './flow/names';
import { unsupportedTopics, type Case, type Step } from './plan';
import { entryName, labelOf, questionLink, questionOfKey } from './questions';
import { t } from './texts';
import type { Assessment, Catalogue, Refusal } from './types';

/** Tiles without a rule and the refusals of the engine; what the person can correct comes first. */
export function refusalsOf(c: Case): Refusal[] {
  const topics = unsupportedTopics(c).map(
    (topic): Refusal => ({ code: topic.id, kind: 'not_covered', title: topic.label, text: topic.reason ?? '', action: t.refusal.topicAction, key: null, entity: null, item: null }),
  );
  const all = [...topics, ...(c.result?.unsupported ?? [])];
  return [...all.filter((r) => r.kind === 'entries'), ...all.filter((r) => r.kind !== 'entries')];
}

/** Every refusal can be solved by correcting an answer. */
export const onlyEntries = (refusals: Refusal[]) => refusals.length > 0 && refusals.every((r) => r.kind === 'entries');

/** Address of the step with the answer, or null if no step asks for it. */
export function refusalLink(id: number, steps: Step[], catalogue: Catalogue, { key }: Refusal): string | null {
  if (!key) return null;
  const question = questionOfKey(catalogue.questions, key, [], false);
  if (question && steps.some((s) => s.kind === 'fields' && s.questions.some((q) => q.key === key))) return questionLink(id, question);
  const list = steps.find((s) => s.kind === 'fields' && s.lists.some((l) => l.countKey === key));
  return list ? stepPath(id, list) : null;
}

/** Employer, child or person, number of the entry and field, as far as the engine names them. */
export function refusalAbout({ entities, filing }: Assessment, catalogue: Catalogue, values: Case['values'], { key, entity, item }: Refusal): string {
  const owner = entities.find((e) => e.id === entity);
  const named = owner && (owner.kind !== 'taxpayer' || filing === 'joint') ? labelOf(owner, entities) : null;
  const field = key ? questionOfKey(catalogue.questions, key, entities, false)?.text?.label : null;
  return [named, item === null ? null : ((key && entryName(catalogue.questions, key, values)) || t.refusal.item(item)), field].filter(Boolean).join(', ');
}
