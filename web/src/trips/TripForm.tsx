// One trip on three short screens: the days, the place, and what was paid. Times are asked only from who needs them, because
// with a night away the days count whatever the hours. What the trip brings is shown all the while.

import { useRef, useState, type ReactNode } from 'react';
import { ApiError } from '../api';
import { ActionBar, focusInvalid } from '../flow/ActionBar';
import { PlaceSelect } from '../flow/PlaceSelect';
import { TellField, type Waiting } from '../flow/TellField';
import { YES_NO } from '../flow/QuestionField';
import { formatMoney, fromCents, toCents } from '../money';
import type { FieldsStep } from '../plan';
import type { Question } from '../types';
import { Button, ChoiceGroup, Field, Icon, TextInput, Thing, TOPIC_THINGS, type ThingName } from '../ui';
import { useVoiceMode } from '../voice/mode';
import { Stage, type Ask } from '../voice/Stage';
import { readCommand } from '../voice/understand';
import { AT_HOME, MEALS, tripsApi, type Meal, type TripIn, type TripsView } from './api';
import { Screen } from './Screen';
import { saidBy, usePreview } from './state';
import { abroad, partsTold, readTrip, type ToldTrip } from './tell';
import { tt } from './texts';
import { TripCalendar } from './TripCalendar';
import { addDays, asksNight, datesOf, inWords, isAbroad, isDate, lengthOf, read, showDay, showRange, toggleEvery, withStart, type Draft, type FieldName } from './trip';

interface Props {
  id: number;
  year: number;
  step: FieldsStep;
  source: string;
  view: TripsView;
  /** Countries and places abroad with an amount of their own. */
  places: Question['options'];
  start: Draft;
  own: string | null;
  /** Days between departure and return, kept when a copy gets a new date. */
  length: number;
  title: string;
  /** The month the calendar opens with, "2025-03". */
  opens: string;
  /** What the trip before brought. */
  saved: string | null;
  tip?: ReactNode;
  footer?: ReactNode;
  /** The way out of the first trip; later ones lead back to the list. */
  back?: ReactNode;
  onCancel: () => void;
  onCompanyCar: (has: boolean) => void;
  onSave: (trips: TripIn[]) => Promise<TripsView>;
  /** What the new trips bring together, and how many they are. */
  onSaved: (amount: string, count: number, another: boolean) => void;
}

type Page = 'when' | 'where' | 'costs';
type Use = 'km' | 'tickets' | 'hotel' | 'meals' | 'refund';

const text = tt.form;
const PAGE_OF: Partial<Record<FieldName, Page>> = { start: 'when', end: 'when', hours: 'when', night: 'when', place: 'where', countries: 'where' };
const PAGES: Page[] = ['when', 'where', 'costs'];
/** The field a refusal belongs to. */
const FIELD_OF: Record<string, FieldName> = { order: 'end', too_long: 'end', other_year: 'start', overlap: 'start', night_needed: 'night', unknown_place: 'countries' };
const THINGS: Record<Use, ThingName> = { km: 'car', tickets: 'train', hotel: 'night', meals: 'dinner', refund: 'coins' };
const KNOWN_PLACES = 6;

