// The questions of the flow as the stage asks them. Order, checks and saving stay with the flow (flow/FieldsView.tsx).

import type { Drafts } from '../flow/drafts';
import type { Draft } from '../flow/QuestionField';
import { isBlank } from '../flow/drafts';
import { t } from '../texts';
import type { Question } from '../types';
import { isDoubtful } from './doubt';
import { phrases } from './phrases';
import { aloud, readBack, type Shown } from './readback';
import type { Ask } from './Stage';
import { say, v } from './texts';
import { readChoice, readCommand, readName, readSeveral, readYesNo, questionNamed, understand, type Option, type Reading } from './understand';

type Wishes<A> = Pick<Ask<A>, 'onAnswer' | 'onCommand' | 'goTo'>;

/** Several values as one sentence; the names only where the units do not tell them apart. */
function together(all: Shown[]): string {
  const units = all.map((s) => /^\d[\d.,]* (\p{L}+)$/u.exec(s.text)?.[1]);
  if (all.length > 1 && !units.includes(undefined) && new Set(units).size === all.length) return all.map((s) => aloud(s.text)).join(' und ');
  // What stands in brackets is for the eye.
  return all.map((s) => `${s.label.replace(/ \(.*?\)/g, '')}: ${aloud(s.text)}`).join(', ');
}

/** What a model adds to a question: further answers in the same sentence. */
export interface Telling {
  /** Open questions of later steps a sentence may answer as well. */
  area: Question[];
  think: NonNullable<Ask<Drafts>['think']>;
}

const shownOf = (questions: Question[], answer: Drafts): Shown[] =>
  questions.filter((q) => q.key in answer).map((q) => ({ label: q.text?.label ?? '', text: readBack(q, answer[q.key]) }));

/** More than that is a list to search, not to read. */
const MAX_SHOWN = 17;

/**
 * One question of the plan; `open` are the questions of the step, for a second value in the same sentence. With `typed` the
 * answer stays off the microphone.
 */
export function askQuestion(question: Question, open: Question[], drafts: Drafts, year: number, wishes: Wishes<Drafts> & Pick<Ask<Drafts>, 'keep' | 'goOn' | 'correct'>, typed?: (draft: Draft) => void, telling?: Telling): Ask<Drafts> {
  const others = open.filter((q) => q.key !== question.key);
  const known = [...open, ...(telling?.area ?? [])];
  const shown = (answer: Drafts) => shownOf(known, answer);
  const now = drafts[question.key];
  const none = question.options.some((o) => o.value === 'none');
  const listed = question.options.filter((o) => o.value !== 'none');
  return {
    ...wishes,
    id: question.key,
    question: question.text?.question ?? question.key,
    hint: question.text?.hint,
    help: question.text?.help,
    about: question,
    typed: typed && { question, take: typed },
    many: (answer) => Object.keys(answer).length > 1,
    without(answer, words) {
      const wrong = questionNamed(words, known.filter((q) => q.key in answer));
      return wrong && Object.fromEntries(Object.entries(answer).filter(([key]) => key !== wrong.key));
    },
    yesNo: question.type === 'yes_no',
    understand(text, offered) {
      // "Nein, 180" to a value of another question is about that one.
      const about = offered && !(question.key in offered) ? known.filter((q) => q.key in offered) : [question];
      const [only] = about;
      if (only && about.length === 1) return understand(only, only === question ? others : [], text, year);
      const command = readCommand(text);
      return command ? { kind: 'command', command } : { kind: 'unclear', say: say.oneNumber };
    },
    think: telling?.think,
    doubtful: (text) => isDoubtful(question, text),
    fulfils: (answer) => question.key in answer,
    show: shown,
    aloud: (answer) => {
      const all = shown(answer);
      return all.length === 1 && question.key in answer ? aloud(all[0]?.text ?? '') : together(all);
    },
    before: isBlank(now) ? null : readBack(question, now),
    options: typed
      ? undefined
      : question.type === 'yes_no'
        ? [true, false].map((yes) => ({ label: yes ? t.yes : t.no, answer: { [question.key]: yes }, chosen: now === yes }))
        : question.type === 'choice' && question.options.length <= MAX_SHOWN
          ? question.options.map((o) => ({ label: o.label, answer: { [question.key]: o.value }, chosen: now === o.value }))
          : undefined,
    several:
      question.type === 'checks' && !typed
        ? {
            options: listed,
            chosen: typeof now === 'string' ? now.split(',').filter((x) => x && x !== 'none') : [],
            take: (values) => ({ [question.key]: listed.map((o) => o.value).filter((x) => values.includes(x)).join(',') || (none ? 'none' : '') }),
          }
        : undefined,
  };
}

