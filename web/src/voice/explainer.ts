// "Warum fragst du das?" and "Was heißt das?" while a question waits. The answers are the checked texts of the app; anything
// else goes to the assistant with all its rules (assistant/conversation.ts), and what it may not do is said.

import { cancelPending, exchangeAfter, submit } from '../assistant/conversation';
import type { Term } from '../explain/api';
import { piecesOf, termOfQuestion } from '../explain/match';
import type { Question } from '../types';
import { phrases } from './phrases';
import { say } from './texts';

export type Doubt = 'why' | 'meaning' | 'other';

/** What somebody wants to know instead of answering; null for anything else. */
export function readDoubt(text: string): Doubt | null {
  const said = text.trim().toLowerCase().replace(/^(äh+m?|hm+|und|aber|moment|warte|batzi)[ ,]+/, '');
  if (/\d/.test(said)) return null;
  if (/^(warum|wieso|weshalb|wozu)(?!\p{L})/u.test(said)) return 'why';
  if (/^was (heißt|heisst|bedeutet|ist|sind|meinst)(?!\p{L})|^erklär/u.test(said)) return 'meaning';
  return null;
}

/** Any other question; only asked for once the sentence was no answer. */
export const isQuestion = (text: string) =>
  /\?\s*$/.test(text) || /^(und |aber )?(zählt|zählen|muss|darf|kann|gilt|gelten|gehört|gehören|brauche|wo|wie|wann|wer|welche[rsnm]?|was|ob)(?!\p{L}).* .*/iu.test(text.trim());

/** Only so much is read aloud; the rest stands where it came from. */
export function shortened(text: string, words = 45): string {
  const sentences = text.replace(/[*_#`>]|\[(\d+)\]/g, '').replace(/\s+/g, ' ').trim().match(/.+?(?:[.!?](?=\s+\p{Lu}|$)|$)/gu) ?? [];
  let short = '';
  for (const sentence of sentences) {
    if (short && `${short} ${sentence}`.split(' ').length > words) return `${short} ${phrases.more}`;
    short = `${short} ${sentence.trim()}`.trim();
  }
  return short;
}

export interface Known {
  year: number;
  /** The case; null before there is one. */
  id: number | null;
  terms: Term[];
}

export async function explain(doubt: Doubt, text: string, question: Question | null, { year, id, terms }: Known): Promise<string> {
  const help = question?.text?.help || question?.text?.hint || '';
  if (doubt === 'why') return shortened(help) || say.noHelp;
  if (doubt === 'meaning') {
    const named = piecesOf(text, terms).find((piece) => typeof piece !== 'string');
    const term = named && typeof named !== 'string' ? terms.find((t) => t.id === named.id) : question && termOfQuestion(terms, question);
    return shortened(term ? `${term.what}` : help) || say.noHelp;
  }
  await submit(id, { year, assessment_id: id ?? undefined, question_key: question?.key, message: text.slice(0, 500) });
  const answer = exchangeAfter(id, text.slice(0, 500));
  if (answer) return shortened(answer.text || answer.passages[0]?.body || '') || phrases.askThere;
  // Its first question to a new recipient needs a yes that is read, not heard.
  cancelPending(id);
  return phrases.askThere;
}
