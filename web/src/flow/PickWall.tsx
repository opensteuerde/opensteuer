// Tap what you have on a wall of pictures, then one line per chosen thing with its amount
// (docs/app/e5a-picture-walls.md).

import { useState, type ReactNode } from 'react';
import { Button, ChoiceGroup, Icon, TextInput, Thing } from '../ui';
import { formatMoney, fromCents } from '../money';
import { t } from '../texts';
import type { PickEntry, Question } from '../types';
import { LaundryHelper } from './LaundryHelper';
import { isRest, restSuffix, yearly, type Pick, type Picked } from './picks';

const text = t.picks;
const PER = [
  { value: 'month' as const, label: text.month },
  { value: 'year' as const, label: text.year },
];

interface WallProps {
  picks: Pick[];
  picked: Picked;
  disabled?: boolean;
  onChange: (picked: Picked) => void;
  /** Opens the page of its own of a picture. */
  onOpen: (screen: string) => void;
}

/** First: tap everything that applies. The amounts come afterwards, so that nothing moves under the finger. */
export function PickWall({ picks, picked, disabled, onChange, onOpen }: WallProps) {
  const [refused, setRefused] = useState<Pick | null>(null);

  function tap(pick: Pick) {
    setRefused(pick.no && refused?.id !== pick.id ? pick : null);
    if (pick.no) return;
    if (pick.opens) return onOpen(pick.opens);
    const { [pick.id]: known, ...rest } = picked;
    onChange(known ? rest : { ...picked, [pick.id]: { amount: '', per: pick.per ?? 'year' } });
  }

  return (
    <div className="picks">
      <div className="pick-wall" role="group" aria-label={text.wall}>
        {picks.map((pick) => (
          <button key={pick.id} type="button" className={`pick${pick.no ? ' pick--no' : ''}`} aria-pressed={pick.opens ? undefined : pick.no ? refused?.id === pick.id : pick.id in picked} disabled={disabled} onClick={() => tap(pick)}>
            <Thing name={pick.thing} />
            <span className="pick-label">{pick.label}</span>
            <span className="pick-mark" aria-hidden="true">
              <Icon name="check" size={16} />
            </span>
          </button>
        ))}
      </div>
      <p role="status" className={refused ? 'pick-refused' : 'sr-only'}>
        {refused?.no}
      </p>
    </div>
  );
}

interface LinesProps extends Omit<WallProps, 'onOpen'> {
  year: number;
  /** The other year the case was started from. */
  before?: number;
  /** People living together, as far as the case knows them. */
  household: number;
  questions: Question[];
  /** Entries that need an amount before the step is finished. */
  missing: string[];
  /** Question as it stands, for the pictures that ask more than an amount. */
  field: (suffix: string) => ReactNode;
}

/** Then: one line per chosen thing. */
export function PickLines({ picks, picked, year, before, household, questions, missing, disabled, onChange, field }: LinesProps) {
  function remove(id: string) {
    const { [id]: _, ...rest } = picked;
    onChange(rest);
  }
  const set = (id: string, entry: PickEntry) => onChange({ ...picked, [id]: entry });

  function line([id, entry]: [string, PickEntry]) {
    const pick = picks.find((p) => p.id === id);
    const label = pick?.label ?? questions.find((q) => q.key.endsWith(`.${restSuffix(id)}`))?.text?.label ?? text.before;
    const cents = yearly(entry);
    const error = cents === 'error' ? text.amountWrong : missing.includes(id) && cents === null ? text.amountMissing : undefined;
    const amount = isRest(id) || (pick?.to !== undefined && !pick.tool);
    const inputId = `pick-${id.replace(':', '-')}`;
    return (
      <li key={id} className="pick-line" data-pick={id}>
        <Thing name={pick?.thing ?? 'receipts'} />
        <div className="pick-name">
          {amount ? <label htmlFor={inputId}>{label}</label> : <span>{label}</span>}
          {pick?.hint && <span className="ui-field-hint">{pick.hint}</span>}
        </div>
        {amount && (
          <div className="pick-amount">
            <TextInput
              id={inputId}
              unit="€"
              inputMode="decimal"
              enterKeyHint="next"
              autoComplete="off"
              value={entry.amount}
              disabled={disabled}
              data-autofocus=""
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${inputId}-err` : undefined}
              onChange={(e) => set(id, { ...entry, amount: e.target.value })}
            />
            {!isRest(id) && <ChoiceGroup label={text.perLabel(label)} options={PER} selected={[entry.per]} disabled={disabled} onToggle={(per) => set(id, { ...entry, per })} />}
          </div>
        )}
        <Button variant="quiet" className="pick-remove" disabled={disabled} aria-label={text.remove(label)} onClick={() => remove(id)}>
          <Icon name="remove" />
        </Button>
        {(pick?.tool || pick?.fields) && (
          <div className="pick-body">
            {pick.tool === 'laundry' && <LaundryHelper year={year} household={household} entry={entry} missing={missing.includes(id)} disabled={disabled} onChange={(next) => set(id, next)} />}
            {pick.fields?.map(field)}
          </div>
        )}
        {amount && before !== undefined && entry.last && entry.amount === '' && (
          <p className="reminder pick-note">
            <span>{(before === year - 1 ? t.step.lastYear : (value: string) => t.step.inYear(before, value))(`${entry.last}\u00a0€ ${entry.per === 'month' ? text.month : text.year}`)}</span>
            <Button variant="link" disabled={disabled} aria-label={t.step.takeNamed(label)} onClick={() => set(id, { ...entry, amount: entry.last as string })}>
              {t.step.take}
            </Button>
          </p>
        )}
        {error && !pick?.tool ? (
          <p id={`${inputId}-err`} role="alert" className="ui-field-error pick-note">
            {error}
          </p>
        ) : (
          amount && entry.per === 'month' && typeof cents === 'bigint' && <p className="meta pick-note">{text.yearly(formatMoney(fromCents(cents)))}</p>
        )}
      </li>
    );
  }

  return (
    <ul className="ledger pick-lines" aria-label={text.lines}>
      {Object.entries(picked).map(line)}
    </ul>
  );
}
