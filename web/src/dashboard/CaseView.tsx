/** Everything about the chosen case. */
import { Disclaimer } from '../disclaimer/Disclaimer';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router';
import { ApiError, api } from '../api';
import { Refusals } from '../components/Refusals';
import { useAssessment, useCatalogue, useFacts } from '../hooks';
import { formatMoney, signOf } from '../money';
import { isOpen, planSteps, sectionsOf, type Case, type Section } from '../plan';
import { useEdition } from '../edition';
import { stepPath } from '../flow/names';
import { labelOf, questionLink } from '../questions';
import { Receipt } from '../rewards/Receipt';
import { SavingsTeaser } from '../savings/Teaser';
import { t } from '../texts';
import type { Assessment, Question, Result, SubmissionNote } from '../types';
import { buttonClass, Icon, GROUP_THINGS, Money, Thing } from '../ui';
import { caseStatus } from '../useCase';
import { fetchOverview } from './api';
import { ExportCase, ImportCase } from './CaseActions';
import { Ledger } from './Ledger';
import { answerLink, caseLink, editLink, filingLink, whyLink } from './links';
import { caseOf, caseState, formatDate, sectionFigures, yearsOf } from './model';
import { AccountHint } from '../filing/AccountHint';
import { f } from '../filing/texts';
import { d } from './texts';
import { useCases } from './useCases';
import type { Overview } from './types';

const MISSING_SHOWN = 6;

