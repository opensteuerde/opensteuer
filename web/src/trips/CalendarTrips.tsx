// Trips from a calendar file. The person picks them and sets the times; nothing else of the calendar is kept.

import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { CalendarFile } from '../flow/CalendarFile';
import { PlaceSelect } from '../flow/PlaceSelect';
import { YES_NO } from '../flow/QuestionField';
import type { Case } from '../plan';
import { Button, ChoiceGroup, Icon } from '../ui';
import { AT_HOME, type ShownTrip, type TripIn } from './api';
import { asksLong, foundIn, lacks, tripsFrom, type Found } from './fromCalendar';
import { tt } from './texts';
import { showRange } from './trip';

interface Props {
  case: Case;
  source: string;
  trips: ShownTrip[];
  /** Why the server refused the trips. */
  failure: string | null;
  /** False if nothing was stored. */
  onTake: (trips: TripIn[]) => Promise<boolean>;
  onClose: () => void;
}

const text = tt.calendar;

export function CalendarTrips({ case: c, source, trips, failure, onTake, onClose }: Props) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const { entities } = c.assessment;
  const employer = entities.find((e) => e.id === source);
  const person = employer?.taxpayer_id ?? '';
  const known = (c.values[`tp.${person}.state`] as string | undefined) ?? '';
  const [state, setState] = useState(known);
  const [found, setFound] = useState<Found[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => dialog.current?.showModal(), []);
  const reading = found === null;
  useEffect(() => heading.current?.focus(), [reading]);

  const places = [{ value: AT_HOME, label: tt.form.germany }, ...(c.catalogue.questions.find((q) => q.key === 'src.{source}.trip_abroad_{n}_place')?.options ?? [])];

  const change = (key: string, next: Partial<Found>) => {
    setError(null);
    setFound((old) => old && old.map((f) => (f.key === key ? { ...f, ...next } : f)));
  };
  const chosen = (found ?? []).filter((f) => f.chosen);
  const list = chosen.flatMap(tripsFrom);

  async function take() {
    if (busy) return;
    if (chosen.length === 0) return setError(text.noneChosen);
    const open = chosen.find((f) => lacks(f));
    if (open) return setError(lacks(open) === 'long' ? text.sayLong(open.place, showRange({ start: open.first, end: open.last })) : text.country(open.place));
    setBusy(true);
    setError(null);
    if (!(await onTake(list))) setBusy(false);
  }

  const row = (f: Found) => (
    <li key={f.key} data-chosen={f.chosen || undefined}>
      <button type="button" className="ui-choice trips-pick" aria-pressed={f.chosen} disabled={f.known || busy} onClick={() => change(f.key, { chosen: !f.chosen })}>
        <span className="ui-mark">
          <Icon name="check" />
        </span>
        <span>
          <strong>{showRange({ start: f.first, end: f.last })}</strong>
          <span>{f.place}</span>
          {f.purpose && <span>{f.purpose}</span>}
          {f.known && <span>{text.known}</span>}
        </span>
      </button>
      {f.chosen && (
        <div className="trips-times">
          <label className="trips-land">
            {tt.form.country(1)}
            <PlaceSelect id={`${id}-land-${f.key}`} options={places} value={f.country} describedBy={undefined} onChange={(country) => change(f.key, { country: country ?? '' })} />
          </label>
          {f.night !== null && (
            <div>
              <span id={`${id}-${f.key}`}>{text.night}</span>
              <ChoiceGroup labelledBy={`${id}-${f.key}`} options={YES_NO} selected={[f.night]} onToggle={(night) => change(f.key, { night })} />
            </div>
          )}
          {asksLong(f) && (
            <div>
              <span id={`${id}-${f.key}-long`}>{f.first === f.last ? tt.form.long : text.longEach}</span>
              <ChoiceGroup labelledBy={`${id}-${f.key}-long`} options={YES_NO} selected={f.long === null ? [] : [f.long]} onToggle={(long) => change(f.key, { long })} />
            </div>
          )}
        </div>
      )}
    </li>
  );

  // The dialog stands beside a form; Enter in a field takes the trips over.
  const onEnter = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return;
    e.preventDefault();
    if (found && found.length > 0) void take();
  };
  const sure = (found ?? []).filter((f) => !f.unsure);
  const unsure = (found ?? []).filter((f) => f.unsure);
  const none = found !== null && found.length === 0;
  const said = error ?? (busy ? null : failure);

  return (
    <dialog ref={dialog} className="proposal calendar trips-calendar" aria-labelledby={`${id}-title`} onClose={onClose} onKeyDown={onEnter}>
      <div className="calendar-head">
        <h2 id={`${id}-title`} ref={heading} tabIndex={-1}>
          {found === null || none ? text.title : text.pick}
        </h2>
        <Button variant="quiet" aria-label={tt.form.cancel} disabled={busy} onClick={onClose}>
          <Icon name="close" />
        </Button>
      </div>
      <div className="proposal-body" tabIndex={0} role="group" aria-labelledby={`${id}-title`}>
        <p>{none ? text.nothing : found === null ? text.intro : text.pickIntro}</p>
        {(found === null || none) && (
          <CalendarFile
            year={c.assessment.year}
            states={c.catalogue.questions.find((q) => q.key === 'tp.{taxpayer}.state')?.options ?? []}
            state={state}
            asksState={!known}
            home={entities.find((e) => e.id === person)?.address ?? ''}
            work={employer?.address ?? ''}
            note={text.privacy}
            onState={setState}
            onError={setError}
            onFound={(calendar) => setFound(foundIn(calendar, trips))}
          />
        )}
        {chosen.filter((f) => lacks(f) === 'long').length > 1 && (
          <Button onClick={() => (setError(null), setFound((old) => old && old.map((f) => (f.chosen && lacks(f) === 'long' ? { ...f, long: true } : f))))}>{text.allLong}</Button>
        )}
        {sure.length > 0 && <ul className="trips-found">{sure.map(row)}</ul>}
        {unsure.length > 0 && (
          <>
            <h3>{text.unsure}</h3>
            <ul className="trips-found">{unsure.map(row)}</ul>
          </>
        )}
      </div>
      {said && (
        <p role="alert" className="ui-field-error">
          {said}
        </p>
      )}
      {found !== null && !none && (
        <div className="proposal-actions">
          <Button variant="primary" busy={busy} onClick={() => void take()}>
            {text.take(list.length)}
          </Button>
        </div>
      )}
    </dialog>
  );
}
