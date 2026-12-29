// Works out the kilometres and the days of the way to work. Both fill a field; the person confirms by going on.

import { useId, useState, type KeyboardEvent, type ReactNode } from 'react';
import { api, ApiError } from '../api';
import { t } from '../texts';
import type { DaysProposal, Distance } from '../types';
import { Button, ChoiceGroup, Field, Icon, TextInput } from '../ui';
import { YES_NO } from './QuestionField';

export interface Addresses {
  home: string;
  work: string;
}

const text = t.commute;
/** Six weeks of leave: 30 days with five working days a week. */
const LEAVE_WEEKS = 6;
const chipsUpTo = (last: number) => Array.from({ length: last + 1 }, (_, n) => ({ value: n, label: String(n) }));

/** One line that opens the block. */
function Toggle({ open, controls, disabled, onToggle, children }: { open: boolean; controls: string; disabled: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <Button variant="quiet" className="helper-toggle" aria-expanded={open} aria-controls={controls} disabled={disabled} onClick={onToggle}>
      {children}
      <Icon name="chevron" />
    </Button>
  );
}

/** Something known already: shown as text, changed only on request. */
function Known({ label, value, onChange }: { label: string; value: string; onChange: () => void }) {
  return (
    <div className="helper-known">
      <span>{label}</span>
      <strong>{value}</strong>
      <Button variant="link" aria-label={text.changeLabel(label)} onClick={onChange}>
        {text.change}
      </Button>
    </div>
  );
}

/** Enter in a field of the block works out the answer instead of leaving the step. */
const enterRuns = (run: () => void) => (e: KeyboardEvent) => {
  if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return;
  e.preventDefault();
  run();
};

interface DistanceProps extends Addresses {
  disabled: boolean;
  onAddresses: (addresses: Addresses) => void;
  /** `state` is the one of the place of work. */
  onFound: (km: number, state: string | null) => void;
}

export function DistanceHelper({ home, work, disabled, onAddresses, onFound }: DistanceProps) {
  const id = useId();
  // Closed under the question, so that one screen asks one thing.
  const [open, setOpen] = useState(false);
  const [typing, setTyping] = useState({ home: home === '', work: work === '' });
  const [found, setFound] = useState<Distance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function calculate(choice: { home?: number; work?: number } = {}) {
    if (busy) return;
    setError(null);
    if (!home.trim() || !work.trim()) return setError(text.bothNeeded);
    setBusy(true);
    try {
      const answer = await api.distance({ home, work, home_choice: choice.home, work_choice: choice.work });
      setFound(answer);
      onAddresses({ home, work });
      if (answer.km !== null) onFound(answer.km, answer.state);
    } catch (e) {
      setFound(null);
      setError((e instanceof ApiError && text.errors[e.message]) || text.distanceFailed);
    } finally {
      setBusy(false);
    }
  }

  const line = (name: 'home' | 'work', value: string) =>
    typing[name] ? (
      <div className="row--stacked helper-address">
        <Field htmlFor={`${id}-${name}`} label={text[name]} hint={text.addressHint}>
          <TextInput
            id={`${id}-${name}`}
            maxLength={200}
            autoComplete={name === 'home' ? 'street-address' : 'off'}
            enterKeyHint="go"
            value={value}
            onChange={(e) => {
              setFound(null);
              setError(null);
              onAddresses({ home, work, [name]: e.target.value });
            }}
          />
        </Field>
      </div>
    ) : (
      <Known label={text[`${name}Short`]} value={value} onChange={() => setTyping({ ...typing, [name]: true })} />
    );

  const pick = (name: 'home' | 'work') =>
    found &&
    found[name].chosen === null && (
      <Field labelId={`${id}-${name}-which`} label={text.which[name]}>
        <ChoiceGroup
          variant="list"
          labelledBy={`${id}-${name}-which`}
          disabled={busy}
          options={found[name].places.map((label, value) => ({ value, label }))}
          selected={[]}
          onToggle={(value) => void calculate({ home: found.home.chosen ?? undefined, work: found.work.chosen ?? undefined, [name]: value })}
        />
      </Field>
    );

  const place = (name: 'home' | 'work') => found?.[name].places[found[name].chosen ?? 0] ?? '';

  return (
    <div className="row helper">
      <Toggle open={open} controls={id} disabled={disabled} onToggle={() => setOpen(!open)}>
        {text.distance}
      </Toggle>
      {open && (
        <div id={id} className="helper-body" onKeyDown={enterRuns(() => void calculate())}>
          {line('home', home)}
          {line('work', work)}
          {found && found.km === null ? (
            // One after the other, so that there is only one question at a time.
            (pick('home') || pick('work'))
          ) : (
            !found && (
              <Button busy={busy} busyText={text.calculating} disabled={disabled} onClick={() => void calculate()}>
                {text.calculate}
              </Button>
            )
          )}
          {!found && <p className="meta">{text.privacy}</p>}
          {error && (
            <p role="alert" className="ui-field-error">
              {error}
            </p>
          )}
          <div role="status">
            {found && found.km !== null && (
              <div className="helper-result">
                <strong>{text.result(found.km)}</strong>
                <span>{text.between(place('home'), place('work'))}</span>
              </div>
            )}
          </div>
          {found && (
            <p className="meta">
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                {text.attribution}
              </a>
            </p>
          )}
        </div>
      )}
    </div>
  );
}

interface DaysProps {
  year: number;
  states: { value: string; label: string }[];
  /** State of the place of work as far as known, else that of the home; empty: it is asked. */
  state: string;
  disabled: boolean;
  onAccept: (found: DaysProposal) => void;
}