export function TripForm({ id, year, step, source, view, places, start, own, length, title, opens, saved, tip, footer, back, onCancel, onCompanyCar, onSave, onSaved }: Props) {
  const [draft, setDraft] = useState(start);
  /** Single days that become a trip each; null while it is one trip. */
  const [several, setSeveral] = useState<string[] | null>(null);
  /** The first day is chosen and the last one may follow. */
  const [closing, setClosing] = useState(false);
  const [page, setPage] = useState<Page>('when');
  const [uses, setUses] = useState<Use[]>(() => [
    ...(['km', 'tickets', 'hotel', 'refund'] as const).filter((name) => start[name] !== ''),
    ...(start.meals ? (['meals'] as const) : []),
  ]);
  /** The tile that was just chosen: its field takes the cursor. */
  const [fresh, setFresh] = useState<Use | null>(null);
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState<'next' | 'save' | 'another' | null>(null);
  const span = useRef(length);
  const box = useRef<HTMLDivElement>(null);
  /** A trip that was typed as a sentence but not taken yet. */
  const waiting = useRef<Waiting>(new Set());
  /** The conversation asks for the trip once; after that the fields show what it understood. */
  const [asked, setAsked] = useState(false);
  /** The first day a sentence named: the calendar opens there. */
  const [filled, setFilled] = useState('');
  const mode = useVoiceMode();

  const change = (next: Partial<Draft>, ...fields: FieldName[]) => {
    setDraft((old) => ({ ...old, ...next }));
    setErrors((old) => Object.fromEntries(Object.entries(old).filter(([name]) => !fields.includes(name as FieldName))));
    setFailure(null);
  };

  const exact = draft.hours === 'exact';
  const picked = isDate(draft.from) && isDate(draft.to);
  const dates = picked ? datesOf(draft) : [];
  const last = dates.at(-1);
  const count = several ? several.length : picked ? 1 : 0;
  const inYearBefore = last !== undefined && last < `${year}-01-01`;
  const overYear = last !== undefined && draft.from.slice(0, 4) !== last.slice(0, 4) && !inYearBefore;
  const others = view.trips.filter((s) => s.trip.id !== own);
  const taken = new Set(others.flatMap((s) => s.days.map((d) => d.date)));
  const known = [...new Set(others.map((s) => s.trip.place).reverse())];
  const current = read(draft);
  if (view.employed && uses.includes('km') && view.company_car === null) current.errors.car = text.yesNo;
  for (const name of ['km', 'tickets', 'hotel', 'refund'] as const) {
    if (uses.includes(name) && draft[name].trim() === '') current.errors[name] ??= name === 'km' ? text.number : text.amount;
  }
  // The place may still be missing; what counts depends on the days.
  const preview = usePreview(id, source, read({ ...draft, place: draft.place.trim() || '–' }).trip, own);

  const wrongOn = (...pages: Page[]) => Object.fromEntries(Object.entries(current.errors).filter(([name]) => pages.includes(PAGE_OF[name as FieldName] ?? 'costs')));

  function refuse(found: Partial<Record<FieldName, string>>) {
    setErrors(found);
    const first = PAGES.find((p) => Object.keys(found).some((name) => (PAGE_OF[name as FieldName] ?? 'costs') === p));
    if (first) setPage(first);
    focusInvalid(box.current);
  }

  function failed(e: unknown) {
    const field = e instanceof ApiError ? FIELD_OF[e.message] : undefined;
    if (field) refuse({ [field]: saidBy(e) });
    else setFailure(saidBy(e));
  }

  async function forward() {
    if (busy) return;
    // What a sentence filled in is seen before the form goes on.
    if ([...waiting.current].map((take) => take()).some(Boolean)) return;
    const wrong = wrongOn(page);
    if (Object.keys(wrong).length > 0) return refuse(wrong);
    if (page === 'where') return setPage('costs');
    // The days are checked now, not after everything else was typed in.
    const { trip } = read({ ...draft, place: draft.place.trim() || '–', countries: draft.countries.filter((c) => c.place) });
    setBusy('next');
    try {
      if (trip) await tripsApi.preview(id, source, trip, own);
      setPage('where');
    } catch (e) {
      failed(e);
    } finally {
      setBusy(null);
    }
  }

  async function save(kind: 'save' | 'another') {
    if (busy) return;
    if (!current.trip || Object.keys(current.errors).length > 0) return refuse(current.errors);
    setBusy(kind);
    setFailure(null);
    try {
      const { trip } = current;
      const before = new Set(view.trips.map((s) => s.trip.id));
      const stored = await onSave(several ? several.map((day) => ({ ...trip, start: `${day}${trip.start.slice(10)}`, end: `${day}${trip.end.slice(10)}` })) : [trip]);
      const mine = stored.trips.filter((s) => (own ? s.trip.id === own : !before.has(s.trip.id)));
      onSaved(fromCents(mine.reduce((sum, s) => sum + toCents(s.amount), 0n)), mine.length, kind === 'another');
    } catch (e) {
      failed(e);
      setBusy(null);
    }
  }

  /** Whether a day was a long one is asked anew only if there was none before. */
  const hoursOf = (from: string, to: string) => (from === to ? (draft.hours === 'short' || (draft.hours === 'long' && lengthOf(draft) === 0) ? draft.hours : null) : 'long');

  function pick(day: string) {
    if (several) {
      const next = several.includes(day) ? several.filter((d) => d !== day) : [...several, day].sort();
      setSeveral(next);
      change({ from: next[0] ?? '', to: next[0] ?? '', hours: hoursOf('', '') }, 'start', 'end', 'hours');
    } else if (closing && day > draft.from) {
      setClosing(false);
      span.current = 0;
      change({ to: day, hours: hoursOf(draft.from, day) }, 'start', 'end', 'hours');
    } else {
      const to = addDays(day, span.current);
      setClosing(true);
      change({ from: day, to, hours: hoursOf(day, to) }, 'start', 'end', 'hours');
    }
  }

  function fill({ draft: said, uses: named }: ToldTrip) {
    const next = { ...said };
    if (next.from && next.to) {
      span.current = 0;
      setSeveral(null);
      setClosing(false);
      setFilled(next.from);
      next.hours ??= hoursOf(next.from, next.to);
    }
    const country = next.place ? abroad(next.place, places) : null;
    if (country !== null) next.countries = [{ day: 0, place: country }];
    change(next, 'start', 'end', 'hours', 'night', 'place', 'countries');
    setUses((old) => [...new Set([...old, ...named])]);
  }

  const shown = preview.data;
  const problem = preview.isError ? saidBy(preview.error) : null;
  const lines = shown ? inWords(shown) : [];
  const result = (
    <div className="trips-result" role="status" data-problem={problem ? true : undefined}>
      {problem ? (
        <p>{problem}</p>
      ) : shown && (
        <>
          <p className="trips-sum">
            <span>{count > 1 ? tt.result.each : tt.result.total}</span>
            <strong>{formatMoney(shown.amount)}</strong>
          </p>
          {lines.map((line) => (
            <p key={line}>{line}</p>
          ))}
        </>
      )}
    </div>
  );
  const alert = failure && (
    <p role="alert" className="ui-field-error">
      {failure}
    </p>
  );
  // Where the thumb is, and never below the calendar where nobody looks.
  const oneDay = page === 'when' && !exact && (several ? several.length > 0 : picked && dates.length === 1);
  const bar = (primary: ReactNode, second?: ReactNode) => (
    <ActionBar>
      {oneDay && (
        <div className="trips-ask">
          <Field labelId="trip-hours" label={several && several.length > 1 ? text.longEach : text.long} error={errors.hours}>
            <ChoiceGroup labelledBy="trip-hours" options={YES_NO} selected={draft.hours === null ? [] : [draft.hours === 'long']} onToggle={(long) => change({ hours: long ? 'long' : 'short' }, 'hours', 'start', 'end')} />
          </Field>
        </div>
      )}
      {result}
      {alert}
      <div className="action-row">
        {page === 'when' && back ? (
          back
        ) : (
          // As in BackLink: on a phone the arrow alone.
          <Button variant="quiet" className="back" onClick={() => (page === 'when' ? onCancel() : (setErrors({}), setPage(page === 'costs' ? 'where' : 'when')))}>
            <Icon name="back" />
            <span className="back-word">{text.back}</span>
          </Button>
        )}
        {second}
        {primary}
      </div>
    </ActionBar>
  );
  const onward = (
    <Button type="submit" variant="primary" className="primary" busy={busy === 'next'} disabled={busy !== null}>
      {text.next}
    </Button>
  );
  // A trip that is known already is finished with its days.
  const saveNow = (primary: boolean) => (
    <Button variant={primary ? 'primary' : 'secondary'} className={primary ? 'primary' : undefined} busy={busy === 'save'} disabled={busy !== null} onClick={() => void save('save')}>
      {text.save}
    </Button>
  );
  const field = (name: FieldName) => `trip-${name}`;
  const described = (name: FieldName) => (errors[name] ? { 'aria-invalid': true as const, 'aria-describedby': `${field(name)}-err` } : {});
  const said = several ? (several.length > 0 ? text.severalDays(several.length) : '') : picked ? (dates.length > 1 ? `${showRange({ start: draft.from, end: last ?? draft.to })}: ${text.span(dates.length)}` : showDay(draft.from)) : '';

  if (page === 'when') {
    const again = !own && start.place !== '';
    if (mode?.on && !own && !again && !asked && mode.mayOffer(['travel'])) {
      const ask: Ask<ToldTrip> = {
        id: 'trip',
        question: text.voice.question,
        hint: text.voice.hint,
        understand: (words) => {
          const command = readCommand(words);
          if (command) return { kind: 'command', command };
          const told = readTrip(words, year);
          return told ? { kind: 'answer', answer: told } : { kind: 'unclear', say: text.voice.unclear };
        },
        aloud: (told) => partsTold(told).join(', '),
        many: (told) => partsTold(told).length > 1,
        show: (told) => [{ label: text.trip, text: partsTold(told).join(', ') }],
        onAnswer: (told) => {
          fill(told);
          setAsked(true);
        },
        onCommand: () => setAsked(true),
      };
      return <Stage ask={ask} name={title} group={step.group} thing={TOPIC_THINGS.travel} busy={false} failure={null} />;
    }
    const moment = (name: 'start' | 'end', label: string, hint?: string) => {
      const [date, time] = name === 'start' ? [draft.from, draft.fromTime] : [draft.to, draft.toTime];
      return (
        <div className="row trips-wide">
          <Field htmlFor={field(name)} label={label} hint={hint} error={errors[name]}>
            <span className="trips-inputs">
              <input
                type="date"
                id={field(name)}
                className="ui-input"
                aria-label={`${label}, ${text.date}`}
                value={date}
                {...described(name)}
                onChange={(e) => {
                  const value = e.target.value;
                  if (name === 'start') change(withStart(draft, value, span.current), 'start', 'end', 'night');
                  else {
                    change({ to: value }, 'end', 'night');
                    if (isDate(value) && isDate(draft.from)) span.current = lengthOf({ ...draft, to: value });
                  }
                }}
              />
              <input type="time" className="ui-input" aria-label={`${label}, ${text.time}`} value={time} onChange={(e) => change(name === 'start' ? { fromTime: e.target.value } : { toTime: e.target.value }, name, 'end', 'night')} />
            </span>
          </Field>
        </div>
      );
    };
    const shortBefore = draft.hours === 'short' && others.some((s) => (several ?? [draft.from]).some((day) => s.days.some((d) => d.date === day && d.why === 'short')));
    return (
      <Screen key="when" step={step} employed={view.employed} title={title} tip={tip} onSubmit={() => void (again && !own ? save('save') : forward())}>
        {saved && (
          <p className="trips-said" role="status">
            {saved}
          </p>
        )}
        {start.place && (
          <p className="trips-about">
            <strong>{start.place}</strong>
          </p>
        )}
        {!own && !again && (
          <TellField
            waiting={waiting.current}
            label={text.tell}
            example={text.tellExample}
            takeLabel={text.tellTake}
            onTake={(words) => {
              const told = readTrip(words, year);
              if (told) fill(told);
              return { taken: told !== null, note: told ? text.told(partsTold(told)) : text.toldNothing };
            }}
          />
        )}
        <div className="trips-when-box" ref={box}>
          {exact ? (
            <div className="ledger">
              {moment('start', text.start, text.startHint)}
              {moment('end', text.end)}
              {asksNight(draft) && (
                <div className="row">
                  <Field labelId={field('night')} label={text.night} error={errors.night}>
                    <ChoiceGroup labelledBy={field('night')} options={YES_NO} selected={draft.night === null ? [] : [draft.night]} onToggle={(night) => change({ night }, 'night')} />
                  </Field>
                </div>
              )}
            </div>
          ) : (
            <div className="trips-calendar-card">
              {!own && length === 0 && (
                <ChoiceGroup
                  label={text.kind}
                  options={[
                    { value: false, label: text.one },
                    { value: true, label: text.several },
                  ]}
                  selected={[several !== null]}
                  onToggle={(many) => {
                    if (many === (several !== null)) return;
                    setClosing(!many && draft.from !== '');
                    setSeveral(many ? (draft.from ? [draft.from] : []) : null);
                    change({ to: draft.from, hours: draft.from === draft.to ? draft.hours : null }, 'start', 'end', 'hours');
                  }}
                />
              )}
              <p id="trip-days-said" className="trips-days-said" role="status">
                {said && <strong>{said}</strong>}
                {several ? several.length === 0 && text.tapSeveral : !picked ? text.tapRange : closing && dates.length === 1 && text.tapLast}
              </p>
              <TripCalendar key={filled} year={year} chosen={several ?? dates} joined={several === null} taken={taken} opens={isDate(draft.from) ? draft.from : opens} describedBy="trip-days-said" onPick={pick} />
              {(errors.start ?? errors.end) && (
                <p role="alert" id={`${field('start')}-err`} className="ui-field-error">
                  {errors.start ?? errors.end}
                </p>
              )}
            </div>
          )}
          {shortBefore && <p className="proposal-note">{text.twice}</p>}
          {!several && (
            <Button
              variant="link"
              className="trips-exact"
              onClick={() => {
                setClosing(false);
                change({ hours: exact ? (lengthOf(draft) > 0 ? 'long' : null) : 'exact', night: null }, 'start', 'end', 'hours', 'night');
              }}
            >
              {exact ? text.byCalendar : text.exact}
            </Button>
          )}
        </div>
        {footer}
        {again ? bar(<Button type="submit" variant="primary" className="primary" busy={busy === 'save'} disabled={busy !== null}>{text.save}</Button>, <Button disabled={busy !== null} onClick={() => void forward()}>{text.next}</Button>) : bar(onward, own ? saveNow(false) : undefined)}
      </Screen>
    );
  }

  const about = (
    <p className="trips-about">
      {page === 'costs' && <strong>{draft.place}</strong>}
      <span>{said}</span>
    </p>
  );

  if (page === 'where') {
    const abroad = draft.countries.length > 0;
    const setCountry = (at: number, next: Partial<{ day: number; place: string }>) => change({ countries: draft.countries.map((entry, i) => (i === at ? { ...entry, ...next } : entry)) }, 'countries');
    const typed = draft.place.trim().toLowerCase();
    const offered = known.filter((place) => place.toLowerCase() !== typed && place.toLowerCase().includes(typed)).slice(0, KNOWN_PLACES);
    return (
      <Screen key="where" step={step} employed={view.employed} title={text.whereTitle} tip={tip} onSubmit={() => void forward()}>
        {about}
        <div className="ledger" ref={box}>
          <div className="row">
            <Field htmlFor={field('place')} label={text.place} hint={text.placeHint} error={errors.place}>
              <TextInput id={field('place')} autoComplete="off" enterKeyHint="next" maxLength={120} data-autofocus="" value={draft.place} {...described('place')} onChange={(e) => change({ place: e.target.value }, 'place')} />
            </Field>
            {offered.length > 0 && (
              <div className="trips-known" role="group" aria-label={text.knownPlaces}>
                {offered.map((place) => (
                  <button
                    key={place}
                    type="button"
                    className="ui-choice"
                    onClick={() => {
                      // The country comes along, as it was the last time.
                      const before = others.findLast((s) => s.trip.place === place)?.trip;
                      const country = before?.countries.length === 1 ? before.countries : [];
                      change({ place, countries: country.map((c) => ({ ...c, day: 0 })) }, 'place', 'countries');
                    }}
                  >
                    {place}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="row">
            <Field labelId={field('countries')} label={text.where} hint={isAbroad(draft) && dates.length > 1 ? text.abroadHint : undefined} error={errors.countries}>
              <ChoiceGroup
                labelledBy={field('countries')}
                options={[
                  { value: false, label: text.germany },
                  { value: true, label: text.abroad },
                ]}
                selected={[abroad]}
                onToggle={(away) => change({ countries: away ? (abroad ? draft.countries : [{ day: 0, place: '' }]) : [] }, 'countries')}
              />
            </Field>
            {abroad && (
              <div className="trips-countries">
                {draft.countries.map((entry, i) => (
                  <div key={i}>
                    {draft.countries.length > 1 && (
                      <Field htmlFor={`trip-since-${i}`} label={text.since}>
                        <select id={`trip-since-${i}`} className="ui-input" value={entry.day} onChange={(e) => setCountry(i, { day: Number(e.target.value) })}>
                          {dates.map((date, day) => (
                            <option key={date} value={day}>
                              {showDay(date)}
                            </option>
                          ))}
                        </select>
                      </Field>
                    )}
                    <Field htmlFor={`trip-country-${i}`} label={text.country(i + 1)}>
                      <PlaceSelect id={`trip-country-${i}`} options={i > 0 ? [{ value: AT_HOME, label: text.germany }, ...places] : places} value={entry.place} describedBy={errors.countries ? `${field('countries')}-err` : undefined} onChange={(place) => setCountry(i, { place: place ?? '' })} />
                    </Field>
                    {i > 0 && (
                      <Button variant="quiet" aria-label={text.removeCountry} title={text.removeCountry} onClick={() => change({ countries: draft.countries.filter((_, n) => n !== i) }, 'countries')}>
                        <Icon name="remove" />
                      </Button>
                    )}
                  </div>
                ))}
                {dates.length > 1 && !several && draft.countries.length < 20 && (
                  <Button variant="link" onClick={() => change({ countries: [...draft.countries, { day: Math.min((draft.countries.at(-1)?.day ?? 0) + 1, dates.length - 1), place: '' }] })}>
                    {text.addCountry}
                  </Button>
                )}
              </div>
            )}
          </div>
          <div className="row">
            <Field htmlFor="trip-purpose" label={text.purpose} hint={text.purposeHint}>
              <TextInput id="trip-purpose" autoComplete="off" enterKeyHint="next" maxLength={120} value={draft.purpose} onChange={(e) => change({ purpose: e.target.value })} />
            </Field>
          </div>
        </div>
        {bar(inYearBefore ? saveNow(true) : onward, own && !inYearBefore ? saveNow(false) : undefined)}
      </Screen>
    );
  }

  const offers: Use[] = view.employed ? ['km', 'tickets', 'hotel', 'meals', 'refund'] : ['tickets', 'hotel'];
  const toggle = (use: Use) => {
    const on = uses.includes(use);
    setFresh(on ? null : use);
    setUses(on ? uses.filter((u) => u !== use) : offers.filter((u) => u === use || uses.includes(u)));
    // What is not ticked is not sent.
    if (use === 'meals') change({ meals: on ? null : {} });
    else change(on ? { [use]: '', ...(use === 'km' ? { carNeeded: false } : {}) } : {}, use, ...(use === 'km' ? (['car'] as const) : []));
  };
  const amount = (name: 'tickets' | 'hotel' | 'refund', label: string, hint: string) => (
    <Field htmlFor={field(name)} label={label} hint={hint} error={errors[name]}>
      <TextInput id={field(name)} unit="€" inputMode="decimal" enterKeyHint="next" autoComplete="off" autoFocus={fresh === name} value={draft[name]} {...described(name)} onChange={(e) => change({ [name]: e.target.value }, name)} />
    </Field>
  );
  const eaten = (day: number, meal: Meal) => draft.meals?.[day]?.includes(meal) === true;
  const setMeal = (day: number, meal: Meal) => change({ meals: { ...draft.meals, [day]: MEALS.filter((m) => (m === meal ? !eaten(day, m) : eaten(day, m))) } });
  const every = (meal: Meal) => dates.every((_, day) => eaten(day, meal) || (meal === 'breakfast' && day === 0 && dates.length > 1));
  const tick = (label: string, on: boolean, onClick: () => void) => (
    <button type="button" className="ui-choice trips-tick" aria-pressed={on} aria-label={label} onClick={onClick}>
      <Icon name="check" />
    </button>
  );

  const fields: Record<Use, () => ReactNode> = {
    km: () => (
      <>
        <Field htmlFor={field('km')} label={text.km} hint={text.kmHint} error={errors.km}>
          <TextInput id={field('km')} unit="km" className="trips-km" inputMode="numeric" enterKeyHint="next" autoComplete="off" autoFocus={fresh === 'km'} value={draft.km} {...described('km')} onChange={(e) => change({ km: e.target.value }, 'km')} />
        </Field>
        {view.company_car === null && (
          <Field labelId={field('car')} label={text.ownCar} error={errors.car}>
            <ChoiceGroup labelledBy={field('car')} options={YES_NO} selected={[]} disabled={busy !== null} onToggle={(has) => (change({}, 'car'), onCompanyCar(has))} />
          </Field>
        )}
        {view.company_car && (
          <div className="proposal-note trips-warning">
            <p>{text.carWarning}</p>
            <button type="button" className="ui-choice trips-needed" aria-pressed={draft.carNeeded} onClick={() => change({ carNeeded: !draft.carNeeded })}>
              <span className="ui-mark">
                <Icon name="check" />
              </span>
              {text.carNeeded}
            </button>
          </div>
        )}
      </>
    ),
    tickets: () => amount('tickets', text.tickets, text.ticketsHint),
    hotel: () => amount('hotel', text.hotel, view.employed ? text.hotelHint : text.hotelBusiness),
    refund: () => amount('refund', text.refund, text.refundHint),
    meals: () => (
      <Field labelId="trip-meals" label={text.paidMeals} hint={text.paidMealsHint}>
        <table className="trips-meals" aria-labelledby="trip-meals">
          <thead>
            <tr>
              <td />
              {MEALS.map((meal) => (
                <th key={meal} scope="col">
                  {text.meals[meal]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dates.length > 2 && (
              <tr>
                <th scope="row">{text.every}</th>
                {MEALS.map((meal) => (
                  <td key={meal}>{tick(`${text.meals[meal]}, ${text.every}`, every(meal), () => change({ meals: toggleEvery(draft, meal).meals }))}</td>
                ))}
              </tr>
            )}
            {dates.map((date, day) => (
              <tr key={date}>
                <th scope="row">{several && several.length > 1 ? text.every : showDay(date, 'weekday')}</th>
                {MEALS.map((meal) => (
                  <td key={meal}>{tick(`${text.meals[meal]}, ${showDay(date)}`, eaten(day, meal), () => setMeal(day, meal))}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Field>
    ),
  };

  return (
    <Screen key="costs" step={step} employed={view.employed} title={text.costs} intro={text.costsIntro} tip={tip} onSubmit={() => void save('save')}>
      {about}
      {overYear && <p className="proposal-note">{text.overYear(year)}</p>}
      <div className="trips-uses" role="group" aria-label={text.costs} ref={box}>
        {offers.map((use) => {
          const on = uses.includes(use);
          return (
            <div key={use} className="trips-use" data-on={on || undefined}>
              <button type="button" className="trips-use-pick" aria-pressed={on} onClick={() => toggle(use)}>
                <Thing name={THINGS[use]} />
                <span>
                  <strong>{text.uses[use]}</strong>
                  {text.usesHint[use] && <span>{text.usesHint[use]}</span>}
                </span>
                <span className="ui-mark">
                  <Icon name="check" />
                </span>
              </button>
              {on && <div className="trips-use-fields">{fields[use]()}</div>}
            </div>
          );
        })}
      </div>
      {bar(
        <Button type="submit" variant="primary" className="primary" busy={busy === 'save'} disabled={busy !== null}>
          {text.save}
        </Button>,
        own ? undefined : (
          <Button disabled={busy !== null} busy={busy === 'another'} onClick={() => void save('another')}>
            {text.saveAnother}
          </Button>
        ),
      )}
    </Screen>
  );
}
