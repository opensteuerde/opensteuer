/** `/personen`: who files, with all their years. Shown instead of a case as soon as there is more than one. */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useId, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { ApiError, api } from '../api';
import { Failed } from '../components/Failed';
import { ExportCase, ImportCase } from '../dashboard/CaseActions';
import { CaseSkeleton } from '../dashboard/CaseView';
import { caseLink, otherYearLink } from '../dashboard/links';
import { NoCase } from '../dashboard/NoCase';
import { d } from '../dashboard/texts';
import { useCases, useSummaries, type Summary } from '../dashboard/useCases';
import { useYears } from '../hooks';
import { absMoney, formatMoney } from '../money';
import { t } from '../texts';
import type { Assessment, Years } from '../types';
import { Button, buttonClass, Field, Icon, TextInput } from '../ui';
import { dueText } from './due';
import { initials, labelFor, peopleOf, personsOf, sourceFor, startable, type People } from './model';
import { p } from './texts';
import './people.css';

export function PeoplePage() {
  const cases = useCases();
  const years = useYears();
  const summaries = useSummaries(cases.data ?? []);
  useEffect(() => {
    document.title = `${p.manage} | opensteuer`;
  }, []);
  if (cases.isError || years.isError) {
    return <Failed />;
  }
  if (!cases.data || !years.data) return <CaseSkeleton />;
  if (cases.data.length === 0) return <NoCase />;
  return (
    <div className="pp">
      <h1 className="question">{p.title}</h1>
      <ul className="pp-list">
        {peopleOf(cases.data).map((people) => (
          <Entry key={people.key} people={people} years={years.data} summaries={summaries} />
        ))}
      </ul>
      <div className="pp-actions">
        <Link to="/start" className={buttonClass('secondary')}>
          <Icon name="plus" />
          {p.another}
        </Link>
        <ImportCase />
      </div>
    </div>
  );
}

function Entry({ people, years, summaries }: { people: People; years: Years; summaries: Map<number, Summary> }) {
  const id = useId();
  const [editing, setEditing] = useState(false);
  const name = people.label || d.unnamed;
  const { next, earlier } = startable(people, years.years, years.deadlines);
  const start = (year: number) => (
    <li key={year}>
      <Link to={otherYearLink(sourceFor(people, year).id, year)} className="pp-start">
        <Icon name="plus" size={20} />
        <strong>{p.begin(year)}</strong>
        <span>{dueText(year, years.deadlines[year])}</span>
      </Link>
    </li>
  );
  return (
    <li className="pp-entry">
      <div className="pp-who">
        <span className="pp-mark" aria-hidden="true">
          {initials(name)}
        </span>
        <h2 id={id}>{name}</h2>
        <Button variant="quiet" aria-expanded={editing} aria-label={editing ? undefined : p.editNamed(name)} onClick={() => setEditing(!editing)}>
          {editing ? p.close : p.edit}
        </Button>
      </div>
      {editing ? (
        <Edit people={people} name={name} />
      ) : (
        <div className="pp-years">
          <ul aria-labelledby={id}>
            {people.cases.map((a) => (
              <Year key={a.id} a={a} summary={summaries.get(a.id)} />
            ))}
            {next !== null && start(next)}
            {earlier.length > 0 && (
              <li className="pp-earlier">
                <span>{p.earlier}</span>
                {earlier.map((year) => (
                  <Link key={year} to={otherYearLink(sourceFor(people, year).id, year)} className={buttonClass('secondary')} aria-label={p.begin(year)}>
                    {year}
                  </Link>
                ))}
              </li>
            )}
          </ul>
        </div>
      )}
    </li>
  );
}

