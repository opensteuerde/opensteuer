// The list of trips as a page for the tax office: every trip with its days, what counts and why.

import { PageWaiting } from '../components/PageWaiting';
import { Failed } from '../components/Failed';
import { useEffect } from 'react';
import { Link, useParams } from 'react-router';
import { formatMoneyPlain, fromCents, signOf, toCents } from '../money';
import { labelOf } from '../questions';
import { t } from '../texts';
import { Button, buttonClass, Icon } from '../ui';
import { useCase } from '../useCase';
import { MEALS, type ShownTrip } from './api';
import { useTrips } from './state';
import { tt } from './texts';
import { showDay } from './trip';
import './trips.css';

const text = tt.print;
const money = (amount: string) => (signOf(amount) === 0 ? '' : formatMoneyPlain(amount));
const sum = (amounts: string[]) => fromCents(amounts.reduce((total, amount) => total + toCents(amount), 0n));

export function PrintPage() {
  const params = useParams();
  const id = Number(params.id);
  const source = params.source ?? '';
  const { loaded, failed, missing } = useCase(id);
  const trips = useTrips(id, source);
  const year = loaded?.case.assessment.year;
  useEffect(() => {
    if (year) document.title = text.title(year);
  }, [year]);
  if (failed || trips.isError) return <Failed missing={missing} />;
  if (!loaded || !trips.data || !year) return <PageWaiting />;

  const { entities } = loaded.case.assessment;
  const employer = entities.find((e) => e.id === source);
  const person = entities.find((e) => e.id === employer?.taxpayer_id);
  const { view, places } = { view: trips.data, places: loaded.case.catalogue.questions.find((q) => q.key === 'src.{source}.trip_abroad_{n}_place')?.options ?? [] };
  const placeName = (place: string) => (place === 'germany' ? tt.form.germany : (places.find((o) => o.value === place)?.label ?? place));
  const list = [...view.trips].sort((a, b) => a.trip.start.localeCompare(b.trip.start));

  const moment = (at: string) => `${showDay(at.slice(0, 10), 'full')}, ${at.slice(11, 16)}`;
  const days = (shown: ShownTrip) => {
    const count = (kind: 'full' | 'partial' | 'none') => shown.days.filter((d) => d.kind === kind).length;
    return (['full', 'partial', 'none'] as const).filter((kind) => count(kind) > 0).map((kind) => `${count(kind)} ${text.short[kind]}`).join(', ');
  };
  const meals = (shown: ShownTrip) => {
    const parts = MEALS.map((meal) => [tt.form.meals[meal], shown.days.filter((d) => d.meals.includes(meal)).length] as const).filter(([, n]) => n > 0);
    return parts.length > 0 ? `${text.meals}: ${parts.map(([name, n]) => `${n} × ${name}`).join(', ')}` : '';
  };
  const all = {
    food: sum(list.map((s) => s.food)), car: sum(list.map((s) => s.car)), tickets: sum(list.map((s) => s.trip.tickets)),
    hotel: sum(list.map((s) => s.trip.hotel)), refund: sum(list.map((s) => s.trip.refund)), amount: sum(list.map((s) => s.amount)),
  };
  const names = [person && labelOf(person, entities), employer && labelOf(employer, entities)].filter(Boolean).join(', ');

  return (
    <main className="trips-print">
      <div className="trips-print-bar">
        <Link to={`/fall/${id}/los?s=${encodeURIComponent(`f:travel:${source}`)}`} className={buttonClass('quiet')}>
          <Icon name="back" />
          {text.back}
        </Link>
        <Button variant="primary" onClick={() => window.print()}>
          {text.button}
        </Button>
      </div>
      <article>
        <h1>{text.title(year)}</h1>
        <p>{names}</p>
        <div className="trips-print-scroll" tabIndex={0} role="group" aria-label={text.title(year)}>
          <table>
            <thead>
              <tr>
                {[text.head.when, text.head.where, text.head.days].map((name) => (
                  <th key={name} scope="col">
                    {name}
                  </th>
                ))}
                {[text.head.food, ...(view.employed ? [text.head.car] : []), text.head.tickets, text.head.hotel, ...(view.employed ? [text.head.refund] : []), text.head.sum].map((name) => (
                  <th key={name} scope="col" className="number">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.map((shown) => {
                const { trip } = shown;
                const abroad = [...new Set(shown.days.map((d) => d.country))].filter((p) => p !== 'germany').map(placeName);
                return (
                  <tr key={trip.id}>
                    <td className="trips-print-when">
                      {(trip.hours ?? 'exact') === 'exact' ? (
                        <>
                          {moment(trip.start)}
                          <br />
                          {moment(trip.end)}
                        </>
                      ) : (
                        <>
                          {showDay(trip.start.slice(0, 10), 'full')}
                          <br />
                          {trip.start.slice(0, 10) === trip.end.slice(0, 10) ? text.hours[trip.hours === 'short' ? 'short' : 'long'] : showDay(trip.end.slice(0, 10), 'full')}
                        </>
                      )}
                    </td>
                    <td>
                      <strong>{trip.place}</strong>
                      {trip.purpose && <span>{trip.purpose}</span>}
                      {abroad.length > 0 && <span>{abroad.join(', ')}</span>}
                    </td>
                    <td>
                      {days(shown)}
                      {meals(shown) && <span>{meals(shown)}</span>}
                    </td>
                    <td className="number">{money(shown.food)}</td>
                    {view.employed && (
                      <td className="number">
                        {money(shown.car)}
                        {trip.km > 0 && <span>{trip.km.toLocaleString('de-DE')} km</span>}
                      </td>
                    )}
                    <td className="number">{money(trip.tickets)}</td>
                    <td className="number">{money(trip.hotel)}</td>
                    {view.employed && <td className="number">{money(trip.refund)}</td>}
                    <td className="number">{formatMoneyPlain(shown.amount)}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row" colSpan={3}>
                  {text.sum}
                </th>
                <td className="number">{money(all.food)}</td>
                {view.employed && <td className="number">{money(all.car)}</td>}
                <td className="number">{money(all.tickets)}</td>
                <td className="number">{money(all.hotel)}</td>
                {view.employed && <td className="number">{money(all.refund)}</td>}
                <td className="number">{formatMoneyPlain(all.amount)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <div className="trips-print-notes">
          <p>{text.note}</p>
          {view.company_car && <p>{text.companyCar}</p>}
          {signOf(all.amount) < 0 && <p>{text.less}</p>}
          {view.long_stays.map((s) => (
            <p key={s.place}>{tt.list.longStay(s.place, showDay(s.from, 'full'))}</p>
          ))}
        </div>
      </article>
    </main>
  );
}
