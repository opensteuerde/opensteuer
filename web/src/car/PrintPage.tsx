// The calculation for the tax office: the amounts of the employer, the trips with their dates, and what is left.

import { PageWaiting } from '../components/PageWaiting';
import { Failed } from '../components/Failed';
import { useEffect } from 'react';
import { Link, useParams } from 'react-router';
import { formatMoneyPlain, fromCents, signOf, toCents } from '../money';
import { labelOf } from '../questions';
import { t } from '../texts';
import { tt } from '../trips/texts';
import { Button, buttonClass, Icon } from '../ui';
import { useCase } from '../useCase';
import { useCar, type CarLine } from './api';
import { daysOf, monthOf } from './days';
import { ct } from './texts';
import '../trips/trips.css';
import './car.css';

const text = ct.print;
const money = formatMoneyPlain;
const percent = (value: string) => value.replace('.', ',');
const monthName = (month: number) => t.commute.months[month - 1] as string;
const inMonths = (line: CarLine) => (line.first === line.last ? monthName(line.first) : `${monthName(line.first)} bis ${monthName(line.last)}`);
const dayAndMonth = (day: string) => `${Number(day.slice(8))}.${Number(day.slice(5, 7))}.`;

export function PrintPage() {
  const params = useParams();
  const id = Number(params.id);
  const source = params.source ?? '';
  const { loaded, failed, missing } = useCase(id);
  const { view, failed: noCar } = useCar(id, source, {});
  const year = loaded?.case.assessment.year;
  useEffect(() => {
    if (year) document.title = text.title(year);
  }, [year]);
  if (failed || noCar) return <Failed missing={missing} />;
  if (!loaded || !view || !year) return <PageWaiting />;

  const { entities } = loaded.case.assessment;
  const employer = entities.find((e) => e.id === source);
  const person = entities.find((e) => e.id === employer?.taxpayer_id);
  const names = [person && labelOf(person, entities), employer && labelOf(employer, entities)].filter(Boolean).join(', ');
  const { lines, rates } = view;
  const byTrips = lines.some((line) => line.trips !== null);
  const paid = lines.some((line) => signOf(line.paid) !== 0);
  const deducted = lines.some((line) => signOf(line.deducted) !== 0);
  const days = byTrips ? daysOf(String(loaded.case.values[`src.${source}.company_car_days`] ?? '')) : [];
  const sum = (field: 'taxed' | 'right') => lines.reduce((total, line) => total + toCents(line[field]), 0n);
  const tooMuch = fromCents(sum('taxed') - sum('right'));
  const heads: [string, (line: CarLine) => string][] = [
    [text.head.private, (line) => money(line.private)],
    [text.head.commute(percent(rates.month_percent)), (line) => money(line.commute)],
    ...(deducted ? ([[text.head.deducted, (line) => money(line.deducted)]] as [string, (line: CarLine) => string][]) : []),
    [text.head.before, (line) => money(line.taxed)],
    ...(byTrips
      ? ([
          [text.head.trips, (line) => String(line.trips ?? '')],
          [text.head.byTrips(percent(rates.trip_percent)), (line) => (line.by_trips === null ? '' : money(line.by_trips))],
        ] as [string, (line: CarLine) => string][])
      : []),
    ...(paid ? ([[text.head.paid, (line) => money(line.paid)]] as [string, (line: CarLine) => string][]) : []),
    [text.head.after, (line) => money(line.right)],
  ];

  return (
    <main className="trips-print">
      <div className="trips-print-bar">
        <Link to={`/fall/${id}/los?s=${encodeURIComponent(`f:company_car:${source}`)}`} className={buttonClass('quiet')}>
          <Icon name="back" />
          {text.back}
        </Link>
        <Button variant="primary" onClick={() => window.print()}>
          {tt.print.button}
        </Button>
      </div>
      <article>
        <h1>{text.title(year)}</h1>
        <p>{names}</p>
        {lines.length === 0 || signOf(tooMuch) === 0 ? (
          <p>{text.nothing}</p>
        ) : (
          <>
            <div className="trips-print-scroll" tabIndex={0} role="group" aria-label={text.title(year)}>
              <table>
                <thead>
                  <tr>
                    <th scope="col">{text.head.when}</th>
                    {heads.map(([name]) => (
                      <th key={name} scope="col" className="number">
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line) => (
                    <tr key={line.first}>
                      <th scope="row">{inMonths(line)}</th>
                      {heads.map(([name, show]) => (
                        <td key={name} className="number">
                          {show(line)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <th scope="row" colSpan={heads.length}>
                      {text.total}
                    </th>
                    <td className="number">{money(tooMuch)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
            {days.length > 0 && (
              <>
                <h2>{text.days(days.length)}</h2>
                <dl className="car-dates">
                  {[...new Set(days.map(monthOf))].map((month) => {
                    const own = days.filter((day) => monthOf(day) === month);
                    return [<dt key={month}>{`${monthName(month)} (${own.length})`}</dt>, <dd key={`${month}-days`}>{own.map(dayAndMonth).join(' ')}</dd>];
                  })}
                </dl>
              </>
            )}
            <div className="trips-print-notes">
              {byTrips && <p>{text.method(percent(rates.trip_percent), percent(rates.month_percent), rates.trips_per_month, rates.max_trips)}</p>}
              {paid && <p>{text.paidNote}</p>}
              <p>{text.source}</p>
              <p>{[text.proof, ...(paid ? [text.proofPaid] : [])].join('; ')}</p>
            </div>
          </>
        )}
      </article>
    </main>
  );
}
