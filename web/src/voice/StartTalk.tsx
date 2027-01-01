// The first questions of a new case, spoken. The page (pages/Start.tsx) keeps the answers and creates the case.

import { useState } from 'react';
import type { Drafts } from '../flow/drafts';
import { isBlank } from '../flow/drafts';
import { t } from '../texts';
import type { Question } from '../types';
import { askName, askQuestion } from './asks';
import { useVoiceMode } from './mode';
import { Stage } from './Stage';
import { questionNamed } from './understand';
import { v } from './texts';

interface Props {
  year: number;
  years: number[];
  /** What the page knows so far, by `year`, `name`, `birth`, `filing`, `partner`, `children`, `church` and `state`. */
  drafts: Drafts;
  /** The questions answered so far. The page keeps them: another year loads anew and takes this view away. */
  done: string[];
  onAnswered: (keys: string[]) => void;
  birth: Question | undefined;
  church: Question | undefined;
  state: Question | undefined;
  busy: boolean;
  failure: string | null;
  onChange: (key: string, value: Drafts[string], spoken: boolean) => void;
  onDone: () => void;
  onBack: () => void;
}

const simple = (key: string, type: Question['type'], question: string, over: Partial<Question> = {}): Question => ({
  key, pattern: key, type, section: 'about', entity: 'household', required: true, default: null, whole: false, min: null, max: null, options: [], screen: 'about', topic: null, problem: null,
  text: { label: question, question, help: '', where_to_find: '', form: '' }, ...over,
});

export function StartTalk({ year, years, drafts, done, onAnswered, birth, church, state, busy, failure, onChange, onDone, onBack }: Props) {
  const mode = useVoiceMode();
  /** The question somebody wanted to skip although the case needs it. */
  const [needed, setNeeded] = useState<string | null>(null);
  if (!mode) return null;
  const choices = (['single', 'joint', 'separate'] as const).map((value) => ({ value, ...t.who.filingChoices[value], more: v.filing[value] }));
  const filing = simple('filing', 'choice', t.who.ask.filing.question, { options: choices });
  if (filing.text) filing.text.help = choices.map(({ label, hint }) => `${label}: ${hint}.`).join(' ');
  const all = [
    simple('year', 'choice', t.who.ask.year.question, { options: years.map((y) => ({ value: String(y), label: String(y) })) }),
    simple('name', 'text', v.first.name),
    ...(birth ? [{ ...birth, key: 'birth' }] : []),
    filing,
    ...(drafts.filing === 'joint' ? [simple('partner', 'text', v.first.partner)] : []),
    simple('children', 'number', t.who.ask.children.question, { whole: true, min: '0', max: '4' }),
    ...(church ? [{ ...church, key: 'church' }] : []),
    ...(drafts.church === true && state ? [{ ...state, key: 'state' }] : []),
  ];
  const current = all.find((q) => !done.includes(q.key));
  const asked = current ?? (all[all.length - 1] as Question);
  const place = all.indexOf(asked);

  /** The answers of one sentence; the last one creates the case. */
  const take = (answer: Drafts, spoken: boolean) => {
    for (const [key, value] of Object.entries(answer)) onChange(key, value, spoken);
    leave([...done, ...Object.keys(answer)], { ...drafts, ...answer });
  };
  const leave = (now: string[], known: Drafts) => {
    onAnswered(now);
    setNeeded(null);
    const left = all.some((q) => !now.includes(q.key)) || (known.filing === 'joint' && !now.includes('partner')) || (known.church === true && state !== undefined && !now.includes('state'));
    if (!left) onDone();
  };
  const reopen = (key: string) => onAnswered(all.slice(0, all.findIndex((q) => q.key === key)).map((q) => q.key));
  const onCommand = (wish: string) => {
    if (wish === 'type') return mode.stop();
    if (wish === 'back') return place > 0 ? reopen((all[place - 1] as Question).key) : onBack();
    // The case cannot be created without these.
    if (['name', 'filing', 'partner', 'children'].includes(asked.key)) return setNeeded(asked.key);
    leave([...done, asked.key], drafts);
  };
  const goTo = (words: string[]) => {
    const found = questionNamed(words, all.slice(0, place + 1));
    return found ? () => reopen(found.key) : null;
  };
  // The rules for private questions know the names of the catalogue, not the short ones of this page.
  const typed = asked.type === 'text' ? !mode.hears : !mode.mayAsk(asked);
  const failed = failure ?? (needed === asked.key ? v.first.needed : null);
  const stage = { name: t.groupNames.about as string, group: 'about', busy, failure: failed };
  if (asked.type === 'text') {
    const label = t.who.ask[asked.key === 'name' ? 'name' : 'partner'].label;
    return <Stage ask={askName(asked, label, String(drafts[asked.key] ?? ''), { typed, speaks: mode.speaks }, { onAnswer: (name) => take({ [asked.key]: name }, false), onCommand, goTo })} {...stage} />;
  }
  const now = isBlank(drafts[asked.key]) ? {} : { [asked.key]: drafts[asked.key] };
  return <Stage ask={askQuestion(asked, [asked], now, year, { onAnswer: (answer) => take(answer, true), onCommand, goTo }, typed ? (draft) => take({ [asked.key]: draft }, false) : undefined)} {...stage} />;
}
