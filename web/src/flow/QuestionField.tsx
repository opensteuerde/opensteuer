import { useId, useState, type ReactNode } from 'react';
import { useExplain } from '../explain/context';
import { termOfQuestion } from '../explain/match';
import { ExplainButton, Terms } from '../explain/Terms';
import { t } from '../texts';
import type { Question } from '../types';
import { Button, ChoiceGroup, Field, TextInput } from '../ui';
import { typedDate } from '../ui/typing';
import { PlaceSelect } from './PlaceSelect';
import type { Reminder } from './reminder';

export type Draft = boolean | string | undefined;

const MAX_CHIPS = 8;
/** Up to this many letters an answer fits into the slim control at the end of a row. */
const SHORT = 12;
/** Last point of every check list. */
export const NONE = 'none';

export const YES_NO = [
  { value: true, label: t.yes },
  { value: false, label: t.no },
];

const MONTHS = t.commute.months.map((name, i) => ({ value: String(i + 1), label: name.slice(0, 3), name }));

/** Ticks or unticks one point of a check list; "nothing of this" and the points exclude each other. */
export function toggled(options: Question['options'], value: Draft, option: string): Draft {
  const before = typeof value === 'string' && value ? value.split(',') : [];
  const after = before.includes(option) ? before.filter((v) => v !== option) : option === NONE ? [NONE] : [...before.filter((v) => v !== NONE), option];
  return options.map((o) => o.value).filter((v) => after.includes(v)).join(',') || undefined;
}

/** Answered by tapping one of a few buttons. */
export const isTapped = (question: Question) => question.type === 'yes_no' || question.month === true || (question.type === 'choice' && !question.places && question.options.length <= MAX_CHIPS);

interface Props {
  question: Question;
  /** The step asks only this: the heading already says it, so the field needs no visible label. */
  single: boolean;
  /** Asked alone among the answers given before: the question itself is large, a tap is the answer. */
  large?: boolean;
  value: Draft;
  error: string | undefined;
  disabled?: boolean;
  /** Said below the label where a step mixes required and optional questions. */
  optional?: boolean;
  /** What another year said, and the button that takes it. */
  reminder?: Reminder;
  /** Takes the place of the plain input. */
  control?: ReactNode;
  onChange: (value: Draft) => void;
}

function CertificateLabel({ text, no }: { text: string; no: string }) {
  return (
    <>
      {text} <span className="sr-only">(Nr. {no})</span>
    </>
  );
}

