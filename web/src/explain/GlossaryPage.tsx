// "Begriffe": every explanation in one place. Wide screens show list and entry side by side, a phone one of both.
import { PageWaiting } from '../components/PageWaiting';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useWide } from '../dashboard/useWide';
import { useYears } from '../hooks';
import { useHelp } from '../shell/help';
import { Button, Icon, TextInput } from '../ui';
import { useExplanations, type Term } from './api';
import { ExplainContext } from './context';
import './explain.css';
import { Explanation } from './Explanation';
import { searchTerms } from './match';
import { e } from './texts';

/** The entries whose pictures one can play with, in the order they build on each other. */
const PICTURES = ['taxable_income', 'marginal_rate', 'work_expenses'];

const linkTo = (id: string) => `/begriffe?wort=${id}`;

export function GlossaryPage() {
  const year = useYears().data?.usual;
  const { data, isError } = useExplanations(year);
  const [params, setParams] = useSearchParams();
  const [input, setInput] = useState('');
  const wide = useWide(1024);
  const help = useHelp();
  const searchId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const terms = useMemo(() => [...(data?.terms ?? [])].sort((a, b) => a.term.localeCompare(b.term, 'de')), [data]);
  const chosen = terms.find((term) => term.id === params.get('wort'));
  const chosenId = chosen?.id;
  useEffect(() => {
    document.title = `${chosen?.term ?? e.page.title} | opensteuer`;
  }, [chosen]);
  useEffect(() => {
    if (!chosenId) return;
    if (!wide) window.scrollTo?.({ top: 0 });
    heading.current?.focus({ preventScroll: true });
  }, [chosenId, wide]);
  // A word inside an entry leads to the next one, so the way back is the browser's.
  const context = useMemo(() => ({ terms, open: (id: string) => void setParams({ wort: id }) }), [terms, setParams]);
  if (isError) return <p className="page ui-field-error">{e.failed}</p>;
  if (!data) return <PageWaiting />;

  const pictures = PICTURES.map((id) => terms.find((term) => term.id === id)).filter((term): term is Term => term !== undefined);
  const searching = input.trim() !== '';
  const found = searchTerms(terms, input);
  const shown = chosen ?? (wide ? pictures[0] : undefined);
  const entry = shown && (
    <div className="gl-entry">
      {!wide && (
        <Link to="/begriffe" className="gl-back">
          <Icon name="back" />
          {e.all}
        </Link>
      )}
      <ExplainContext value={context}>
        <Explanation key={shown.id} term={shown} figures={data.figures} titleId="gl-title" heading={heading} page={!wide} />
      </ExplainContext>
    </div>
  );
  if (!wide && entry) return <div className="page gl">{entry}</div>;

  const row = (term: Term) => (
    <li key={term.id}>
      <Link to={linkTo(term.id)} className="gl-row" aria-current={term.id === shown?.id ? 'true' : undefined}>
        <strong>{term.term}</strong>
        <span>{term.plain}</span>
      </Link>
    </li>
  );
  const letters = new Map<string, Term[]>();
  for (const term of found) {
    const letter = term.term.normalize('NFD').charAt(0).toUpperCase();
    letters.set(letter, [...(letters.get(letter) ?? []), term]);
  }
  return (
    <div className="page gl">
      <header className="gl-head">
        <h1 className="question">{e.page.title}</h1>
        <p className="muted">{e.page.intro}</p>
      </header>
      <div className="gl-columns">
        <div className="gl-side">
          <div className="gl-search">
            <label htmlFor={searchId}>{e.page.search}</label>
            <TextInput id={searchId} type="search" autoComplete="off" placeholder={e.page.hint} value={input} onChange={(event) => setInput(event.target.value)} />
            <p role="status" className="sr-only">
              {searching ? e.page.found(found.length) : ''}
            </p>
          </div>
          {!searching && (
            <section aria-labelledby="gl-try">
              <h2 id="gl-try">{e.page.tryOut}</h2>
              <ul className="gl-pictures">
                {pictures.map((term) => (
                  <li key={term.id}>
                    <Link to={linkTo(term.id)} className="gl-picture" aria-current={term.id === shown?.id ? 'true' : undefined}>
                      {term.figure && <Sketch name={term.figure} />}
                      <strong>{term.figure && e.figure[term.figure]}</strong>
                      <Icon name="next" />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {searching ? (
            found.length > 0 ? (
              <ul className="gl-list">{found.map(row)}</ul>
            ) : (
              <div className="gl-none">
                <p>{e.page.none(input.trim())}</p>
                <Button onClick={help.open}>{e.page.ask}</Button>
              </div>
            )
          ) : (
            <section aria-labelledby="gl-all">
              <h2 id="gl-all">{e.page.list}</h2>
              {[...letters].map(([letter, entries]) => (
                <div key={letter} className="gl-letter">
                  <span aria-hidden="true">{letter}</span>
                  <ul className="gl-list">{entries.map(row)}</ul>
                </div>
              ))}
            </section>
          )}
        </div>
        {wide && entry}
      </div>
    </div>
  );
}

/** A small drawing of what the picture shows. */
function Sketch({ name }: { name: NonNullable<Term['figure']> }) {
  const bars = {
    steps: [
      [0, 40],
      [28, 12],
      [0, 28],
      [0, 9],
    ],
    hundred: [[0, 13]],
    flat: [
      [0, 24],
      [24, 11],
    ],
  }[name];
  return (
    <svg viewBox="0 0 40 28" width="40" height="28" aria-hidden="true" className={`gl-sketch gl-sketch--${name}`}>
      {name === 'steps' ? (
        bars.map(([x, width], i) => <rect key={i} x={x} y={i * 7} width={width} height="5" className={i === 3 ? 'gl-yellow' : undefined} />)
      ) : (
        <>
          <rect x="0" y="8" width="40" height="12" className="gl-soft" />
          {bars.map(([x, width], i) => (
            <rect key={i} x={x} y="8" width={width} height="12" className={i === bars.length - 1 ? 'gl-yellow' : undefined} />
          ))}
          {name === 'flat' && <rect x="23" y="3" width="2" height="22" />}
        </>
      )}
    </svg>
  );
}