function Year({ a, summary }: { a: Assessment; summary: Summary | undefined }) {
  const { state, open = 0, total } = summary ?? {};
  const settled = state === 'refund' || state === 'payment' || state === 'even';
  const finished = settled && open === 0;
  return (
    <li>
      <Link to={caseLink(a.id)} className="pp-year">
        <strong>{a.year}</strong>
        <span className={finished ? 'pp-state pp-state--done' : `pp-state${state === 'conflict' ? ' pp-state--missing' : ''}`}>
          {finished && <Icon name="check" />}
          {/* The empty line keeps its height while the result is loading. */}
          {!state ? '\u00a0' : settled && open > 0 ? `${p.state.progress}, ${p.openSteps(open)}` : p.state[state]}
        </span>
        {finished && total !== undefined && (
          <span className={`pp-amount${state === 'refund' ? ' pp-amount--refund' : ''}`}>{state === 'even' ? p.even : `${formatMoney(absMoney(total))} ${p[state]}`}</span>
        )}
        <Icon name="next" size={20} />
      </Link>
    </li>
  );
}

/** Names, files and the way out; everything that is not needed to go on with a year. */
function Edit({ people, name }: { people: People; name: string }) {
  const client = useQueryClient();
  const id = useId();
  const newest = people.cases[0] as Assessment;
  const persons = personsOf(newest);
  const [names, setNames] = useState(() => (persons.length > 0 ? persons.map((e) => e.label ?? '') : [people.label]));
  const [asked, setAsked] = useState<Assessment | 'all' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const label = labelFor(names);
  const changed = label !== people.label || persons.some((e, i) => (e.label ?? '') !== names[i]?.trim());

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      // The names stand in every loaded case, not only in the list.
      await client.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] === 'cases' || queryKey[0] === 'assessment' });
      setAsked(null);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? p.taken : p.failed);
    }
    setBusy(false);
  }

  function rename(event: FormEvent) {
    event.preventDefault();
    if (names.some((value) => !value.trim())) return setError(t.errors.nameRequired);
    void run(() => api.renamePeople(newest.id, label, Object.fromEntries(persons.map((e, i) => [e.id, (names[i] as string).trim()]))));
  }

  const sure = (question: string, action: () => Promise<unknown>) => (
    <div className="pp-sure" role="alertdialog" aria-labelledby={`${id}-sure`}>
      <p>
        <strong id={`${id}-sure`}>{question}</strong> {p.noWayBack}
      </p>
      <div className="pp-buttons">
        <Button busy={busy} onClick={() => void run(action)}>
          {p.yes}
        </Button>
        <Button variant="quiet" autoFocus onClick={() => setAsked(null)}>
          {p.no}
        </Button>
      </div>
    </div>
  );

  return (
    <div className="pp-edit">
      <form onSubmit={rename} noValidate>
        {names.map((value, i) => (
          <Field key={i} htmlFor={`${id}-${i}`} label={names.length > 1 ? p.nameOf(i + 1) : p.name}>
            <TextInput id={`${id}-${i}`} autoComplete="off" value={value} onChange={(e) => (setNames(names.map((n, at) => (at === i ? e.target.value : n))), setError(null))} />
          </Field>
        ))}
        <Button type="submit" busy={busy && asked === null} disabled={!changed}>
          {p.saveNames}
        </Button>
      </form>
      {error && (
        <p className="db-error" role="alert">
          {error}
        </p>
      )}
      <ul>
        {people.cases.map((a) => (
          <li key={a.id}>
            {asked === a ? (
              sure(p.sure(a.year), () => (people.cases.length > 1 ? api.deleteCase(a.id) : api.deletePeople(a.id)))
            ) : (
              <>
                <strong>{a.year}</strong>
                <ExportCase id={a.id} name={`${name}-${a.year}`} describedAs={p.save(a.year)} />
                {people.cases.length > 1 && (
                  <Button variant="quiet" className="icon-button" aria-label={p.remove(a.year)} onClick={() => setAsked(a)}>
                    <Icon name="remove" size={20} />
                  </Button>
                )}
              </>
            )}
          </li>
        ))}
      </ul>
      {asked === 'all' ? (
        sure(p.sureAll(name, people.cases.length), () => api.deletePeople(newest.id))
      ) : (
        <Button variant="quiet" className="pp-remove" onClick={() => setAsked('all')}>
          <Icon name="remove" />
          {p.removeAll(name)}
        </Button>
      )}
    </div>
  );
}