export function QuestionField({ question, single, large = false, value, error, disabled, optional = false, reminder, control: given, onChange }: Props) {
  const id = useId();
  const text = question.text;
  // Without a short line under the question the explanation is there from the start.
  const [open, setOpen] = useState(large && !text?.hint && !!text?.help);
  const label = text?.label ?? question.key;
  const term = termOfQuestion(useExplain().terms, question);
  const amount = question.type === 'amount';
  const chips = isTapped(question);
  // Short codes such as the tax class fit into one row.
  const codes = chips && question.options.length > 5 && question.options.every((o) => o.value.length <= 2);
  const checks = question.type === 'checks';
  const long = given !== undefined || checks || (chips && question.type === 'choice' && !codes && ((question.options.length > 3 && question.options.some((o) => o.label.length > 4)) || question.options.some((o) => o.label.length > SHORT)));
  // The certificate prints a number in front of each line; the form shows it in the same place.
  const line = /^(.*?) \(Nr\. (\w+)\)$/.exec(label);
  const described = [error ? `${id}-err` : '', open ? `${id}-help` : ''].filter(Boolean).join(' ') || undefined;

  let control;
  if (given !== undefined) {
    control = given;
  } else if (checks) {
    control = (
      <ChoiceGroup
        options={question.options}
        selected={typeof value === 'string' ? value.split(',') : []}
        onToggle={(v) => onChange(toggled(question.options, value, v))}
        labelledBy={`${id}-label`}
        disabled={disabled}
        autoFocusFirst={single || large}
        variant="list"
        className="ui-choices--several"
      />
    );
  } else if (chips) {
    const options =
      question.type === 'yes_no' ? YES_NO : question.month ? MONTHS : question.options.map((o) => (codes ? { value: o.value, label: o.value, name: `${o.value} (${o.label})` } : o));
    control = (
      <ChoiceGroup<boolean | string>
        options={options}
        selected={value === undefined ? [] : [value]}
        // Tapping the chosen answer again takes it back, except where one tap already saves.
        onToggle={(v) => onChange(value === v && !single && !large ? undefined : v)}
        labelledBy={`${id}-label`}
        disabled={disabled}
        autoFocusFirst={single || large}
        variant={long ? 'list' : 'segments'}
        className={question.month ? 'ui-choices--months' : ''}
      />
    );
  } else if (question.places) {
    control = <PlaceSelect id={id} options={question.options} value={typeof value === 'string' ? value : ''} describedBy={described} onChange={onChange} />;
  } else if (question.type === 'choice') {
    control = (
      <select id={id} className="ui-input" value={typeof value === 'string' ? value : ''} aria-describedby={described} onChange={(e) => onChange(e.target.value || undefined)}>
        <option value="">{t.who.chooseState}</option>
        {question.options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    );
  } else {
    control = (
      <TextInput
        id={id}
        unit={amount ? '€' : undefined}
        className={question.type === 'number' ? 'ui-input--number' : ''}
        inputMode={amount ? 'decimal' : question.type === 'number' || question.type === 'date' ? 'numeric' : undefined}
        enterKeyHint="next"
        autoComplete="off"
        placeholder={question.type === 'date' ? 'TT.MM.JJJJ' : undefined}
        value={typeof value === 'string' ? value : ''}
        aria-invalid={error ? true : undefined}
        aria-describedby={described}
        data-autofocus=""
        data-key={question.key}
        onChange={(e) => onChange(question.type === 'date' ? typedDate(typeof value === 'string' ? value : '', e.target.value) : e.target.value)}
      />
    );
  }

  const help = (text?.help || text?.where_to_find || term) && (
    <button type="button" className="help-toggle" aria-expanded={open} aria-controls={`${id}-help`} aria-label={t.step.help(label)} onClick={() => setOpen(!open)}>
      ?
    </button>
  );

  return (
    <div className={`row${long ? ' row--stacked' : ''}${single ? ' row--single' : ''}${large ? ' row--large' : ''}${codes ? ' row--codes' : ''}${question.month ? ' row--months' : ''}${line && !single ? ' row--printed' : ''}`} data-field={question.key} data-line={line?.[2]}>
      <Field
        htmlFor={chips || checks || given !== undefined ? undefined : id}
        labelId={`${id}-label`}
        label={<span className={single ? 'sr-only' : undefined}>{line && !single ? <CertificateLabel text={line[1] as string} no={line[2] as string} /> : (text?.question ?? label)}</span>}
        hint={text?.hint ?? (optional && !large ? t.step.optional : undefined)}
        error={error === t.errors.required ? t.errors.missing(label) : error}
        action={help}
      >
        {control}
      </Field>
      {reminder && (
        <p className="reminder">
          <span>{reminder.text}</span>
          {reminder.draft !== null && (value === undefined || value === '') && (
            <Button variant={reminder.action ? 'secondary' : 'link'} disabled={disabled} aria-label={reminder.action ? `${label}: ${reminder.action}` : t.step.takeNamed(label)} onClick={() => onChange(reminder.draft as string)}>
              {reminder.action ?? t.step.take}
            </Button>
          )}
        </p>
      )}
      {open && (
        <div id={`${id}-help`} className="help">
          {line && !single && <p>{text?.question}</p>}
          {text?.help && (
            <p>
              <Terms text={text.help} own={term?.id} />
            </p>
          )}
          {text?.where_to_find && (
            <p>
              <strong>{t.step.where}</strong> {text.where_to_find}
            </p>
          )}
          {term && (
            <p>
              <ExplainButton term={term} named />
            </p>
          )}
        </div>
      )}
    </div>
  );
}
