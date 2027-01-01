// Which saving tips fit a case. The list comes from the server; the conditions are those of the questions.
// Nothing here talks to the server or to React.

import { holds, need } from '../conditions';
import { stepPath } from '../flow/names';
import { toCents } from '../money';
import { HOUSEHOLD, isChosen, type Case, type Step } from '../plan';
import { labelOf, matchKey } from '../questions';
import type { Advice, AdviceReason, Check, Entity, Saving, Topic } from '../types';

export interface Fitting {
  /** `<id>@<owner>`, as in the interview state and in the answer about the worth. */
  key: string;
  advice: Advice;
  owner: string;
  /** Whom it is about, if there are two people. */
  about: string | null;
  group: string;
  /** The step that asks for it; null for the time after this return. */
  to: string | null;
}

const RANK = { high: 0, medium: 1, low: 2 };
const PREFIX = { taxpayer: 'tp', source: 'src', child: 'child' };

const peopleOf = (c: Case) => c.assessment.entities.filter((e) => e.kind === 'taxpayer');

function chosen(c: Case, id: string, owner: string): boolean {
  const topic = c.catalogue.topics.find((t) => t.id === id);
  if (!topic) return false;
  return (owner === HOUSEHOLD ? peopleOf(c).map((p) => p.id) : [owner]).some((o) => isChosen(c, topic, o));
}

/** Entities a condition can be about: the person, their employers and the like, and all children. */
function entitiesOf(c: Case, kind: Entity['kind'], owner: string): Entity[] {
  return c.assessment.entities.filter((e) => e.kind === kind && (owner === HOUSEHOLD || kind === 'child' || (kind === 'taxpayer' ? e.id : e.taxpayer_id) === owner));
}

function fits(c: Case, advice: Advice, owner: string): boolean {
  return (advice.filing.length === 0 || advice.filing.includes(c.assessment.filing)) && applies(c, advice, owner);
}

/** Whether the tiles and answers of a tip or of a reason hold for the person, or for anybody in the household. */
export function applies(c: Case, advice: Pick<AdviceReason, 'with' | 'without' | 'when'>, owner: string): boolean {
  if (advice.with.length > 0 && !advice.with.some((id) => chosen(c, id, owner))) return false;
  if (advice.without.some((id) => chosen(c, id, owner))) return false;
  return advice.when.every((rule) => answerKeys(c, rule, owner).some((key) => holds({ key }, rule, c.values)));
}

/** The answers a condition can be about. */
export const answerKeys = (c: Case, rule: Check, owner: string): string[] =>
  rule.of === 'household' ? [`${HOUSEHOLD}.${rule.when}`] : entitiesOf(c, rule.of, owner).map((e) => `${PREFIX[rule.of as keyof typeof PREFIX]}.${e.id}.${rule.when}`);

/** The tile of the topic, if it can still be chosen; else its question, if that is still open. */
function target(c: Case, steps: Step[], advice: Advice, topic: Topic, owner: string): string | null {
  const { id } = c.assessment;
  if (!isChosen(c, topic, owner)) {
    const step = steps.find((s) => s.kind === 'group' && (topic.entity === 'household' || s.owner === owner || s.owner === HOUSEHOLD) && s.topics.some((t) => t.id === topic.id));
    return step ? `${stepPath(id, step)}&add=${topic.id}` : null;
  }
  if (!advice.question) return null;
  const isOpen = (key: string) => {
    const found = matchKey(c.catalogue.questions, key);
    if (found?.pattern.key !== advice.question || c.values[key] !== undefined) return false;
    const source = c.assessment.entities.find((e) => e.id === found.ids.source);
    return owner === HOUSEHOLD || (source?.taxpayer_id ?? found.ids.taxpayer ?? owner) === owner;
  };
  for (const step of steps) {
    if (step.kind !== 'fields') continue;
    const question = step.questions.find((q) => isOpen(q.key) && need(q, c.values) !== 'hidden');
    if (question) return `/fall/${id}/los?frage=${encodeURIComponent(question.key)}`;
    if (step.lists.some((l) => isOpen(l.countKey))) return stepPath(id, step);
  }
  return null;
}

/** All tips that fit the case, put away or not, in the order of what they usually bring. */
export function fitting(c: Case, steps: Step[], list: Advice[]): Fitting[] {
  const people = peopleOf(c);
  const found: Fitting[] = [];
  for (const advice of [...list].sort((a, b) => RANK[a.worth] - RANK[b.worth])) {
    const topic = c.catalogue.topics.find((t) => t.id === advice.topic);
    if (advice.kind === 'now' && !topic) continue;
    for (const owner of topic?.entity === 'taxpayer' ? people.map((p) => p.id) : [HOUSEHOLD]) {
      if (!fits(c, advice, owner)) continue;
      const to = topic ? target(c, steps, advice, topic, owner) : null;
      if (topic && !to) continue;
      const person = people.length > 1 ? people.find((p) => p.id === owner) : undefined;
      found.push({
        key: `${advice.id}@${owner}`,
        advice,
        owner,
        about: person ? labelOf(person, c.assessment.entities) : null,
        group: topic?.group ?? advice.group ?? 'special',
        to,
      });
    }
  }
  return found;
}

export const isHidden = (c: Case, tip: Fitting) => c.assessment.interview.advice_hidden?.includes(tip.key) ?? false;

/** By worth: what changes nothing at the moment comes last, what counts from the first euro on first. */
export function byWorth(tips: Fitting[], saving: Saving | null): Fitting[] {
  const place = ({ key, advice }: Fitting) => {
    const worth = saving?.worth[key];
    return (worth && toCents(worth.saves) === 0n ? 10 : 0) + 2 * RANK[advice.worth] + (worth?.above ? 1 : 0);
  };
  const sorted = [...tips].sort((a, b) => place(a) - place(b));
  // What fits both people is shown for one of them first.
  const first = (tip: Fitting) => sorted.find((other) => other.advice.id === tip.advice.id) === tip;
  return [...sorted.filter(first), ...sorted.filter((tip) => !first(tip))];
}