/** The name, the years this case has, and the way to everybody else. */
function Head({ assessment }: { assessment: Assessment }) {
  const cases = yearsOf(useCases().data ?? [], assessment);
  return (
    <div className="db-head">
      <div>
        <h1 className="question">{assessment.label || d.unnamed}</h1>
        {cases.length < 2 && <p className="db-lead">{d.taxYear(assessment.year)}</p>}
      </div>
      <Link to="/personen" className={buttonClass('secondary')}>
        <Icon name="people" />
        {d.people}
      </Link>
      {cases.length > 1 && (
        <nav className="db-years" aria-label={d.years}>
          {cases.map((a) => (
            <Link key={a.id} to={caseLink(a.id)} aria-current={a.id === assessment.id ? 'true' : undefined}>
              {a.year}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}

function Filing({ overview }: { overview: Overview }) {
  const { deadline, filing_kind: kind } = overview;
  if (!deadline) return null;
  const mandatory = formatDate(deadline.mandatory);
  const voluntary = formatDate(deadline.voluntary);
  const [text, note, source] =
    kind === 'mandatory'
      ? [d.mandatory(mandatory), d.mandatoryNote, deadline.mandatory_citation]
      : kind === 'application'
        ? [d.application(voluntary), d.applicationNote, deadline.voluntary_citation]
        : [d.unknownKind(mandatory), d.unknownNote(voluntary), `${deadline.mandatory_citation}; ${deadline.voluntary_citation}`];
  return (
    <section className="db-filing" aria-labelledby="filing">
      <h2 id="filing">{d.deadline}</h2>
      <p>{text}</p>
      <details>
        <summary>{d.deadlineWhy}</summary>
        {/* Keeps the section sign on the line of its number. */}
        <p>
          {note} {source.replaceAll('§ ', '§\u00a0')}
        </p>
      </details>
    </section>
  );
}

function ResultBand({ id, state, open, result, overview }: { id: number; state: 'refund' | 'payment' | 'even'; open: number; result: Result; overview: Overview }) {
  return (
    <div className="sheet sheet--result db-band">
      <section className="db-result" aria-labelledby="result">
        <h2 id="result">{d.resultHeading[state]}</h2>
        <p data-testid="result">{result.balance && <Money amount={result.balance.total} kind="balance" size="figure" />}</p>
        {/* Questions of the flow are still open, so the amount may move. */}
        {open > 0 && (
          <p className="db-interim">
            {t.result.interim}. <Link to={editLink(id)}>{t.result.open(open)}</Link>
          </p>
        )}
      </section>
      <div className="db-next">
        <Filing overview={overview} />
        {open > 0 ? (
          <Link to={editLink(id)} className={buttonClass('primary', 'on-sheet')}>
            {d.continueEntries}
          </Link>
        ) : (
          <Link to={filingLink(id)} className={buttonClass('primary', 'on-sheet')}>
            {f.link}
          </Link>
        )}
      </div>
    </div>
  );
}

/** A return that was sent: the result as it was then, and what comes next. */
function SentBand({ id, sent }: { id: number; sent: SubmissionNote }) {
  const sign = signOf(sent.balance);
  return (
    <div className="sheet sheet--result db-band">
      <section className="db-result" aria-labelledby="result">
        <h2 id="result">{d.resultHeading[sign < 0 ? 'refund' : sign > 0 ? 'payment' : 'even']}</h2>
        <p data-testid="result">
          <Money amount={sent.balance} kind="balance" size="figure" />
        </p>
      </section>
      <div className="db-next">
        <p className="db-sent">
          <Icon name="check" /> {f.band.sent(formatDate(sent.sent_on))}
        </p>
        <Link to={filingLink(id)} className={buttonClass('primary', 'on-sheet')}>
          {f.locked.status}
        </Link>
      </div>
    </div>
  );
}

function OpenBand({ id, missing, nameOf, overview }: { id: number; missing: Question[]; nameOf: (q: Question) => string | undefined; overview: Overview }) {
  const [all, setAll] = useState(false);
  const next = missing[0];
  return (
    <>
      <div className="sheet db-band">
        <section className="db-open" aria-labelledby="open">
          <h2 id="open">{missing.length > 0 ? d.openResult(missing.length) : d.openResultPlain}</h2>
          <Link to={next ? questionLink(id, next) : editLink(id)} className={buttonClass('primary', 'on-sheet')}>
            {next ? d.answerNext : d.continueEntries}
          </Link>
        </section>
        <Filing overview={overview} />
      </div>
      {missing.length > 0 && (
        <section className="db-missing" aria-labelledby="missing">
          <h2 id="missing">{d.missing}</h2>
          <ul className="card open-list">
            {(all ? missing : missing.slice(0, MISSING_SHOWN)).map((q) => (
              <li key={q.key}>
                <Link to={questionLink(id, q)}>
                  <span>
                    {q.text?.question ?? q.key}
                    {nameOf(q) && <span className="db-who">{nameOf(q)}</span>}
                  </span>
                  <Icon name="next" size={20} />
                </Link>
              </li>
            ))}
          </ul>
          {missing.length > MISSING_SHOWN && (
            <button type="button" className={buttonClass('link')} aria-expanded={all} onClick={() => setAll(!all)}>
              {all ? d.missingLess : d.missingMore(missing.length - MISSING_SHOWN)}
            </button>
          )}
        </section>
      )}
    </>
  );
}

/** The sections of the flow; in a joint return each stands once for both people. */
function Sections({ id, c, sections, figures }: { id: number; c: Case; sections: Section[]; figures: Overview['sections'] }) {
  const groups = [...new Set(sections.map((s) => s.group))];
  const byGroup = sectionFigures(figures, groups);
  return (
    <section className="db-sections" aria-labelledby="sections">
      <h2 id="sections">{d.sections}</h2>
      <ul>
        {groups.map((group) => {
          const own = sections.filter((s) => s.group === group);
          const steps = own.flatMap((s) => s.steps);
          const state = own.some((s) => s.state === 'missing') ? 'missing' : own.every((s) => s.state === 'done') ? 'done' : 'todo';
          return (
            <li key={group} data-tab={group}>
              <Link to={stepPath(id, steps.find((s) => isOpen(c, s)) ?? steps[0]!)} className={`card db-section db-section--${state}`}>
                <Thing name={GROUP_THINGS[group] ?? 'box'} />
                <strong>{t.groupNames[group]}</strong>
                <span className="db-section-state">
                  {state === 'done' && <Icon name="check" />}
                  {d.sectionState[state]}
                </span>
                {(byGroup[group] ?? []).slice(0, 1).map((f) => (
                  <span key={f.node} className="db-section-figure">
                    <span className="sr-only">{f.label}</span> {formatMoney(f.amount)}
                  </span>
                ))}
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Deductions({ id, items, nameOf }: { id: number; items: Overview['deductions']; nameOf: (entity: string) => string | undefined }) {
  return (
    <section className="db-deductions" aria-labelledby="deductions">
      <h2 id="deductions">{d.deductions}</h2>
      <ol className="card">
        {items.slice(0, 5).map((item) => (
          <li key={`${item.node}-${item.entity}`}>
            <Link to={whyLink(id, item)}>{item.label}</Link>
            <span className="db-num">{formatMoney(item.amount)}</span>
            <span className="db-soft">
              {item.entity && nameOf(item.entity) ? `${nameOf(item.entity)}, ` : ''}
              {d.effect[item.effect]}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function CaseSkeleton() {
  return (
    <div className="db db-skeleton" role="status">
      <span className="sr-only">{d.loading}</span>
      <div className="db-skeleton-head" />
      <div className="db-skeleton-band" />
      <div className="db-skeleton-list" />
    </div>
  );
}

export function CaseView({ caseId }: { caseId: number }) {
  const edition = useEdition();
  const assessment = useAssessment(caseId);
  const catalogue = useCatalogue(assessment.data?.year);
  const facts = useFacts(caseId);
  // A case without its people cannot be calculated yet (409); that is a state, not a failure.
  const result = useQuery({
    queryKey: ['dashboard-result', caseId],
    queryFn: () =>
      api.result(caseId).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 409) return null;
        throw error;
      }),
    retry: false,
  });
  const overview = useQuery({ queryKey: ['overview', caseId], queryFn: () => fetchOverview(caseId), retry: false });

  if (assessment.isError || catalogue.isError || facts.isError || result.isError || overview.isError) {
    return (
      <div className="db">
        <h1 className="sr-only">{d.nav.overview}</h1>
        <p className="db-error" role="alert">
          {d.loadFailed}
        </p>
      </div>
    );
  }
  if (!assessment.data || !catalogue.data || !facts.data || result.data === undefined || !overview.data) return <CaseSkeleton />;

  const a = assessment.data;
  const r = result.data ?? undefined;
  const o = overview.data;
  const c = caseOf(a, catalogue.data, facts.data, r);
  const steps = planSteps(c);
  const status = caseStatus(c, steps);
  const state = caseState(r, facts.data, status);
  const people = a.entities.filter((e) => e.kind === 'taxpayer');
  const nameOf = (entity: string) => {
    if (people.length < 2) return undefined;
    const found = a.entities.find((e) => e.id === entity);
    return found ? labelOf(found, a.entities) : undefined;
  };
  const askedOf = (q: Question) => {
    const ids = Object.values((q as { entity_ids?: Record<string, string> }).entity_ids ?? {});
    const found = a.entities.find((e) => e.id === ids[0]);
    return found ? labelOf(found, a.entities) : undefined;
  };
  const done = state === 'refund' || state === 'payment' || state === 'even';
  const sections = <Sections id={a.id} c={c} sections={sectionsOf(c, steps, null)} figures={o.sections} />;

  return (
    <div className="db">
      <Head assessment={a} />
      {a.submission && <SentBand id={a.id} sent={a.submission} />}
      {!a.submission && done && r && <ResultBand id={a.id} state={state} open={status.open} result={r} overview={o} />}
      {(a.submission || (done && r)) && <Disclaimer />}
      {state === 'progress' && <OpenBand id={a.id} missing={r?.missing ?? []} nameOf={askedOf} overview={o} />}
      {state === 'start' && (
        <div className="card db-band--plain">
          {/* The flow creates a case together with its people; without them it came from somewhere else. */}
          <h2>{r ? d.peopleDoneTitle : d.emptyCaseTitle}</h2>
          <p className="db-lead">{r ? d.peopleDoneText : d.emptyCaseText}</p>
          <Link to={r ? editLink(a.id) : '/start'} className={buttonClass('primary')}>
            {r ? d.startEntries : d.newCase}
          </Link>
        </div>
      )}
      {(state === 'unsupported' || state === 'conflict') && (
        <div className="card db-band--plain">
          <h2>{state === 'conflict' ? d.conflictTitle : d.unsupportedTitle}</h2>
          <p>{state === 'conflict' ? d.conflictText : d.unsupportedText}</p>
          <Refusals id={a.id} refusals={status.refusals} case={c} steps={steps} />
          <p className="db-soft">{d.unsupportedKeep}</p>
        </div>
      )}
      {edition?.reminder}
      {done && r?.balance && (!a.submission || a.submission.reopened) && <Receipt id={a.id} c={c} balance={r.balance.total} />}
      {done && (!a.submission || a.submission.reopened) && <SavingsTeaser c={c} steps={steps} />}
      {(done || state === 'progress') && <AccountHint assessment={a} />}
      {sections}
      {o.deductions.length > 0 && <Deductions id={a.id} items={o.deductions} nameOf={nameOf} />}
      {done && o.steps.length > 0 && (
        <details className="db-ledger">
          <summary>
            {d.breakdown}
            <Icon name="chevron" size={20} />
          </summary>
          <Ledger steps={o.steps} origins={o.origins} nameOf={nameOf} why={(origin) => whyLink(a.id, origin)} answer={(key) => answerLink(a, catalogue.data, key)} />
        </details>
      )}
      <div className="db-file-actions">
        <ExportCase id={a.id} />
        <ImportCase />
        {!edition && (
          <Link to="/aktualisieren" className={buttonClass('quiet')}>
            <Icon name="refresh" />
            {d.updates}
          </Link>
        )}
      </div>
    </div>
  );
}
