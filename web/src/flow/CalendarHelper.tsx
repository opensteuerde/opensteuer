// Fills in the days at work, at home and away from a calendar file. The person answers what the calendar leaves open
// and sees every number before anything is stored (docs/app/e4c-calendar-import.md).

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { api, ApiError } from '../api';
import { t } from '../texts';
import { tt } from '../trips/texts';
import type { CalendarDay, CalendarFound } from '../types';
import { Button, ChoiceGroup, Field, Icon, TextInput } from '../ui';
import { count, daysIn, dayTrips, factsFrom, journeys, kindOf, kindsFor, longStays, mayStay, monthOf, officeDates, startOf, tripOf, waysTo, type Answers, type Kind, type Trip, type Usual } from './calendar';
import { CalendarFile } from './CalendarFile';
import { YES_NO } from './QuestionField';

const text = t.calendar;
const MAX_KM = 5000;
const KINDS: Kind[] = ['trip', 'office', 'home', 'leave', 'sick', 'normal'];
const TRIPS: Trip[] = ['long', 'office', 'home', 'short'];
const USUAL: Usual[] = ['office', 'home', 'free'];
const optionsOf = <V extends string>(values: V[], labels: Record<V, string>) => values.map((value) => ({ value, label: labels[value] }));
const NIGHTS = [
  { value: 'yes', label: t.yes },
  { value: 'no', label: t.no },
];
const wholeWeek = (usual: Usual): Usual[] => [usual, usual, usual, usual, usual, 'free'];

