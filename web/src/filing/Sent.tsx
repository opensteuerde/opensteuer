/** After sending: a moment to be glad, then what comes next. The result shown is the one that was sent. */
import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { formatDate } from '../dashboard/model';
import { feel } from '../haptics';
import { signOf } from '../money';
import type { Assessment } from '../types';
import { Button, buttonClass, Icon, Money } from '../ui';
import { useSubmission } from './api';
import { filingLink, KeepReady, outcome } from './parts';
import { f } from './texts';
import type { Filing, Submission } from './types';

/** "Juni 2027": the month so many months after a day. */
function monthAfter(day: string, months: number): string {
  const [year, month] = day.split('-').map(Number) as [number, number];
  return new Intl.DateTimeFormat('de-DE', { month: 'long', year: 'numeric' }).format(new Date(year, month - 1 + months, 1));
}

export function Sent({ id, sent, filing, assessment }: { id: number; sent: Submission; filing: Filing; assessment: Assessment }) {
  const navigate = useNavigate();
  const submission = useSubmission(id);
  // Only right after sending; coming back later the page stands still.
  const state = useLocation().state as { fresh?: boolean } | null;
  const [fresh] = useState(state?.fresh === true);
  useEffect(() => {
    if (!fresh) return;
    feel('finale');
    window.scrollTo?.(0, 0);
    // A page loaded again is no second finish.
    navigate(filingLink(id), { replace: true, state: null });
  }, [fresh, id, navigate]);
  const balance = sent.figures.balance;
  const sign = signOf(balance);
  const names = assessment.entities.filter((entity) => entity.kind === 'taxpayer' && entity.label).map((entity) => entity.label!.split(' ')[0]);
  const steps: [string, string, 'done' | 'now' | 'next'][] = [
    [f.done.sentOn, '', 'done'],
    [f.done.wait, f.done.waitText(monthAfter(sent.sent_on, 5)), sent.notice ? 'done' : 'now'],
    [f.done.notice, f.done.noticeText, sent.notice ? 'done' : 'next'],
    [f.done.compare, f.done.compareText, sent.notice ? 'done' : 'next'],
  ];
  return (
    <div className="page filing filing--sent" data-tab="about">
      <div className={`sheet sheet--result filing-done${fresh ? ' filing-done--fresh' : ''}`}>
        <svg className="filing-check" viewBox="0 0 64 64" aria-hidden="true">
          <circle cx="32" cy="32" r="29" />
          <path d="M19 33.5l9 9 17.5-19" />
        </svg>
        <h1 className="question" tabIndex={-1}>
          {names.length > 0 ? `${f.done.title}, ${names.join(' und ')}` : f.done.title}
        </h1>
        <p>{sign < 0 ? f.done.refund : sign > 0 ? f.done.payment : f.done.even}</p>
        {sign !== 0 && (
          <p className="filing-amount">
            <Money amount={balance} kind="balance" size="figure" />
          </p>
        )}
        <p className="filing-stamp">{f.done.sent(formatDate(sent.sent_on), f.done[sent.route])}</p>
      </div>
      <div className="filing-body">
      {sent.reopened && (
        <section className="card filing-changed">
          <p>{f.done.changed}</p>
          {filing.balance !== null && filing.balance !== balance && <p>{f.done.now(outcome(filing.balance))}</p>}
          <Link to={filingLink(id, 'weg')} className={buttonClass('primary')}>
            {f.done.again}
          </Link>
        </section>
      )}
      <section>
        <h2>{f.done.next}</h2>
        <ol className="filing-line">
          {steps.map(([title, text, state]) => (
            <li key={title} data-state={state}>
              <span className="filing-dot">{state === 'done' && <Icon name="check" size={20} />}</span>
              <div>
                <strong>{title}</strong>
                {text && <p className="muted">{text}</p>}
              </div>
            </li>
          ))}
        </ol>
      </section>
      <KeepReady items={filing.documents} />
      <div className="filing-next">
        <Link to={filingLink(id, sent.notice ? 'vergleich' : 'bescheid')} className={buttonClass('primary')}>
          {sent.notice ? f.band.notice : f.done.enter}
        </Link>
      </div>
      <footer className="filing-foot">
        <p className="muted">{f.done.correct}</p>
        <div>
          {!sent.reopened && (
            <Button variant="link" onClick={() => navigate(`/fall/${id}/los`)}>
              {f.done.change}
            </Button>
          )}
          {!sent.notice && (
            <Button variant="link" busy={submission.isPending} onClick={() => submission.mutate({ do: 'unsend' })}>
              {f.done.undo}
            </Button>
          )}
        </div>
        {submission.isError && (
          <p className="ui-field-error" role="alert">
            {f.failed}
          </p>
        )}
      </footer>
      </div>
    </div>
  );
}
