/** An answer given on this step: one slim line, a tap opens the question again. */
import { daysOf } from '../car/days';
import { t } from '../texts';
import type { Question } from '../types';
import { Icon } from '../ui';
import { groupedAmount } from '../ui/typing';
import { isBlank } from './drafts';
import type { Draft } from './QuestionField';

export function shownAnswer(question: Question, draft: Draft): string {
  if (typeof draft === 'boolean') return draft ? t.yes : t.no;
  if (isBlank(draft)) return t.step.noAnswer;
  if (question.type === 'days') return t.step.days(daysOf(draft as string).length);
  const chosen = (draft as string).split(',').map((v) => question.options.find((o) => o.value === v)?.label);
  if (question.options.length > 0 && chosen.every(Boolean)) return chosen.join(', ');
  if (question.month) return t.commute.months[Number(draft) - 1] ?? (draft as string);
  return question.type === 'amount' ? `${groupedAmount(draft as string) ?? (draft as string)} €` : (draft as string);
}

export function AnsweredLine({ question, draft, disabled, onOpen }: { question: Question; draft: Draft; disabled: boolean; onOpen: () => void }) {
  const label = question.text?.label ?? question.key;
  const answer = shownAnswer(question, draft);
  return (
    <button type="button" className={`answered${label.length + answer.length > 34 ? ' answered--long' : ''}${isBlank(draft) ? ' answered--blank' : ''}`} data-answered={question.key} disabled={disabled} onClick={onOpen}>
      <Icon name={isBlank(draft) ? 'circle' : 'check'} size={20} />
      <span className="answered-label">{label}</span>
      <strong>{answer}</strong>
      <span className="answered-change">{t.step.change}</span>
    </button>
  );
}