export function DaysHelper({ year, states, state: knownState, disabled, onAccept }: DaysProps) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [perWeek, setPerWeek] = useState(5);
  const [atHome, setAtHome] = useState(0);
  const [wholeYear, setWholeYear] = useState(true);
  const [months, setMonths] = useState({ first: 1, last: 12 });
  /** Null until the person types: then the usual leave for the week and months is suggested. */
  const [vacation, setVacation] = useState<string | null>(null);
  const [sick, setSick] = useState('0');
  const [ownState, setOwnState] = useState<string | null>(null);
  const [proposal, setProposal] = useState<(DaysProposal & { vacation: number; sick: number }) | null>(null);
  const [accepted, setAccepted] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const state = ownState ?? knownState;
  const { first, last } = wholeYear ? { first: 1, last: 12 } : months;
  const leave = vacation ?? String(Math.floor((LEAVE_WEEKS * perWeek * Math.max(0, last - first + 1)) / 12));

  /** Every change makes the shown calculation outdated. */
  const reset = () => {
    setProposal(null);
    setAccepted(null);
    setError(null);
  };
  const changing =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      reset();
      set(value);
    };

  async function calculate() {
    if (busy) return;
    reset();
    if (!state) return setError(text.stateNeeded);
    if (last < first) return setError(text.monthsWrong);
    const [free, ill] = [leave, sick].map((v) => (/^\d{1,3}$/.test(v.trim() || '0') ? Number(v.trim() || '0') : 367)) as [number, number];
    if (free > 366 || ill > 366) return setError(text.numberNeeded);
    setBusy(true);
    try {
      const found = await api.workingDays({ year, state, days_per_week: perWeek, home_per_week: atHome, first_month: first, last_month: last, vacation: free, sick: ill });
      setProposal({ ...found, vacation: free, sick: ill });
    } catch {
      setError(text.daysFailed);
    } finally {
      setBusy(false);
    }
  }

  const count = (name: 'vacation' | 'sick', value: string, set: (value: string) => void) => (
    <Field htmlFor={`${id}-${name}`} label={text[name]} hint={name === 'sick' ? text.sickHint : vacation === null ? text.vacationHint : undefined}>
      <TextInput id={`${id}-${name}`} className="ui-input--number" inputMode="numeric" enterKeyHint="go" autoComplete="off" value={value} onChange={(e) => changing(set)(e.target.value)} />
    </Field>
  );
  const month = (name: 'first' | 'last') => (
    <Field htmlFor={`${id}-${name}`} label={name === 'first' ? text.from : text.until}>
      <select id={`${id}-${name}`} className="ui-input" value={months[name]} onChange={(e) => changing(setMonths)({ ...months, [name]: Number(e.target.value) })}>
        {text.months.map((label, i) => (
          <option key={label} value={i + 1}>
            {label}
          </option>
        ))}
      </select>
    </Field>
  );
  const chips = <T extends boolean | number>(name: string, label: string, options: { value: T; label: string }[], value: T, set: (value: T) => void) => (
    <Field labelId={`${id}-${name}`} label={label}>
      <ChoiceGroup labelledBy={`${id}-${name}`} options={options} selected={[value]} onToggle={changing(set)} />
    </Field>
  );

  return (
    <div className="row helper">
      <Toggle open={open} controls={id} disabled={disabled} onToggle={() => setOpen(!open)}>
        {text.days}
      </Toggle>
      {open && (
        <div id={id} className="helper-body" onKeyDown={enterRuns(() => void calculate())}>
          {chips('week', text.perWeek, chipsUpTo(6).slice(1), perWeek, (n) => {
            setPerWeek(n);
            setAtHome(Math.min(atHome, n));
          })}
          {chips('home', text.atHome, chipsUpTo(perWeek), atHome, setAtHome)}
          {chips('year', text.wholeYear, YES_NO, wholeYear, setWholeYear)}
          {!wholeYear && month('first')}
          {!wholeYear && month('last')}
          {count('vacation', leave, setVacation)}
          {count('sick', sick, setSick)}
          {knownState && ownState === null ? (
            <Known label={text.stateShort} value={states.find((s) => s.value === state)?.label ?? state} onChange={() => setOwnState(knownState)} />
          ) : (
            <Field htmlFor={`${id}-state`} label={text.state} hint={text.stateHint}>
              <select id={`${id}-state`} className="ui-input" value={state} onChange={(e) => changing(setOwnState)(e.target.value)}>
                <option value="">{t.who.chooseState}</option>
                {states.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </Field>
          )}
          {!proposal && (
            <Button busy={busy} busyText={text.calculating} disabled={disabled} onClick={() => void calculate()}>
              {text.calculate}
            </Button>
          )}
          {error && (
            <p role="alert" className="ui-field-error">
              {error}
            </p>
          )}
          <div role="status">
            {proposal && (
              <div className="helper-result">
                <span>{text.sum(proposal.workdays, proposal.vacation, proposal.sick, proposal.commuting_days + proposal.home_office_days)}</span>
                <strong>{text.split(proposal.commuting_days, proposal.home_office_days)}</strong>
              </div>
            )}
          </div>
          {proposal && (
            <Button
              disabled={disabled}
              onClick={() => {
                onAccept(proposal);
                setAccepted(text.accepted(text.split(proposal.commuting_days, proposal.home_office_days)));
                setProposal(null);
                setOpen(false);
              }}
            >
              {text.accept}
            </Button>
          )}
        </div>
      )}
      <p role="status" className={accepted ? 'meta' : 'sr-only'}>
        {accepted}
      </p>
    </div>
  );
}
