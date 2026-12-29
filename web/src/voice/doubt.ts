// When a sentence that reads well may still mean something else: somebody else's number, another year, a guess. Such an answer
// is asked about, with and without a model.

import type { Question } from '../types';
import { BREAK, readInteger, unitOf, wordsOf } from './numbers';

const DOUBTFUL =
  /^(frau|mann|partner(in)?|freund(in)?|kolleg(e|in|en)|chef(in)?|bruder|schwester|vater|mutter|eltern|sohn|tochter|nachbar(in)?|er|sie|wir|unsere?|leute|früher|damals|vorher|seit|inzwischen|mittlerweile|letztes|nächstes|vielleicht|eventuell|wahrscheinlich|vermutlich|glaube?|schätze|denke|wenn|falls|wäre|hätte|würde)$/;

/** Whether an answer to this question has to be asked about, however well it was heard. */
export function isDoubtful(question: Question, text: string): boolean {
  const words = wordsOf(text);
  // "Nein, 20 Kilometer" to a yes or no is about something else.
  if (question.type === 'yes_no') return words.some((w) => /^\d/.test(w) || (readInteger(w) !== null && !/^ein/.test(w)));
  return (question.type === 'number' || question.type === 'amount') && words.some((w) => DOUBTFUL.test(w));
}

const EMPTY =
  /^(ich|es|das|des|da|dort|der|die|den|dem|ein|eine|einen|einer|meine?[nrm]?|mir|mich|bin|ist|sind|war|waren|habe?|hatte|gewesen|fahre?|gefahren|gearbeitet|bezahlt|gezahlt|ausgegeben|gekostet|kostet|zur|zum|zu|von|vom|bis|in|im|an|am|auf|für|mit|und|also|ja|nein|so|etwa|ungefähr|circa|ca|rund|genau|insgesamt|ganze?n?|äh+m?|öh+m?|hm+|halt|eben|naja|na|mal|dann|jetzt|glaub|gut|okay|ok|bitte|noch|nur|jahr|jahre|tage?n?|arbeit|weg)$/;

/** How many words of a sentence neither belong to the questions nor mean nothing: they may say more than the rules read. */
export function leftOver(text: string, questions: Question[]): number {
  const known = questions.flatMap((q) => wordsOf(`${q.text?.label ?? ''} ${q.text?.question ?? ''}`)).filter((w) => w.length > 3);
  const belongs = (word: string) => known.some((k) => k === word || (word.length > 4 && (k.startsWith(word.slice(0, -2)) || word.startsWith(k.slice(0, Math.max(5, k.length - 2))))));
  return wordsOf(text).filter((w) => w !== BREAK && !EMPTY.test(w) && !/^\d/.test(w) && readInteger(w) === null && unitOf(w) === null && !belongs(w)).length;
}