const dayFormat = new Intl.DateTimeFormat('de-DE', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const longFormat = new Intl.DateTimeFormat('de-DE', { weekday: 'short', day: 'numeric', month: 'long', timeZone: 'UTC' });
const shown = (date: string) => dayFormat.format(new Date(date));

function groupBy<T, K>(list: T[], keyOf: (item: T) => K): Map<K, T[]> {
  const groups = new Map<K, T[]>();
  for (const item of list) groups.set(keyOf(item), [...(groups.get(keyOf(item)) ?? []), item]);
  return groups;
}

interface Item {
  key: string;
  label: string;
}

interface Row {
  key: string;
  title: string;
  place: string;
  note: string;
  items: Item[];
  /** What a change of the whole row changes, if that is more than its items. */
  all?: string[];
}

/** One line per title with one answer for all its days; single days on request. */
function Rows<V extends string>({ rows, options, valueOf, onSet }: { rows: Row[]; options: { value: V; label: string }[]; valueOf: (key: string) => V | null; onSet: (keys: string[], value: V) => void }) {
  const open = rows.filter((r) => r.items.some((i) => valueOf(i.key) === null));
  const select = (label: string, keys: string[], affected = keys) => {
    const values = [...new Set(keys.map(valueOf))];
    const mixed = values.length > 1;
    // Two answers fit on two buttons, which saves a tap.
    if (options.length === 2) return <ChoiceGroup label={label} options={options} selected={mixed || !values[0] ? [] : [values[0]]} onToggle={(value) => onSet(affected, value)} />;
    return (
      <select className="ui-input" aria-label={label} value={mixed ? '' : (values[0] ?? '')} onChange={(e) => e.target.value && onSet(affected, e.target.value as V)}>
        <option value="">{mixed ? text.mixed : text.choosePlease}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    );
  };
  return (
    <div className="calendar-rows">
      {rows.length > 2 && open.length > 1 && (
        <div className="calendar-row calendar-row--rest">
          <strong>{text.rest(open.length)}</strong>
          {select(
            text.rest(open.length),
            open.flatMap((r) => r.items.map((i) => i.key)).filter((key) => valueOf(key) === null),
          )}
        </div>
      )}
      {rows.map((row) => (
        <div className="calendar-row" key={row.key}>
          <div>
            <strong>{row.title}</strong>
            {row.place && <span>{row.place}</span>}
            <span>{row.note}</span>
          </div>
          {select(row.title, row.items.map((i) => i.key), row.all)}
          {row.items.length > 1 && (
            <details>
              <summary>
                {text.single}
                <Icon name="chevron" />
              </summary>
              {row.items.map((item) => (
                <div className="calendar-item" key={item.key}>
                  <span>{item.label}</span>
                  {select(`${row.title}, ${item.label}`, [item.key])}
                </div>
              ))}
            </details>
          )}
        </div>
      ))}
    </div>
  );
}

interface Props {
  year: number;
  states: { value: string; label: string }[];
  /** State of the place of work as far as known; empty: it is asked. */
  state: string;
  home: string;
  work: string;
  /** A business has its own questions about the way to work and the car. */
  business: boolean;
  /** Whether a map service may be asked for distances. */
  distanceOffered: boolean;
  disabled: boolean;
  /** The trips stand in a list of their own, so the calendar does not touch them. */
  listed?: boolean;
  /** Whether the question is answered already, by the last part of its key. */
  known: (name: string) => boolean;
  /** Stores the counts, by the last part of the key; false if that failed. */
  onAccept: (facts: Record<string, boolean | string>) => Promise<boolean>;
  /** Only the days at the office are wanted, one by one; takes the place of `onAccept`. */
  onDates?: (dates: string[]) => Promise<boolean>;
  /** What the offer says. */
  offer?: string;
}

/** Says what a calendar file saves before anybody taps on it. */
export function CalendarOffer({ text: words, open, disabled, onOpen }: { text: string; open: string; disabled?: boolean; onOpen: () => void }) {
  return (
    <div className="helper-body calendar-offer">
      <div>
        <strong>{text.offerTitle}</strong>
        <p>{words}</p>
      </div>
      <Button disabled={disabled} aria-haspopup="dialog" onClick={onOpen}>
        {open}
      </Button>
    </div>
  );
}

export function CalendarHelper(props: Props) {
  const [open, setOpen] = useState(false);
  const [accepted, setAccepted] = useState(false);
  return (
    <div className="row helper">
      <CalendarOffer text={props.offer ?? text.offer} open={text.open} disabled={props.disabled} onOpen={() => (setAccepted(false), setOpen(true))} />
      <p role="status" className={accepted ? 'meta' : 'sr-only'}>
        {accepted && text.accepted}
      </p>
      {open && (
        <CalendarDialog
          {...props}
          onClose={() => setOpen(false)}
          onAccept={async (facts) => {
            const stored = await props.onAccept(facts);
            setAccepted(stored);
            return stored;
          }}
          onDates={props.onDates}
        />
      )}
    </div>
  );
}

type StepName = 'file' | 'week' | 'unclear' | 'months' | 'nights' | 'trips' | 'abroad' | 'car' | 'result';

function CalendarDialog({ year, states, state: knownState, home: knownHome, work, business, distanceOffered, listed = false, known, onAccept, onDates, onClose }: Props & { onClose: () => void }) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState<StepName>('file');
  const [state, setState] = useState(knownState);
  const [found, setFound] = useState<CalendarFound | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [usual, setUsual] = useState<'office' | 'home' | 'mixed' | 'unknown' | null>(null);
  const [week, setWeek] = useState(wholeWeek('office'));
  const [wholeYear, setWholeYear] = useState(true);
  const [months, setMonths] = useState({ first: 1, last: 12 });
  const [kinds, setKinds] = useState<Answers['kinds']>({});
  const [nights, setNights] = useState<Answers['nights']>({});
  const [trips, setTrips] = useState<Answers['trips']>({});
  const [wasAbroad, setWasAbroad] = useState<boolean | null>(null);
  const [abroad, setAbroad] = useState<number[]>([]);
  const [missing, setMissing] = useState('0');
  const [ownCar, setOwnCar] = useState<boolean | null>(null);
  const [home, setHome] = useState(knownHome);
  const [km, setKm] = useState<Record<number, string>>({});
  const [notFound, setNotFound] = useState<number[]>([]);

  useEffect(() => dialog.current?.showModal(), []);
  useEffect(() => {
    heading.current?.focus();
    body.current?.scrollTo?.(0, 0);
  }, [step]);

  const answers: Answers = {
    months: wholeYear ? { first: 1, last: 12 } : months,
    week: usual === 'unknown' || usual === null ? 'unknown' : usual === 'mixed' ? week : wholeWeek(usual),
    kinds,
    nights,
    trips,
    abroad: wasAbroad ? abroad : [],
    missing: numberOf(missing, 366) ?? 0,
  };

  // ---- What the steps show ----
  const days = found ? daysIn(found, answers) : [];
  const titleOf = (day: CalendarDay) => found?.series[day.series]?.title || text.untitled;
  const placeOf = (day: CalendarDay) => found?.series[day.series]?.place ?? '';
  const noteOf = (list: CalendarDay[]) => {
    const dates = list.map((d) => d.date);
    return dates.length < 3 ? dates.map(shown).join(', ') : text.range(dates.length, shown(dates[0] as string), shown(dates.at(-1) as string));
  };
  const rowsOf = (list: CalendarDay[], keyOf: (day: CalendarDay) => string): Row[] =>
    [...groupBy(list, keyOf)].map(([key, group]) => {
      const main = group[0] as CalendarDay;
      return { key, title: titleOf(main), place: placeOf(main), note: noteOf(group), items: group.map((d) => ({ key: d.date, label: longFormat.format(new Date(d.date)) })) };
    });
  const bySeries = (day: CalendarDay) => String(day.series);
  const unclear = rowsOf(days.filter((d) => d.kind === null), bySeries);
  const away = found ? journeys(found, answers) : [];
  const overnight: Row[] = [...groupBy(away.filter(mayStay), (j) => j.site)].map(([site, list]) => {
    const all = list.flatMap((j) => j.days);
    const main = all[0] as CalendarDay;
    const items = list.map((j) => ({ key: startOf(j), label: j.days.length > 1 ? `${shown(startOf(j))} bis ${shown((j.days.at(-1) as CalendarDay).date)}` : shown(startOf(j)) }));
    return { key: String(site), title: titleOf(main), place: placeOf(main), note: items.length === 1 ? (items[0] as Item).label : noteOf(all), items };
  });
  const single = found ? rowsOf(dayTrips(found, answers), (d) => `${d.site}/${d.long}`) : [];
  /** One representative day for every place somebody went to. */
  const sites = new Map(away.map((j) => [j.site, j.days[0] as CalendarDay]));
  const ways = found ? waysTo(found, answers) : new Map<number, number>();
  const steps: StepName[] = [
    'file',
    'week',
    ...(unclear.length > 0 ? (['unclear'] as const) : []),
    'months',
    ...(overnight.length > 0 ? (['nights'] as const) : []),
    ...(single.length > 0 ? (['trips'] as const) : []),
    ...(sites.size > 0 && !onDates ? (['abroad'] as const) : []),
    ...(sites.size > 0 && !business && !listed && !onDates ? (['car'] as const) : []),
    'result',
  ];
  const counts = found ? count(found, year, answers) : null;
  const nightOf = (key: string) => (nights[key] === undefined ? null : nights[key] ? 'yes' : 'no');
  const dayOf = (key: string) => days.find((d) => d.date === key) as CalendarDay;
  const carKm = ownCar === null ? null : ownCar ? [...ways].reduce((sum, [site, n]) => sum + n * (numberOf(km[site] ?? '', MAX_KM) ?? 0), 0) : 0;

  /** What is still wrong on this step, or null. */
  function problem(): string | null {
    const open = (rows: Row[], valueOf: (key: string) => unknown) => rows.filter((r) => r.items.some((i) => valueOf(i.key) === null)).length;
    const unanswered = (n: number) => (n > 0 ? text.answersMissing(n) : null);
    switch (step) {
      case 'week':
        if (usual === null) return text.weekNeeded;
        return answers.months.last < answers.months.first ? t.commute.monthsWrong : null;
      case 'unclear':
        return unanswered(open(unclear, (key) => kindOf(dayOf(key), answers)));
      case 'months':
        return numberOf(missing, 366) === null ? text.missingWrong : null;
      case 'nights':
        return unanswered(open(overnight, nightOf));
      case 'trips':
        return unanswered(open(single, (key) => tripOf(dayOf(key), answers)));
      case 'abroad':
        if (wasAbroad === null) return text.abroadNeeded;
        return wasAbroad && !abroad.some((site) => sites.has(site)) ? text.abroadNone : null;
      case 'car':
        if (ownCar === null) return text.carNeeded;
        return ownCar && [...ways.keys()].some((site) => numberOf(km[site] ?? '', MAX_KM) === null) ? text.kilometresWrong : null;
      default:
        return null;
    }
  }

  async function next() {
    if (busy || step === 'file' || !counts) return;
    const wrong = problem();
    setError(wrong);
    if (wrong) return;
    if (step !== 'result') return setStep(steps[steps.indexOf(step) + 1] as StepName);
    setBusy(true);
    if (await (onDates && found ? onDates(officeDates(found, year, answers)) : onAccept(factsFrom(counts, business ? null : carKm, business, known)))) return onClose();
    setBusy(false);
    setError(t.saveFailed);
  }

  function back() {
    setError(null);
    setStep(steps[steps.indexOf(step) - 1] as StepName);
  }

  /** Asks for every place without kilometres, one after the other; only after a tap that names them. */
  async function lookUp(open: number[]) {
    if (!home.trim()) return setError(t.commute.bothNeeded);
    setBusy(true);
    setError(null);
    const failed: number[] = [];
    for (const site of open) {
      try {
        const answer = await api.distance({ home, work: placeOf(sites.get(site) as CalendarDay) });
        if (answer.km === null) failed.push(site);
        else setKm((old) => ({ ...old, [site]: String(answer.km) }));
      } catch (e) {
        if (e instanceof ApiError && e.status === 422 && e.message !== 'home_not_found') failed.push(site);
        else {
          setError((e instanceof ApiError && t.commute.errors[e.message]) || t.commute.distanceFailed);
          break;
        }
      }
    }
    setNotFound(failed);
    setBusy(false);
  }

  const setKind = (keys: string[], kind: Kind) => {
    if (!found) return;
    setError(null);
    setKinds((old) => ({ ...old, ...kindsFor(keys.map(dayOf), kind, found.holidays) }));
  };
  const fill = (keys: string[], value: Trip) => {
    setError(null);
    setTrips((old) => ({ ...old, ...Object.fromEntries(keys.map((k) => [k, value])) }));
  };
  const month = (name: 'first' | 'last') => (
    <Field htmlFor={`${id}-${name}`} label={name === 'first' ? t.commute.from : t.commute.until}>
      <select id={`${id}-${name}`} className="ui-input" value={months[name]} onChange={(e) => setMonths({ ...months, [name]: Number(e.target.value) })}>
        {t.commute.months.map((label, i) => (
          <option key={label} value={i + 1}>
            {label}
          </option>
        ))}
      </select>
    </Field>
  );

  const views: Record<StepName, () => { title: string; intro: string; content: ReactNode }> = {
    file: () => ({
      title: text.title,
      intro: text.intro,
      content: <CalendarFile year={year} states={states} state={state} asksState={!knownState} home={knownHome} work={work} note={text.privacy} onState={setState} onError={setError} onFound={(calendar) => (setFound(calendar), setStep('week'))} />,
    }),
    week: () => ({
      title: text.week,
      intro: text.weekIntro,
      content: (
        <>
          <ChoiceGroup
            variant="list"
            labelledBy={`${id}-title`}
            options={(['office', 'home', 'mixed', 'unknown'] as const).map((value) => ({ value, label: text.weekOptions[value], hint: value === 'unknown' ? text.unknownHint : undefined }))}
            selected={usual ? [usual] : []}
            onToggle={(value) => (setUsual(value), setError(null))}
          />
          {usual === 'mixed' &&
            text.weekdays.map((name, i) => (
              <Field key={name} labelId={`${id}-day-${i}`} label={name} className="calendar-weekday">
                <ChoiceGroup labelledBy={`${id}-day-${i}`} options={optionsOf(USUAL, text.usual)} selected={[week[i] as Usual]} onToggle={(value) => setWeek(week.map((old, n) => (n === i ? value : old)))} />
              </Field>
            ))}
          <Field labelId={`${id}-year`} label={t.commute.wholeYear}>
            <ChoiceGroup labelledBy={`${id}-year`} options={YES_NO} selected={[wholeYear]} onToggle={setWholeYear} />
          </Field>
          {!wholeYear && month('first')}
          {!wholeYear && month('last')}
        </>
      ),
    }),
    unclear: () => ({
      title: text.unclear,
      intro: text.unclearIntro,
      content: <Rows rows={unclear} options={optionsOf(KINDS, text.kinds)} valueOf={(key) => kindOf(dayOf(key), answers)} onSet={setKind} />,
    }),
    months: () => ({
      title: text.monthsTitle,
      intro: text.monthsIntro,
      content: (
        <>
          <div className="calendar-months">
            {t.commute.months.map((name, i) => {
              if (!found || i + 1 < answers.months.first || i + 1 > answers.months.last) return null;
              const inMonth = days.filter((d) => monthOf(d.date) === i + 1);
              // How a trip went is asked later, and the missing leave belongs to no month.
              const later = Object.fromEntries(inMonth.map((d) => [d.date, 'short' as const]));
              const numbers = count(found, year, { ...answers, months: { first: i + 1, last: i + 1 }, nights: {}, trips: later, missing: 0 });
              const parts = (['office', 'home', 'trips', 'leave', 'sick', 'unknown'] as const).filter((k) => numbers[k] > 0).map((k) => `${numbers[k]} ${text.monthCounts[k]}`);
              const rows = rowsOf(inMonth, (d) => `${d.series}/${d.kind}`).map((row) => {
                const first = dayOf((row.items[0] as Item).key);
                return { ...row, all: days.filter((d) => d.series === first.series && d.kind === first.kind).map((d) => d.date) };
              });
              return (
                <details key={name}>
                  <summary>
                    <strong>{name}</strong>
                    <span>{text.monthLine(parts)}</span>
                    <Icon name="chevron" />
                  </summary>
                  {rows.length > 0 ? <Rows rows={rows} options={optionsOf(KINDS, text.kinds)} valueOf={(key) => kindOf(dayOf(key), answers)} onSet={setKind} /> : <p>{text.monthEmpty}</p>}
                </details>
              );
            })}
          </div>
          {!onDates && <Field htmlFor={`${id}-missing`} label={text.missing} hint={text.missingHint((counts?.leave ?? 0) + (counts?.sick ?? 0))}>
            <TextInput id={`${id}-missing`} className="ui-input--number" inputMode="numeric" autoComplete="off" value={missing} onChange={(e) => (setMissing(e.target.value), setError(null))} />
          </Field>}
        </>
      ),
    }),
    nights: () => ({
      title: text.nights,
      intro: text.nightsIntro,
      content: <Rows rows={overnight} options={NIGHTS} valueOf={nightOf} onSet={(keys, value) => (setNights((old) => ({ ...old, ...Object.fromEntries(keys.map((k) => [k, value === 'yes'])) })), setError(null))} />,
    }),
    trips: () => ({
      title: text.trips,
      intro: text.tripsIntro,
      content: <Rows rows={single} options={optionsOf(TRIPS, text.tripKinds)} valueOf={(key) => tripOf(dayOf(key), answers)} onSet={fill} />,
    }),
    abroad: () => ({
      title: text.abroad,
      intro: text.abroadIntro,
      content: (
        <>
          <ChoiceGroup labelledBy={`${id}-title`} options={YES_NO} selected={wasAbroad === null ? [] : [wasAbroad]} onToggle={(value) => (setWasAbroad(value), setError(null))} />
          {wasAbroad && (
            <Field labelId={`${id}-which`} label={text.abroadWhich}>
              <ChoiceGroup
                variant="list"
                labelledBy={`${id}-which`}
                options={[...sites].map(([site, day]) => ({ value: site, label: titleOf(day), hint: placeOf(day) || undefined }))}
                selected={abroad}
                onToggle={(site) => (setAbroad(abroad.includes(site) ? abroad.filter((s) => s !== site) : [...abroad, site]), setError(null))}
              />
            </Field>
          )}
        </>
      ),
    }),
    car: () => {
      const open = [...ways.keys()].filter((site) => !(km[site] ?? '').trim() && placeOf(sites.get(site) as CalendarDay));
      return {
        title: text.car,
        intro: text.carIntro,
        content: (
          <>
            <ChoiceGroup labelledBy={`${id}-title`} options={YES_NO} selected={ownCar === null ? [] : [ownCar]} onToggle={(value) => (setOwnCar(value), setError(null))} />
            {ownCar && (
              <>
                <p>{text.carWhich}</p>
                <div className="calendar-rows">
                  {[...ways].map(([site, n]) => {
                    const day = sites.get(site) as CalendarDay;
                    return (
                      <div className="calendar-row" key={site}>
                        <div>
                          <strong>{titleOf(day)}</strong>
                          {placeOf(day) && <span>{placeOf(day)}</span>}
                          <span>{text.ways(n)}</span>
                          {notFound.includes(site) && !(km[site] ?? '').trim() && <span className="calendar-missing">{text.notFound}</span>}
                        </div>
                        <TextInput
                          className="ui-input--number"
                          inputMode="numeric"
                          autoComplete="off"
                          placeholder="km"
                          aria-label={text.kilometresOf(titleOf(day))}
                          value={km[site] ?? ''}
                          onChange={(e) => (setKm({ ...km, [site]: e.target.value }), setError(null))}
                        />
                      </div>
                    );
                  })}
                </div>
                {distanceOffered && open.length > 0 && (
                  <div className="calendar-lookup">
                    {!knownHome && (
                      <Field htmlFor={`${id}-home`} label={t.commute.home} hint={t.commute.addressHint}>
                        <TextInput id={`${id}-home`} autoComplete="street-address" maxLength={200} value={home} onChange={(e) => (setHome(e.target.value), setError(null))} />
                      </Field>
                    )}
                    <Button busy={busy} busyText={t.commute.calculating} onClick={() => void lookUp(open)}>
                      {text.lookUp(open.length)}
                    </Button>
                    <p className="calendar-note">{text.lookUpPrivacy}</p>
                  </div>
                )}
                {distanceOffered && (
                  <p className="calendar-note">
                    <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                      {t.commute.attribution}
                    </a>
                  </p>
                )}
              </>
            )}
          </>
        ),
      };
    },
    result: () => {
      const lines = counts
        ? [
            ...(business ? [] : [[text.results.office, counts.office]]),
            ...(onDates ? [] : [[text.results.home, counts.home]]),
            ...(counts.trips > 0 && !onDates ? [[text.results.full, counts.full], [text.results.partial, counts.partial]] : []),
            ...(carKm ? [[text.results.car, carKm]] : []),
          ]
        : [];
      const far = found ? longStays(found, answers) : [];
      const notes = counts
        ? [
            counts.unknown > 0 && text.unknown(counts.unknown),
            (found?.unread ?? 0) > 0 && text.unread(found?.unread ?? 0),
            !onDates && counts.fullAbroad + counts.partialAbroad > 0 && text.abroadLater(counts.fullAbroad, counts.partialAbroad),
            listed && counts.trips > 0 && tt.calendar.inList,
            business && counts.office > 0 && text.businessOffice(counts.office),
            !onDates && far.length > 0 && text.tooLong(far.map((site) => titleOf(sites.get(site) as CalendarDay)).join(', ')),
          ].filter((note) => note !== false)
        : [];
      return {
        title: text.result,
        intro: onDates ? text.datesIntro : ['commuting_days', 'home_office_days', 'travel_days_full', 'travel_days_partial', 'travel_car_km'].some(known) ? text.replaces : text.resultIntro,
        content: (
          <>
            <dl className="proposal-values">
              {lines.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{Number(value).toLocaleString('de-DE')}</dd>
                </div>
              ))}
            </dl>
            {notes.map((note) => (
              <p className="proposal-note" key={note}>
                {note}
              </p>
            ))}
          </>
        ),
      };
    },
  };
  const view = views[step]();

  // The dialog stands inside the form of the step, which Enter must not send.
  const onEnter = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return;
    e.preventDefault();
    void next();
  };

  return (
    <dialog ref={dialog} className="proposal calendar" aria-labelledby={`${id}-title`} onClose={onClose} onKeyDown={onEnter}>
      <div className="calendar-head">
        <h2 id={`${id}-title`} ref={heading} tabIndex={-1}>
          {view.title}
        </h2>
        <Button variant="quiet" aria-label={text.cancel} disabled={busy && step === 'result'} onClick={onClose}>
          <Icon name="close" />
        </Button>
      </div>
      <div className="proposal-body" ref={body} tabIndex={0} role="group" aria-labelledby={`${id}-title`}>
        <p>{view.intro}</p>
        {view.content}
      </div>
      {error && (
        <p role="alert" className="ui-field-error">
          {error}
        </p>
      )}
      {step !== 'file' && (
        <div className="proposal-actions">
          <Button disabled={busy} onClick={back}>
            {text.back}
          </Button>
          <Button variant="primary" disabled={busy} onClick={() => void next()}>
            {step === 'result' ? text.accept : text.next}
          </Button>
        </div>
      )}
    </dialog>
  );
}

/** A whole number up to the limit; an empty field is zero, anything else null. */
function numberOf(value: string, most: number): number | null {
  const plain = value.trim() || '0';
  return /^\d{1,4}$/.test(plain) && Number(plain) <= most ? Number(plain) : null;
}
