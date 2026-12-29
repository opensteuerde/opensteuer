/**
 * The three steps as one picture that plays while scrolling: tiles are tapped, the slip is read, the envelope leaves.
 * Without motion the same three steps stand side by side.
 */
import { type CSSProperties, useRef, useState } from 'react';
import { useEdition } from '../edition';
import { Icon, Thing } from '../ui';
import { Amount } from './Amount';
import { refund } from './Demo';
import { between, useMotion, useProgress } from './motion';
import { l } from './texts';

const { items, wall, lines } = l.steps;
const TABS = ['job', 'provision', 'home'];
/** The tiles of the wall that are tapped, in this order, and the topic of the demo behind each. */
const TAPS = [
  [1, 'commute'],
  [3, 'craftsmen'],
  [7, 'training'],
  [5, 'donations'],
] as const;

function Wall({ taps, finger }: { taps: number; finger: boolean }) {
  const next = TAPS[Math.min(taps, TAPS.length) - 1]?.[0];
  return (
    <div className="lp-act lp-act--wall">
      {wall.map(([name, tab], i) => (
        <span key={name} data-tab={tab} data-on={TAPS.slice(0, taps).some(([at]) => at === i) || undefined}>
          <Thing name={name} />
          <i>
            <Icon name="check" size={20} />
          </i>
        </span>
      ))}
      {finger && next !== undefined && <b key={taps} style={{ left: `${((next % 3) + 0.5) * 33.33}%`, top: `${(Math.floor(next / 3) + 0.5) * 33.33}%` }} />}
    </div>
  );
}

function Slip({ read }: { read: number }) {
  return (
    <div className="lp-act lp-act--slip">
      <div>
        <strong>{l.steps.slip}</strong>
        {lines.map(([label, amount], i) => (
          <p key={label} data-on={i < read || undefined}>
            <span>{label}</span>
            <span>{amount}</span>
          </p>
        ))}
        <b />
      </div>
    </div>
  );
}

function Envelope() {
  return (
    <div className="lp-act lp-act--envelope">
      <svg viewBox="0 0 400 300" aria-hidden="true" focusable="false">
        <path className="back" d="M30 110h340v170H30z" />
        <path className="flap-open" d="M30 110 200 0l170 110z" />
        <g className="paper">
          <path className="white" d="M70 20h260v230H70z" />
          <path className="yellow" d="M94 48h120v26H94z" />
          <path className="line" d="M94 96h212v9H94zM94 118h180v9H94zM94 140h198v9H94z" />
        </g>
        <path className="front" d="M30 110l170 108 170-108v170H30z" />
        <path className="side" d="M30 280l138-104 32 20 32-20 138 104z" />
      </svg>
    </div>
  );
}

/** Without a server only a PDF can be read. */
function useStepText() {
  const edition = useEdition();
  return (item: (typeof items)[number]) => (edition && item === items[1] ? l.browser.upload : item.text);
}

function Pinned() {
  const textOf = useStepText();
  const ref = useRef<HTMLElement>(null);
  const [step, setStep] = useState(0);
  const [taps, setTaps] = useState(0);
  const [read, setRead] = useState(0);
  useProgress(ref, 'pin', true, (p) => {
    setStep(p < 0.36 ? 0 : p < 0.7 ? 1 : 2);
    setTaps(Math.floor(between(p, 0.02, 0.27) * (TAPS.length + 0.01)));
    setRead(Math.floor(between(p, 0.44, 0.62) * (lines.length + 0.01)));
    const style = ref.current?.style;
    style?.setProperty('--read', between(p, 0.44, 0.62).toFixed(4));
    style?.setProperty('--pack', between(p, 0.74, 0.85).toFixed(4));
    style?.setProperty('--send', between(p, 0.87, 0.98).toFixed(4));
  });
  const cents = refund(TAPS.slice(0, taps).map(([, topic]) => topic));
  return (
    <section ref={ref} id="ablauf" className="lp-story" data-tab={TABS[step]} data-step={step} aria-labelledby="how">
      <div className="lp-pin">
        <div className="lp-wrap lp-story-grid">
          <div className="lp-story-text">
            <h2 id="how">{l.steps.title}</h2>
            <ol>
              {items.map((item, i) => (
                <li key={item.title} data-now={i === step || undefined}>
                  <span>{i + 1}</span>
                  <div>
                    <h3>{item.title}</h3>
                    <p>{textOf(item)}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <div className="lp-stage" aria-hidden="true">
            <Wall taps={taps} finger={step === 0 && taps > 0} />
            <Slip read={read} />
            <Envelope />
            <div className="lp-scraps">
              {Array.from({ length: 14 }, (_, i) => (
                <span key={i} style={{ '--i': i, '--far': (i * 5) % 4 } as CSSProperties} />
              ))}
            </div>
            <p className="lp-ticket">
              <span>{l.steps.refund}</span>
              <strong>
                <Amount cents={cents} />
              </strong>
              <small>{l.steps.example}</small>
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Still() {
  const textOf = useStepText();
  const acts = [<Wall key="wall" taps={TAPS.length} finger={false} />, <Slip key="slip" read={lines.length} />, <Envelope key="envelope" />];
  return (
    <section id="ablauf" className="lp-section" aria-labelledby="how">
      <div className="lp-wrap">
        <h2 id="how">{l.steps.title}</h2>
        <ol className="lp-steps">
          {items.map((item, i) => (
            <li key={item.title}>
              <div className="lp-scene" data-tab={TABS[i]} aria-hidden="true">
                {acts[i]}
              </div>
              <h3>
                {i + 1}. {item.title}
              </h3>
              <p>{textOf(item)}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

export function Story() {
  return useMotion() ? <Pinned /> : <Still />;
}
