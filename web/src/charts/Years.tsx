/** The years of one person side by side. Only results the program has calculated, or those that were sent. */
import { useId } from 'react';
import { Link } from 'react-router';
import { caseLink } from '../dashboard/links';
import type { Summary } from '../dashboard/useCases';
import { absMoney, formatMoney, signOf } from '../money';
import type { Assessment } from '../types';
import { place } from './Balance';
import './charts.css';
import { yearBars, yearChange } from './model';
import { ch } from './texts';

interface Year {
  id: number;
  year: number;
  /** Negative: refund. */
  total?: string;
  interim: boolean;
}

/** A return that was sent keeps the result it was sent with. */
function yearOf(a: Assessment, summary: Summary | undefined): Year {
  const base = { id: a.id, year: a.year };
  if (a.submission && !a.submission.reopened) return { ...base, total: a.submission.balance, interim: false };
  const known = summary && ['refund', 'payment', 'even'].includes(summary.state);
  return { ...base, total: known ? summary.total : undefined, interim: (summary?.open ?? 0) > 0 };
}

export function Years({ cases, summaries, current }: { cases: Assessment[]; summaries: Map<number, Summary>; current: number }) {
  const id = useId();
  const years = cases.map((a) => yearOf(a, summaries.get(a.id)));
  // One result alone is no comparison, and while one is loading the scale would jump.
  if (cases.some((a) => !summaries.has(a.id)) || years.filter((y) => y.total !== undefined).length < 2) return null;
  const { zero, bars } = yearBars(years.map((y) => y.total));
  const at = years.findIndex((y) => y.id === current);
  const [now, before] = [years[at], years[at - 1]];
  const change = now?.total !== undefined && before?.total !== undefined && !now.interim && !before.interim ? yearChange(before.total, now.total) : null;
  return (
    <section className="card chart chart--years" aria-labelledby={id}>
      <h2 id={id}>{ch.yearsTitle}</h2>
      {change && before && <p className="chart-text">{change.sign === 0 ? ch.same(before.year) : change.sign > 0 ? ch.more(formatMoney(change.amount), before.year) : ch.less(formatMoney(change.amount), before.year)}</p>}
      <ul>
        {years.map((y, n) => {
          const sign = y.total === undefined ? null : signOf(y.total);
          const bar = bars[n];
          return (
            <li key={y.id}>
              <Link to={caseLink(y.id)} aria-current={y.id === current ? 'true' : undefined}>
                <span>
                  <strong>{y.year}</strong>{' '}
                  <span className="chart-soft">
                    {sign === null ? ch.none : sign < 0 ? ch.yearRefund : sign > 0 ? ch.yearPayment : ch.yearEven}
                    {sign !== null && y.interim && `, ${ch.interim}`}
                  </span>
                </span>{' '}
                {y.total !== undefined && sign !== 0 && <span className="number">{formatMoney(absMoney(y.total))}</span>}
                <span className="chart-track" aria-hidden="true">
                  {bar && <span className={`chart-bar chart-bar--${sign === 1 ? 'payment' : 'refund'}`} style={place(bar)} />}
                  {zero > 0 && <span className="chart-zero" style={{ left: `${zero}%` }} />}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
