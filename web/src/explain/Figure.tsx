// The three pictures. Every amount comes from the server; here they only become lengths.
import { useId, useState } from 'react';
import { formatMoney, signOf, toCents } from '../money';
import { ChoiceGroup } from '../ui';
import type { FigureName, Figures } from './api';
import { e } from './texts';

/** "42000.00" -> "42.000 €"; cents only where there are some. */
const euros = (value: string) => formatMoney(value).replace(',00', '');

/** Length of an amount as a share of the longest one, in percent. */
const share = (part: string, whole: string) => `${Number((toCents(part) * 10_000n) / toCents(whole)) / 100}%`;

export function Figure({ name, figures }: { name: FigureName; figures: Figures }) {
  if (name === 'steps') return <Steps figure={figures.steps} />;
  if (name === 'hundred') return <Hundred points={figures.hundred} />;
  return <Flat figure={figures.flat} />;
}

function Steps({ figure }: { figure: Figures['steps'] }) {
  const [at, setAt] = useState(1);
  const id = useId();
  const shown = figure.cases[at];
  if (!shown) return null;
  const whole = shown.wages;
  const afterWork = [shown.taxable_income, shown.special_expenses];
  const lines = [
    { label: e.steps.wages, amount: shown.wages, from: '0%' },
    { label: e.steps.work, amount: shown.work_expenses, from: `calc(${afterWork.map((part) => share(part, whole)).join(' + ')})`, off: true },
    { label: e.steps.insurance, amount: shown.special_expenses, from: share(shown.taxable_income, whole), off: true },
    { label: e.steps.taxable, amount: shown.taxable_income, from: '0%', free: true },
    { label: e.steps.tax, amount: shown.tariff_tax, from: '0%', tax: true },
  ];
  return (
    <figure className="ex-figure" aria-label={e.figure.steps}>
      <p id={id} className="ex-label">
        {e.steps.pick}
      </p>
      <ChoiceGroup options={figure.cases.map((entry, i) => ({ value: i, label: euros(entry.wages) }))} selected={[at]} onToggle={setAt} labelledBy={id} />
      <dl className="ex-steps">
        {lines.map((line) => (
          <div key={line.label} className={line.tax ? 'ex-step ex-step--tax' : line.off ? 'ex-step ex-step--off' : 'ex-step'}>
            <dt>{line.label}</dt>
            <dd>
              <span>{euros(line.amount)}</span>
              <span className="ex-bar" aria-hidden="true">
                <span style={{ width: share(line.amount, whole), marginLeft: line.from }}>{line.free && <span style={{ width: share(figure.basic, line.amount) }} />}</span>
              </span>
            </dd>
          </div>
        ))}
      </dl>
      <figcaption>
        {e.steps.free(euros(figure.basic))} {e.steps.who}
      </figcaption>
    </figure>
  );
}

function Slider({ label, value, max, text, onChange }: { label: string; value: number; max: number; text: string; onChange: (value: number) => void }) {
  const id = useId();
  return (
    <div className="ex-slider">
      <label htmlFor={id}>{label}</label>
      <strong aria-hidden="true">{text}</strong>
      <input id={id} type="range" min={0} max={max} value={value} aria-valuetext={text} style={{ '--at': `${(value * 100) / max}%` } as React.CSSProperties} onChange={(event) => onChange(event.target.valueAsNumber)} />
    </div>
  );
}

/** Where a slider stands before anybody touched it: about `part` of the way. */
const startAt = (length: number, part: number) => Math.floor((length - 1) * part);

function Hundred({ points }: { points: Figures['hundred'] }) {
  const [at, setAt] = useState(startAt(points.length, 0.4));
  const point = points[at];
  if (!point) return null;
  const nothing = signOf(point.back) === 0;
  return (
    <figure className="ex-figure" aria-label={e.figure.hundred}>
      <Slider label={e.hundred.slider} value={at} max={points.length - 1} text={euros(point.income)} onChange={setAt} />
      <div className="ex-hundred" aria-hidden="true">
        <span className="ex-back" style={{ width: `${toCents(point.back) / 100n}%` }}>
          {!nothing && euros(point.back)}
        </span>
        <span className="ex-rest">{euros(point.rest)}</span>
      </div>
      <div className="ex-hundred-names" aria-hidden="true">
        <span>{nothing ? '' : e.hundred.back}</span>
        <span>{e.hundred.rest}</span>
      </div>
      <p role="status">{nothing ? e.hundred.nothing : e.hundred.result(euros(point.back), euros(point.rest))}</p>
      <figcaption>{e.hundred.who}</figcaption>
    </figure>
  );
}

function Flat({ figure }: { figure: Figures['flat'] }) {
  const { amount, points } = figure;
  const [at, setAt] = useState(startAt(points.length, 0.3));
  const point = points[at];
  const most = points.at(-1)?.spent;
  if (!point || !most) return null;
  const extra = signOf(point.extra) > 0;
  const missing = signOf(point.missing) > 0;
  return (
    <figure className="ex-figure" aria-label={e.figure.flat}>
      <Slider label={e.flat.slider} value={at} max={points.length - 1} text={euros(point.spent)} onChange={setAt} />
      <div className="ex-flat" aria-hidden="true" style={{ '--flat': share(amount, most) } as React.CSSProperties}>
        <span className="ex-flat-spent" style={{ width: share(point.spent, most) }} />
        {extra && <span className="ex-flat-extra" style={{ width: share(point.extra, most) }} />}
        <span className="ex-flat-mark">{e.flat.mark(euros(amount))}</span>
      </div>
      <p role="status">
        {extra ? e.flat.above(euros(point.spent), euros(point.extra)) : missing ? e.flat.below(euros(amount), euros(point.missing)) : e.flat.even(euros(amount))}
      </p>
    </figure>
  );
}
