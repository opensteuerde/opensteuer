/** The calculation line by line. A chosen line shows its origin beside the list or, on small screens, below it. */
import { useId, useState } from 'react';
import { absMoney, formatMoney, signOf } from '../money';
import { Icon } from '../ui';
import { bars, type Bar } from './model';
import { d } from './texts';
import { Trace, type TraceLinks } from './Trace';
import type { Origins, Step } from './types';
import { useWide } from './useWide';
import './ledger.css';

interface Props extends TraceLinks {
  steps: Step[];
  origins: Origins;
}

interface LineProps {
  step: Step;
  bar: Bar;
  open: boolean;
  inline: boolean;
  onOpen: () => void;
  nameOf: TraceLinks['nameOf'];
  children: React.ReactNode;
}

function Line({ step, bar, open, inline, onOpen, nameOf, children }: LineProps) {
  const id = useId();
  const who = step.entity ? nameOf?.(step.entity) : undefined;
  const final = step.block === 'balance' && step.node === 'balance';
  const sign = signOf(step.amount);
  const kind = step.op === 'equals' ? (final ? 'final' : 'total') : step.op;
  const inner = (
    <>
      <span className="lg-label">
        {final && sign !== 0 ? (sign < 0 ? d.refundLine : d.paymentLine) : step.label}
        {who && <span className="lg-who">{who}</span>}
      </span>
      <span className="lg-track" aria-hidden="true">
        <span className="lg-bar" style={{ left: `${bar.start}%`, width: `${bar.width}%` }} />
      </span>
      <span className="lg-amount">
        {step.op === 'subtract' && (
          <>
            <span aria-hidden="true">− </span>
            <span className="sr-only">{d.minus} </span>
          </>
        )}
        {formatMoney(final ? absMoney(step.amount) : step.amount)}
      </span>
      <span className="lg-chevron">{step.origin && <Icon name="chevron" />}</span>
    </>
  );
  return (
    <li className={`lg-line lg-line--${kind}${final && sign < 0 ? ' lg-line--refund' : ''}`} data-amount={step.amount}>
      {step.origin ? (
        <button type="button" className="lg-row" onClick={onOpen} {...(inline ? { 'aria-expanded': open, 'aria-controls': open ? id : undefined } : { 'aria-current': open ? 'true' : undefined })}>
          {inner}
        </button>
      ) : (
        <div className="lg-row">{inner}</div>
      )}
      {inline && open && (
        <div className="lg-inline" id={id}>
          {children}
        </div>
      )}
    </li>
  );
}

export function Ledger({ steps, origins, nameOf, why, answer }: Props) {
  const wide = useWide(1200);
  // Nothing chosen yet: the panel starts with the result, the small screen with a closed list.
  const [chosen, setChosen] = useState<number | null>(null);
  const [path, setPath] = useState<string[]>([]);
  const selected = chosen ?? (wide ? steps.length - 1 : null);
  const start = selected === null ? null : (steps[selected]?.origin ?? null);
  const way = path.length > 0 && path[0] === start ? path : start ? [start] : [];
  const choose = (index: number) => {
    setPath([]);
    setChosen(!wide && index === selected ? null : index);
  };
  const trace = (layoutStart: boolean) => (
    <Trace key={selected} origins={origins} path={way} onPath={setPath} layout="stack" hideStart={layoutStart} nameOf={nameOf} why={why} answer={answer} />
  );
  return (
    <div className="lg">
      <section className="lg-list" aria-label={d.breakdown}>
        {(['income', 'tax', 'balance'] as const).map((block) => {
          const own = steps.map((step, index) => ({ step, index })).filter((l) => l.step.block === block);
          if (own.length === 0) return null;
          const geometry = bars(own.map((l) => l.step));
          return (
            <div key={block} className="lg-block">
              <h3>{d.blocks[block]}</h3>
              <ol>
                {own.map(({ step, index }, i) => (
                  <Line key={index} step={step} bar={geometry[i] as Bar} open={index === selected} inline={!wide} onOpen={() => choose(index)} nameOf={nameOf}>
                    {index === selected && trace(true)}
                  </Line>
                ))}
              </ol>
            </div>
          );
        })}
      </section>
      {wide && start && (
        <aside className="lg-panel" aria-label={d.trace.title}>
          <h2>{d.trace.title}</h2>
          {trace(false)}
        </aside>
      )}
    </div>
  );
}
