import { useEffect, useId, useRef, useState } from 'react';
import { api } from '../api';
import { useEdition, type DeviceCalendars } from '../edition';
import { t } from '../texts';
import type { CalendarFound } from '../types';
import { Button, buttonClass, ChoiceGroup, Field, Icon } from '../ui';

const text = t.calendar;
const MAX_BYTES = 10 * 1024 * 1024;

/** The bare content of a file in base64. */
const contentOf = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '');
    reader.onerror = () => reject(reader.error ?? new Error('unreadable'));
    reader.readAsDataURL(file);
  });

interface Props {
  year: number;
  states: { value: string; label: string }[];
  /** State of the place of work; its holidays are no working days. */
  state: string;
  asksState: boolean;
  home: string;
  work: string;
  /** What happens to the calendar. */
  note: string;
  onState: (state: string) => void;
  onError: (error: string | null) => void;
  onFound: (calendar: CalendarFound) => void;
}

/** Picks a calendar file, or calendars of the device inside the app, has it read and says how to get one. */
export function CalendarFile({ year, states, state, asksState, home, work, note, onState, onError, onFound }: Props) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const device = useEdition()?.calendars;
  const [listed, setListed] = useState<Awaited<ReturnType<DeviceCalendars['list']>>>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const pick = useRef<HTMLHeadingElement>(null);
  // The button that was pressed is gone.
  useEffect(() => pick.current?.focus(), [listed]);

  async function read(file: File | undefined) {
    // The same file can be chosen again.
    if (input.current) input.current.value = '';
    if (!file) return;
    onError(null);
    if (!state) return onError(t.commute.stateNeeded);
    if (file.size > MAX_BYTES) return onError(text.errors.too_large as string);
    await sort(() => contentOf(file));
  }

  /** Has a calendar sorted into days, wherever it comes from. */
  const sort = (content: () => Promise<string>, errors = text.errors) =>
    run(async () => onFound(await api.readCalendar({ year, state, home: home.slice(0, 200), work: work.slice(0, 200), file: await content() })), errors);

  /** `errors` has a sentence for each code. */
  async function run(action: () => Promise<void>, errors: Record<string, string>) {
    setBusy(true);
    try {
      await action();
    } catch (e) {
      onError((e instanceof Error && errors[e.message]) || text.failed);
    } finally {
      setBusy(false);
    }
  }

  function open(calendars: DeviceCalendars) {
    onError(null);
    void run(async () => {
      const list = await calendars.list();
      if (list.length === 0) return onError(text.device.errors.empty as string);
      setListed(list);
      setPicked(list.length === 1 ? list.map((one) => one.id) : []);
    }, text.device.errors);
  }

  function take(calendars: DeviceCalendars) {
    onError(null);
    if (!state) return onError(t.commute.stateNeeded);
    if (picked.length === 0) return onError(text.device.nonePicked);
    void sort(() => calendars.events(year, picked), { ...text.errors, ...text.device.errors });
  }

  return (
    <>
      {asksState && (
        <Field htmlFor={`${id}-state`} label={t.commute.state} hint={t.commute.stateHint}>
          <select id={`${id}-state`} className="ui-input" value={state} onChange={(e) => (onState(e.target.value), onError(null))}>
            <option value="">{t.who.chooseState}</option>
            {states.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </Field>
      )}
      {device && listed.length === 0 && (
        <Button variant="primary" className="calendar-file" busy={busy} onClick={() => open(device)}>
          {text.device.open}
        </Button>
      )}
      {device && listed.length > 0 && (
        <>
          <h3 id={`${id}-device`} ref={pick} tabIndex={-1}>{text.device.pick}</h3>
          <ChoiceGroup
            variant="list"
            labelledBy={`${id}-device`}
            options={listed.map((one) => ({ value: one.id, label: one.name, hint: one.account || undefined }))}
            selected={picked}
            disabled={busy}
            onToggle={(one) => (setPicked(picked.includes(one) ? picked.filter((p) => p !== one) : [...picked, one]), onError(null))}
          />
          <Button variant="primary" className="calendar-file" busy={busy} busyText={text.reading} onClick={() => take(device)}>
            {text.device.read}
          </Button>
        </>
      )}
      {device && <h3>{text.device.orFile}</h3>}
      <label className={buttonClass(device ? 'secondary' : 'primary', 'upload-button calendar-file')} aria-disabled={busy}>
        <span role="status">{busy && !device ? text.reading : text.choose}</span>
        <input ref={input} type="file" className="sr-only" aria-label={text.choose} accept=".ics,.zip,text/calendar,application/zip" disabled={busy} onChange={(e) => void read(e.target.files?.[0])} />
      </label>
      <p className="calendar-note">{note}</p>
      <div className="calendar-exports">
        <h3>{text.exportTitle}</h3>
        {text.exports.map((way) => (
          <details key={way.name}>
            <summary>
              {way.name}
              <Icon name="chevron" />
            </summary>
            <p>{way.text}</p>
          </details>
        ))}
        <p className="calendar-note">{text.exportHint}</p>
      </div>
    </>
  );
}
