// Which open questions the chat asks itself, and which it leaves to their page.

import { labelOf, matchKey, questionOfKey } from '../../questions';
import type { Assessment, Catalogue, Question } from '../../types';

/** Papers to photograph, tables, and steps with a helper of their own. */
const OWN_PAGE = /^(cert_|commute$|route$|travel|company_car)/;

export interface Turn {
  /** The first key of the page, or the question itself. */
  key: string;
  /** Null for what is easier on its own page. */
  question: Question | null;
  /** The page or whose question it is. */
  title: string;
  keys: string[];
}

function isPlain(catalogue: Catalogue, question: Question): boolean {
  const name = question.key.slice(question.key.lastIndexOf('.') + 1);
  const counts = catalogue.questions.some((q) => q.repeat === name);
  return !counts && !question.repeat && question.type !== 'days' && !OWN_PAGE.test(question.screen);
}

/** Named only where somebody could be mixed up. */
function about(assessment: Assessment, ids: Record<string, string>): string {
  const { entities } = assessment;
  const source = entities.find((e) => e.id === ids.source);
  const owner = source && entities.filter((e) => e.kind === 'taxpayer').length > 1 ? entities.find((e) => e.id === source.taxpayer_id) : undefined;
  const several = source && entities.filter((e) => e.kind === 'source').length > 1;
  return [owner, several ? source : undefined].flatMap((entity) => (entity ? [labelOf(entity, entities)] : [])).join(', ');
}

/** The questions in their order. What belongs to one page of its own is one turn. */
export function turnsOf(catalogue: Catalogue, assessment: Assessment, keys: string[]): Turn[] {
  const turns = new Map<string, Turn>();
  for (const key of keys) {
    const question = questionOfKey(catalogue.questions, key, assessment.entities, assessment.filing === 'joint');
    if (!question) continue;
    const ids = matchKey(catalogue.questions, key)?.ids ?? {};
    const whose = about(assessment, ids);
    if (isPlain(catalogue, question)) {
      turns.set(key, { key, question, title: whose, keys: [key] });
      continue;
    }
    const page = `${question.screen}:${ids.source ?? ids.child ?? ids.taxpayer ?? ''}`;
    const known = turns.get(page);
    if (known) known.keys.push(key);
    else {
      const screen = catalogue.screens.find((s) => s.id === question.screen);
      turns.set(page, { key, question: null, title: [screen?.short ?? screen?.title ?? question.text?.label, whose].filter(Boolean).join(', '), keys: [key] });
    }
  }
  return [...turns.values()];
}