/** The beginning of a step: tell freely, and only what is missing is asked afterwards. */
export function askInvitation(step: { id: string; screen: string; title: string }, open: Question[], wishes: Wishes<Drafts> & Pick<Ask<Drafts>, 'keep' | 'goOn'>, { area, think }: Telling): Ask<Drafts> {
  const shown = (answer: Drafts) => shownOf([...open, ...area], answer);
  return {
    ...wishes,
    id: `invitation:${step.id}`,
    question: phrases.invitations[step.screen] ?? phrases.invitation(step.title),
    hint: phrases.helps(open.map((q) => (q.text?.label ?? '').replace(/ \(.*?\)/g, '')).join(', ')),
    many: (answer) => Object.keys(answer).length > 1,
    understand(text): Reading {
      const command = readCommand(text);
      return command ? { kind: 'command', command } : { kind: 'unclear', say: say.needNumber };
    },
    think,
    show: shown,
    aloud: (answer) => together(shown(answer)),
  };
}

/** The name of a person, child or employer. `typed`: long or not for the service that listens. */
export function askName(asked: Question, label: string, now: string, { typed, speaks }: { typed: boolean; speaks: boolean }, wishes: Wishes<string>): Ask<string> {
  return {
    ...wishes,
    id: asked.key,
    question: asked.text?.question ?? label,
    typed: typed ? { question: asked, take: (name) => wishes.onAnswer(String(name).trim()) } : undefined,
    understand: (text) => {
      const command = readCommand(text);
      if (command) return { kind: 'command', command };
      const name = readName(text);
      return name ? { kind: 'answer', answer: name } : { kind: 'unclear', say: say.needName };
    },
    // A service that reads aloud gets no names.
    aloud: (name) => (speaks ? name : ''),
    show: (name) => [{ label, text: name }],
    before: now || null,
  };
}

/** A question for a name, which the plan does not have. */
export const nameQuestion = (key: string, question: string): Question => ({
  key, pattern: key, type: 'text', section: 'names', entity: 'household', required: true, default: null, whole: false, min: null, max: null, options: [], screen: 'names', topic: null, problem: null,
  text: { label: question, question, help: '', where_to_find: '', form: '' },
});

/** A yes or no that belongs to the flow and not to the plan. */
export function askWhether(id: string, question: string, wishes: Wishes<boolean>): Ask<boolean> {
  return {
    ...wishes,
    id,
    question,
    yesNo: true,
    understand: (text): Reading<boolean> => {
      const command = readCommand(text);
      if (command) return { kind: 'command', command };
      const yes = readYesNo(text);
      return yes === null ? { kind: 'unclear', say: say.needYesNo } : { kind: 'answer', answer: yes };
    },
    aloud: (yes) => (yes ? t.yes : t.no),
    show: (yes) => [{ label: question, text: yes ? t.yes : t.no }],
    options: [true, false].map((yes) => ({ label: yes ? t.yes : t.no, answer: yes })),
  };
}

/** The tiles of one area. What was chosen before stays; only a tap takes something away. */
export function askTopics(id: string, question: string, topics: Option[], chosen: string[], wishes: Wishes<string[]>): Ask<string[]> {
  const labels = (values: string[]) => topics.filter((o) => values.includes(o.value)).map((o) => o.label).join(', ') || say.noneOfIt;
  return {
    ...wishes,
    id,
    question,
    hint: say.whichApply,
    understand: (text) => {
      const command = readCommand(text);
      if (command) return { kind: 'command', command };
      const found = readSeveral(topics, text);
      if (!found) return { kind: 'unclear', say: readChoice(topics, text) === 'several' ? say.severalChoices : say.needChoice };
      // "Nein" and "fertig" add nothing; only "nichts davon" takes back what was chosen before.
      const cleared = found.length === 0 && /\b(nichts|keine?[sr]?) (davon|von)\b/i.test(text);
      return { kind: 'answer', answer: cleared ? [] : [...new Set([...chosen, ...found])] };
    },
    aloud: labels,
    many: (values) => values.length > 1,
    show: (values) => [{ label: question, text: labels(values) }],
    several: { options: topics.map(({ value, label, more }) => ({ value, label, hint: more })), chosen, take: (values) => values },
  };
}

export const listQuestion = (screen: string, count: number) => (count > 0 ? v.listMore : (v.lists[screen] ?? `${t.step.addItem[screen]}?`));
