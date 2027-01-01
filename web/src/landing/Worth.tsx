/** Why filing is worth it: the official statistics, the way to work calculated by the engine, and the years that are still open. */
import { type CSSProperties, useRef, useState } from 'react';
import { formatMoney } from '../money';
import { Thing } from '../ui';
import { Amount, toCents } from './Amount';
import { useMotion, useProgress } from './motion';
import statistics from './statistics.json';
import { l } from './texts';
import worth from './worth.json';

const place = (values: Record<string, number | string>) => values as CSSProperties;
const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const millions = (value: string) => Math.trunc(Number(value) + 0.5);

/** One figure for a million people; the yellow ones got money back. */
export function Refunds({ linked }: { linked: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useProgress(ref, 'enter', useMotion());
  const { average, people, source, title } = l.worth;
  const back = millions(statistics.refunded_millions);
  const all = back + millions(statistics.paid_millions);
  return (
    <section className="lp-section lp-refunds" aria-labelledby="worth">
      <div className="lp-wrap lp-split">
        <div>
          <h2 id="worth">{title}</h2>
          <p className="lp-big">{average[0]}</p>
          <p className="lp-say">{average[1]}</p>
        </div>
        <figure>
          <div className="lp-people" ref={ref} role="img" aria-label={people.label}>
            {Array.from({ length: all }, (_, i) => (
              <span key={i} data-back={i < back || undefined} style={place({ '--i': i })}>
                <svg viewBox="0 0 60 84" aria-hidden="true" focusable="false">
                  <circle cx="30" cy="17" r="14" />
                  <path d="M4 84V62a26 26 0 0 1 52 0v22z" />
                </svg>
                {i < back && <i>€</i>}
              </span>
            ))}
          </div>
          <figcaption>
            {people.text}
            {linked ? <a href={statistics.address}>{source}</a> : <span>{source}</span>}
          </figcaption>
        </figure>
      </div>
    </section>
  );
}

const steps = worth.commute as Array<[number, string]>;
const highest = toCents(steps.at(-1)?.[1] as string);
const START = steps.findIndex(([km]) => km === 30);

/** Move the car: the distance to work against the tax it saves. The amounts stand in worth.json. */
export function Distance() {
  const ref = useRef<HTMLDivElement>(null);
  useProgress(ref, 'enter', useMotion());
  const [at, setAt] = useState(START);
  const { label, none, note, result, title, unit } = l.distance;
  const [km, saving] = steps[at] as [number, string];
  const cents = toCents(saving);
  return (
    <section className="lp-section lp-distance" data-tab="job" aria-labelledby="distance">
      <div className="lp-wrap lp-split">
        <div>
          <h2 id="distance">{title}</h2>
          <p className="lp-big">
            <Amount cents={cents} />
          </p>
          <p className="lp-say">{cents ? result(km) : none}</p>
        </div>
        <div className="lp-road" ref={ref} style={place({ '--at': at / (steps.length - 1) })}>
          <div className="lp-bars" aria-hidden="true">
            {steps.map(([one, amount], i) => (
              <i key={one} data-on={i === at || undefined} style={place({ '--h': toCents(amount) / highest, '--i': i })} />
            ))}
          </div>
          <div className="lp-drive">
            <Thing name="car" />
            <input type="range" min={0} max={steps.length - 1} step={1} value={at} aria-label={label} aria-valuetext={`${km} ${unit}, ${formatMoney(saving)} ${result(km)}`} onChange={(event) => setAt(Number(event.target.value))} />
          </div>
          <p className="lp-scale" aria-hidden="true">
            <span>
              {steps[0]?.[0]} {unit}
            </span>
            <strong>
              {km} {unit}
            </strong>
            <span>
              {steps.at(-1)?.[0]} {unit}
            </span>
          </p>
          <p className="lp-note">{note}</p>
        </div>
      </div>
    </section>
  );
}

/** Three years can still be filed by choice; the oldest runs out first. */
export function Years({ more }: { more?: string }) {
  const ref = useRef<HTMLOListElement>(null);
  useProgress(ref, 'enter', useMotion());
  const { link, note, text, title, until } = l.years;
  return (
    <section className="lp-section lp-years" data-tab="about" aria-labelledby="years">
      <div className="lp-wrap">
        <h2 id="years">{title}</h2>
        <p className="lp-say">{text}</p>
        <ol ref={ref}>
          {Object.entries(worth.deadlines).map(([year, last], i) => (
            <li key={year} style={place({ '--i': i })}>
              <strong>{year}</strong>
              <span>
                {until} <b>{day(last)}</b>
              </span>
            </li>
          ))}
        </ol>
        <div className="lp-years-end">
          <p>{note}</p>
          {more && (
            <a href={more} className="ui-button ui-button--secondary">
              {link}
            </a>
          )}
        </div>
      </div>
    </section>
  );
}
