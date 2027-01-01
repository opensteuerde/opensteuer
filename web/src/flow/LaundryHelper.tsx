// What washing work clothes at home costs: a few taps instead of a calculation nobody does by hand.

import { useEffect, useId, useState } from 'react';
import { api } from '../api';
import { formatMoney, formatMoneyPlain } from '../money';
import { t } from '../texts';
import type { LaundryAnswers, PickEntry } from '../types';
import { ChoiceGroup, Field, Fold, TextInput, type Choice } from '../ui';

const text = t.laundry;

interface Props {
  year: number;
  household: number;
  entry: PickEntry;
  missing: boolean;
  disabled?: boolean;
  onChange: (entry: PickEntry) => void;
}

export function LaundryHelper({ year, household, entry, missing, disabled, onChange }: Props) {
  const id = useId();
  const [answers, setAnswers] = useState<LaundryAnswers>(entry.laundry ?? { loads: null, fill: null, wash: 'colour', dryer: 'none', ironing: false, weeks: '44', household: Math.min(Math.max(household, 1), 4) });
  const [failed, setFailed] = useState(false);
  const weeks = /^\d{1,2}$/.test(answers.weeks.trim()) ? Number(answers.weeks.trim()) : 0;
  const ready = answers.loads !== null && answers.fill !== null && weeks >= 1 && weeks <= 52;

  useEffect(() => {
    if (!ready) return;
    let current = true;
    api
      .laundry({ year, loads_per_week: answers.loads as number, fill: answers.fill as 'few' | 'half' | 'full', wash: answers.wash, dryer: answers.dryer, ironing: answers.ironing, weeks, household: answers.household })
      .then((found) => {
        if (!current) return;
        setFailed(false);
        onChange({ amount: formatMoneyPlain(found.amount), per: 'year', laundry: answers });
      })
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
    // Only new answers are worth a new calculation; `onChange` changes with every one of them.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [answers, ready, year, weeks]);

  const ask = <V extends string | number | boolean>(name: keyof LaundryAnswers, options: Choice<V>[]) => (
    <Field labelId={`${id}-${name}`} label={text[name]}>
      <ChoiceGroup<V> labelledBy={`${id}-${name}`} options={options} selected={answers[name] === null ? [] : [answers[name] as V]} disabled={disabled} onToggle={(value) => setAnswers({ ...answers, [name]: value })} />
    </Field>
  );

  return (
    <div className="laundry">
      {ask('loads', text.loadsOptions)}
      {ask('fill', text.fillOptions)}
      {ready && (
        <Fold inside className="laundry-more" label={text.detail} hint={text.more(answers)}>
          {ask('wash', text.washOptions)}
          {ask('dryer', text.dryerOptions)}
          {ask('ironing', text.yesNo)}
          {ask('household', text.householdOptions)}
          <Field htmlFor={`${id}-weeks`} label={text.weeks} hint={text.weeksHint}>
            <TextInput id={`${id}-weeks`} className="ui-input--number" inputMode="numeric" autoComplete="off" value={answers.weeks} onChange={(e) => setAnswers({ ...answers, weeks: e.target.value })} />
          </Field>
        </Fold>
      )}
      {missing && !ready && (
        <p role="alert" className="ui-field-error">
          {text.missing}
        </p>
      )}
      <p role="status" className={failed ? 'ui-field-error' : 'laundry-sum'}>
        {failed ? text.failed : ready && entry.amount ? text.sum(formatMoney(canonical(entry.amount))) : ''}
      </p>
    </div>
  );
}

const canonical = (shown: string) => shown.replace(/\./g, '').replace(',', '.');
