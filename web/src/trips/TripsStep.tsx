// The step about business trips: how to enter them, the company car, the list and the form of one trip
// (docs/app/e4d-trips.md). The yearly questions stay in FieldsView and are shown for who knows the days.

import { useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { need } from '../conditions';
import { ActionBar, BackLink, SubmitButton } from '../flow/ActionBar';
import { collect, draftsOf, mergedValues } from '../flow/drafts';
import { QuestionField, YES_NO } from '../flow/QuestionField';
import { useStore } from '../hooks';
import { formatMoney } from '../money';
import { nextStep, planSteps, type Case, type FieldsStep, type Step } from '../plan';
import { factChanges, together, withSeen } from '../save';
import { t } from '../texts';
import { Button, buttonClass, ChoiceGroup, Icon } from '../ui';
import { ApiError } from '../api';
import { tripsApi, type ShownTrip, type Stored, type TripIn, type Way } from './api';
import { CalendarTrips } from './CalendarTrips';
import { Confirm, Screen } from './Screen';
import { saidBy, useTripChange, useTrips } from './state';
import { tt } from './texts';
import { draftOf, emptyDraft, lengthOf, partsOf, showDay, showRange, type Draft } from './trip';
import { TripForm } from './TripForm';
import './trips.css';

export interface TripsStepProps {
  case: Case;
  step: FieldsStep;
  id: number;
  back: string;
  onDone: (to: Step | string, complete?: boolean) => void;
  tip?: ReactNode;
  /** The yearly questions, with a way to the list. */
  totals: (extra: { toTrips: () => Promise<void> }) => ReactNode;
}

interface Open {
  /** The trip that is changed; null for a new one. */
  own: string | null;
  draft: Draft;
  /** Days between departure and return, kept when a copy gets a new date. */
  length: number;
  title: string;
}

const part = (key: string) => key.slice(key.lastIndexOf('.') + 1);
const FILLED = /^(travel_(?!driver)|trip_abroad_)/;

/** Whether the yearly questions have answers that would be missed. */
function hasTotals(c: Case, source: string): boolean {
  const prefix = `src.${source}.`;
  return Object.entries(c.values).some(([key, value]) => key.startsWith(prefix) && FILLED.test(part(key)) && value !== false && !/^0(\.0+)?$/.test(String(value)));
}

const blank = (title = tt.form.add): Open => ({ own: null, draft: emptyDraft(), length: 0, title });

export function TripsStep(props: TripsStepProps) {
  const { case: c, step, id, back, onDone, tip, totals } = props;
  const source = step.unit;
  const employed = c.assessment.entities.find((e) => e.id === source)?.source_kind === 'employment';
  const store = useStore();
  const apply = useTripChange(id, source);
  const way = c.assessment.trips?.[source];
  const view = useTrips(id, source, way === 'trips').data;
  const [open, setOpen] = useState<Open | null>(null);
  /** Counts the opened forms, so that the next trip starts with empty fields. */
  const [turn, setTurn] = useState(0);
  const [saved, setSaved] = useState<string | null>(null);
  const [removed, setRemoved] = useState<ShownTrip | null>(null);
  const [asking, setAsking] = useState<'replace' | 'leave' | 'calendar' | null>(null);
  const [changesCar, setChangesCar] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const driver = step.questions.filter((q) => part(q.key).startsWith('travel_driver'));
  const [drafts, setDrafts] = useState(() => draftsOf(driver, c.values));
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function run<T>(action: () => Promise<T>): Promise<T | null> {
    if (busy) return null;
    setBusy(true);
    setFailure(null);
    try {
      return await action();
    } catch (e) {
      setFailure(saidBy(e));
      return null;
    } finally {
      setBusy(false);
    }
  }
  const change = (request: () => Promise<Stored>) => run(() => apply(request()));

  async function choose(next: Way, replace = false, then: 'calendar' | null = null) {
    await run(async () => {
      try {
        await apply(tripsApi.choose(id, source, next, replace));
        setAsking(then);
      } catch (e) {
        if (!(e instanceof ApiError && e.message === 'existing_needed') || replace) throw e;
        setAsking('replace');
      }
    });
  }

  /** Stores the answers of this step and goes on. */
  async function finish(facts: Record<string, boolean | string | null>) {
    const values = { ...c.values };
    for (const [key, value] of Object.entries(facts)) {
      if (value === null) delete values[key];
      else values[key] = value;
    }
    const interview = withSeen(c.assessment.interview, step.id);
    const next: Case = { ...c, values, assessment: { ...c.assessment, interview } };
    const to = nextStep(next, planSteps(next), step.id);
    if (await run(async () => (await store(id, together(factChanges(c, facts), { interview })), true))) onDone(to, true);
  }

  const error = failure && (
    <p role="alert" className="ui-field-error">
      {failure}
    </p>
  );

  // With several employers the tile does not say who sent the person away.
  const away = step.questions.find((q) => part(q.key) === 'business_travel');
  if (away && c.values[away.key] !== true && way !== 'trips' && !hasTotals(c, source)) {
    const said = c.values[away.key];
    const title = away.text?.question ?? step.title;
    return (
      <Screen key="away" step={step} employed={employed} title={title} intro={away.text?.hint ?? undefined} tip={tip}>
        <ChoiceGroup
          label={title}
          options={YES_NO}
          selected={typeof said === 'boolean' ? [said] : []}
          disabled={busy}
          autoFocusFirst
          className="trips-answer"
          onToggle={(yes) => void (yes ? run(() => store(id, { facts: { [away.key]: true } })) : finish({ [away.key]: false }))}
        />
        <ActionBar>
          {error}
          <div className="action-row">
            <BackLink to={back} />
            <Button disabled={busy} onClick={() => void finish({})}>
              {t.step.skip}
            </Button>
          </div>
        </ActionBar>
      </Screen>
    );
  }

  if (way === 'totals' || (!way && hasTotals(c, source))) {
    return (
      <>
        {totals({ toTrips: () => choose('trips') })}
        {failure && (
          <p role="alert" className="ui-field-error">
            {failure}
          </p>
        )}
        {asking === 'replace' && (
          <Confirm title={tt.way.replaceTitle} yes={tt.way.replaceYes} busy={busy} onYes={() => void choose('trips', true)} onClose={() => setAsking(null)}>
            <p>{tt.way.replace}</p>
            <p>{tt.way.replaceUndo}</p>
            {error}
          </Confirm>
        )}
      </>
    );
  }

  if (!way) {
    return (
      <Screen key="way" step={step} employed={employed} title={tt.way.title} tip={tip}>
        <ChoiceGroup<Way | 'calendar'>
          variant="list"
          className="trips-way"
          label={tt.way.title}
          options={[
            { value: 'trips', label: tt.way.trips, hint: tt.way.tripsHint },
            { value: 'calendar', label: tt.way.calendar, hint: tt.way.calendarHint },
            { value: 'totals', label: tt.way.totals, hint: tt.way.totalsHint },
          ]}
          selected={[]}
          disabled={busy}
          autoFocusFirst
          onToggle={(value) => void (value === 'calendar' ? choose('trips', false, 'calendar') : choose(value))}
        />
        <ActionBar>
          {error}
          <div className="action-row">
            <BackLink to={back} />
          </div>
        </ActionBar>
      </Screen>
    );
  }

  if (!view) return <p className="muted">{t.loading}</p>;

  if (view.employed && changesCar) {
    return (
      <Screen key="car" step={step} employed={employed} title={tt.car.title} intro={tt.car.intro} tip={tip}>
        <ChoiceGroup
          label={tt.car.title}
          options={[
            { value: true, label: tt.car.yes },
            { value: false, label: tt.car.no },
          ]}
          selected={view.company_car === null ? [] : [view.company_car]}
          disabled={busy}
          autoFocusFirst
          className="trips-answer"
          onToggle={(value) => void change(() => tripsApi.companyCar(id, source, value)).then((done) => done && setChangesCar(false))}
        />
        <ActionBar>
          {error}
          <div className="action-row">
            <Button variant="quiet" onClick={() => setChangesCar(false)}>
              {tt.form.cancel}
            </Button>
          </div>
        </ActionBar>
      </Screen>
    );
  }

  const trips = [...view.trips].sort((a, b) => a.trip.start.localeCompare(b.trip.start));
  const places = (c.catalogue.questions.find((q) => q.key === 'src.{source}.trip_abroad_{n}_place')?.options ?? []);
  const placeName = (place: string) => places.find((o) => o.value === place)?.label ?? place;
  const first = trips.length === 0 && removed === null && !view.typed;

  const settings = (
    <div className="side-actions trips-settings">
      {view.employed && view.company_car !== null && (
        <span className="meta">
          {tt.car.line(view.company_car === true)}{' '}
          <Button variant="link" disabled={busy} aria-label={`${tt.car.line(view.company_car === true)}: ${tt.car.change}`} onClick={() => setChangesCar(true)}>
            {tt.car.change}
          </Button>
        </span>
      )}
      {first && (
        <Button variant="link" disabled={busy} aria-haspopup="dialog" onClick={() => setAsking('calendar')}>
          {tt.list.calendar}
        </Button>
      )}
      <Button variant="link" disabled={busy} onClick={() => (trips.length > 0 ? setAsking('leave') : void choose('totals'))}>
        {tt.way.toTotals}
      </Button>
    </div>
  );
  const start = (next: Open) => {
    setOpen(next);
    setTurn(turn + 1);
    setSaved(null);
    setRemoved(null);
    setFailure(null);
  };
  const calendar = asking === 'calendar' && (
    <CalendarTrips
      case={c}
      source={source}
      trips={view.trips}
      onClose={() => setAsking(null)}
      onTake={async (found) => {
        const done = await change(() => tripsApi.add(id, source, found));
        if (!done) return false;
        setOpen(null);
        setAsking(null);
        setSaved(tt.calendar.taken(found.length));
        return true;
      }}
      failure={failure}
    />
  );

  if (open || first) {
    const now = open ?? blank();
    return (
      <>
        <TripForm
          key={turn}
          id={id}
          year={c.assessment.year}
          step={step}
          source={source}
          view={view}
          places={places}
          start={now.draft}
          own={now.own}
          length={now.length}
          title={now.title}
          saved={saved}
          tip={tip}
          opens={trips.at(-1)?.trip.start.slice(0, 7) ?? `${c.assessment.year}-01`}
          onCompanyCar={(has) => void change(() => tripsApi.companyCar(id, source, has))}
          footer={first ? settings : undefined}
          back={first ? <BackLink to={back} /> : undefined}
          onCancel={() => (setOpen(null), setSaved(null))}
          onSave={(list) => apply(now.own ? tripsApi.change(id, source, now.own, list[0] as TripIn) : tripsApi.add(id, source, list))}
          onSaved={(amount, count, another) => {
            setSaved(tt.form.saved(formatMoney(amount), count));
            setRemoved(null);
            setTurn(turn + 1);
            setOpen(another ? blank() : null);
          }}
        />
        {calendar}
      </>
    );
  }

  async function remove(shown: ShownTrip) {
    if (!(await change(() => tripsApi.remove(id, source, shown.trip.id)))) return;
    setSaved(null);
    setRemoved(shown);
  }

  async function restore({ trip: { id: _, ...trip } }: ShownTrip) {
    if (await change(() => tripsApi.add(id, source, [trip as TripIn]))) setRemoved(null);
  }

  function next() {
    if (trips.length === 0) return setFailure(tt.list.needOne);
    const collected = collect(driver, drafts, c.values, 'strict');
    setErrors(collected.errors);
    if (Object.keys(collected.errors).length === 0) void finish(collected.changes);
  }

  const merged = mergedValues(driver, drafts, c.values);
  const asked = driver.filter((q) => need(q, merged) !== 'hidden');
  const notes = [...view.long_stays.map((s) => tt.list.longStay(s.place, showDay(s.from, 'full'))), ...view.from_january.map((place) => tt.list.fromJanuary(place, c.assessment.year))];

  return (
    <>
      <Screen key="list" step={step} employed={employed} title={tt.list.title} intro={trips.length === 0 ? tt.list.emptyHint : undefined} tip={tip} onSubmit={next}>
        {view.typed && (
          <div className="proposal-note trips-repair" role="alert">
            <p>{tt.list.changed}</p>
            <Button busy={busy} onClick={() => void choose('trips', true)}>
              {tt.list.repair}
            </Button>
          </div>
        )}
        <div className="trips-said" role="status">
          {saved && <p>{saved}</p>}
          {removed && (
            <p>
              {tt.list.removed(removed.trip.place)}{' '}
              <Button variant="link" disabled={busy} onClick={() => void restore(removed)}>
                {tt.list.undo}
              </Button>
            </p>
          )}
        </div>
        <div className="side-actions trips-add">
          <Button disabled={busy} data-autofocus="" onClick={() => start(blank())}>
            <Icon name="plus" />
            {trips.length === 0 ? tt.list.first : tt.list.another}
          </Button>
          <Button disabled={busy} aria-haspopup="dialog" onClick={() => (setFailure(null), setAsking('calendar'))}>
            {tt.list.calendar}
          </Button>
        </div>
        {trips.length > 0 && (
          <div className="card trips-list">
            <ul>
              {trips.map((shown) => {
                const { trip } = shown;
                const abroad = [...new Set(shown.days.map((d) => d.country).filter((p) => p !== 'germany'))].map(placeName);
                return (
                  <li key={trip.id}>
                    <button type="button" className="trips-open" disabled={busy} onClick={() => start({ own: trip.id, draft: draftOf(trip), length: lengthOf(draftOf(trip)), title: tt.form.edit })}>
                      <span className="trips-when">{showRange(trip)}</span>
                      <span className="trips-what">
                        <strong>{trip.place}</strong>
                        <span>{[trip.purpose, ...abroad].filter(Boolean).join(', ')}</span>
                        <span>{partsOf(shown)}</span>
                      </span>
                      <span className="trips-amount">{formatMoney(shown.amount)}</span>
                      <span className="sr-only">{tt.list.edit}</span>
                    </button>
                    <span className="trips-tools">
                      <Button
                        variant="quiet"
                        disabled={busy}
                        title={tt.list.copy}
                        aria-label={tt.list.copyOf(trip.place)}
                        onClick={() => {
                          const draft = draftOf(trip);
                          start({ own: null, draft: { ...draft, from: '', to: '', hours: draft.hours === 'exact' && lengthOf(draft) > 0 ? 'long' : draft.hours }, length: lengthOf(draft), title: tt.form.again });
                        }}
                      >
                        <Icon name="copy" />
                      </Button>
                      <Button variant="quiet" disabled={busy} title={tt.list.remove(trip.place)} aria-label={tt.list.remove(`${trip.place}, ${showRange(trip)}`)} onClick={() => void remove(shown)}>
                        <Icon name="remove" />
                      </Button>
                    </span>
                  </li>
                );
              })}
            </ul>
            <p className="trips-total">
              <span>
                {tt.list.total(trips.length)}
                <small>{tt.list.totalHint}</small>
              </span>
              <strong>{formatMoney(view.total)}</strong>
            </p>
          </div>
        )}
        {notes.map((note) => (
          <p className="proposal-note" key={note}>
            {note}
          </p>
        ))}
        {asked.length > 0 && (
          <details className="more" open={driver.some((q) => c.values[q.key] !== undefined && c.values[q.key] !== false) || undefined}>
            <summary>
              <span>{t.step.more}</span>
              <span className="more-names">{driver[0]?.text?.label}</span>
              <Icon name="chevron" />
            </summary>
            <div className="ledger">
              {asked.map((q) => (
                <QuestionField
                  key={q.key}
                  question={q}
                  single={false}
                  value={drafts[q.key]}
                  error={errors[q.key]}
                  disabled={busy}
                  onChange={(value) => {
                    setDrafts((old) => ({ ...old, [q.key]: value }));
                    setErrors({});
                  }}
                />
              ))}
            </div>
          </details>
        )}
        {trips.length > 0 && (
          <div className="side-actions">
            <Link to={`/fall/${id}/reisen/${source}`} className={buttonClass()}>
              {tt.list.print}
            </Link>
            <span className="meta">{tt.list.printHint}</span>
          </div>
        )}
        {settings}
        <ActionBar>
          {error}
          <div className="action-row">
            <BackLink to={back} />
            <SubmitButton busy={busy}>{t.step.next}</SubmitButton>
          </div>
        </ActionBar>
      </Screen>
      {calendar}
      {asking === 'leave' && (
        <Confirm title={tt.way.leaveTitle} yes={tt.way.leaveYes} busy={busy} onYes={() => void choose('totals')} onClose={() => setAsking(null)}>
          <p>{tt.way.leave}</p>
          {error}
        </Confirm>
      )}
    </>
  );
}
