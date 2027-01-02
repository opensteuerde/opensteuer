// Earlier years that are not filed yet: until when that is possible, and the way to start one of them. The
// answers of this year go along (people/OtherYear).

import { Link } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { otherYearLink, editLink } from '../dashboard/links';
import { formatDate } from '../dashboard/model';
import { useEarlierYears, useInterviewState } from '../hooks';
import { absMoney, formatMoney, signOf } from '../money';
import type { Assessment } from '../types';
import { Button, buttonClass, Fold } from '../ui';
import { euro, listed, openYears } from './rules';
import './suggest.css';
import { g } from './texts';

/** From so many days on the days left are said as well. */
const SOON = 90;

export function EarlierYears({ assessment: a, balance }: { assessment: Assessment; balance: string | undefined }) {
  const data = useEarlierYears(a.id).data;
  const client = useQueryClient();
  const update = useInterviewState(a.id);
  if (!data) return null;
  const said = a.interview.filed_years ?? {};
  // What was just tapped counts at once, before the server knows it.
  const years = data.years.filter((y) => y.year < a.year).map((y) => ({ ...y, filed: said[y.year] ?? y.filed }));
  const open = openYears(years);
  const done = Object.keys(said).filter((year) => said[year]).map(Number).filter((year) => year < a.year);
  if (open.length === 0 && done.length === 0) return null;
  const say = (year: number, filed: boolean) => {
    update((before) => ({ filed_years: { ...before.filed_years, [year]: filed } }));
    void client.invalidateQueries({ queryKey: ['earlier-years', null] });
  };
  const late = open.filter((y) => y.mandatory_over);
  return (
    <section className="sg-years" aria-labelledby="earlier">
      <h2 id="earlier">{g.years.title}</h2>
      {open.length > 0 && <p>{g.years.intro}</p>}
      {open.length > 0 && balance && signOf(balance) < 0 && <p>{g.years.refund(a.year, euro(absMoney(balance)))}</p>}
      {open.length > 0 && (
        <ul className="card">
          {open.map((y) => (
            <li key={y.year}>
              <div>
                <strong>{y.year}</strong>
                <span>
                  {g.years.until(formatDate(y.voluntary))}
                  {y.days_left <= SOON && `. ${g.years.daysLeft(y.days_left)}`}
                </span>
              </div>
              <Button variant="quiet" aria-label={g.years.filedFor(y.year)} onClick={() => say(y.year, true)}>
                {g.years.filed}
              </Button>
              <Link to={y.case ? editLink(y.case) : otherYearLink(a.id, y.year)} className={buttonClass('secondary')} aria-label={y.case ? g.years.goOnFor(y.year) : g.years.startFor(y.year)}>
                {y.case ? g.years.goOn : g.years.start}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {done.length > 0 && (
        <p className="sv-note">
          {g.years.allDone(listed(done))}{' '}
          <Button variant="link" onClick={() => done.forEach((year) => say(year, false))}>
            {g.years.undo}
          </Button>
        </p>
      )}
      {late.length > 0 && (
        <Fold label={g.years.duty}>
          <p>{g.years.dutyText(listed(late.map((y) => y.year)), formatMoney((late[0] as (typeof late)[number]).late_fee_month).replace(',00', ''))}</p>
          <p>{g.years.closed(data.closed)}</p>
        </Fold>
      )}
    </section>
  );
}
