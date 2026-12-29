/** The sections below the story. Each has one picture that moves with the page. */
import { type CSSProperties, type ReactNode, useRef, useState } from 'react';
import { Brand } from '../components/Brand';
import { useEdition } from '../edition';
import { Icon, Picture, Points, Thing, type ThingName } from '../ui';
import { Amount, toCents } from './Amount';
import forgotten from './forgotten.json';
import { useMotion, useProgress } from './motion';
import { l } from './texts';

const gains = forgotten as Record<string, string>;
const place = (values: Record<string, number>) => values as CSSProperties;

/** Sets `--p` of its box while it comes into the window. */
function Enter({ className, children, label }: { className: string; children: ReactNode; label?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useProgress(ref, 'enter', useMotion());
  return (
    <div ref={ref} className={className} role={label ? 'group' : undefined} aria-label={label}>
      {children}
    </div>
  );
}

/** The register at the lower edge of the first screen: its tabs rise while the page moves up. */
const REGISTER: Array<[string, string]> = [
  ['job', 'Arbeit'],
  ['about', 'Selbstständig'],
  ['provision', 'Vorsorge'],
  ['family', 'Familie'],
  ['home', 'Wohnen'],
  ['money', 'Geld'],
  ['health', 'Gesundheit'],
  ['abroad', 'Ausland'],
];
export function Register() {
  const ref = useRef<HTMLDivElement>(null);
  useProgress(ref, 'enter', useMotion());
  return (
    <div ref={ref} className="lp-edge" aria-hidden="true">
      {REGISTER.map(([tab, label], i) => (
        <span key={tab} data-tab={tab} style={place({ '--i': i })}>
          <i>{label}</i>
        </span>
      ))}
    </div>
  );
}

export function OpenSource({ soon }: { soon: boolean }) {
  const { chain, text, title } = l.open;
  const facts = l.open.facts.map((fact) => (soon && fact[0] === l.soon.source[0] ? l.soon.source : fact));
  return (
    <section id="offen" className="lp-section lp-open" aria-labelledby="open">
      <div className="lp-wrap">
        <div className="lp-open-head">
          <h2 id="open">{title}</h2>
          <p>{text}</p>
        </div>
        <Enter className="lp-chain" label={chain.label}>
          <div className="lp-link" data-tab="home">
            <Thing name="roller" />
            <span>{chain.bill[0]}</span>
            <strong>{chain.bill[1]}</strong>
            <small>{chain.bill[2]}</small>
          </div>
          <i aria-hidden="true" />
          <div className="lp-link lp-link--rule">
            <code aria-hidden="true">
              household_reduction_rate:{'\n'}
              {'  '}value: <mark>"20"</mark>
              {'\n'}
              {'  '}unit: percent{'\n'}
              {'  '}citation: "§ 35a Abs. 1 bis 3 EStG"
            </code>
            <span>{chain.rule[0]}</span>
            <strong>{chain.rule[1]}</strong>
            <small>{chain.rule[2]}</small>
          </div>
          <i aria-hidden="true" />
          <div className="lp-link lp-link--result">
            <span>{chain.result[0]}</span>
            <strong>{chain.result[1]}</strong>
            <small>{chain.result[2]}</small>
          </div>
        </Enter>
        <ul className="lp-facts">
          {facts.map(([name, about]) => (
            <li key={name}>
              <h3>{name}</h3>
              <p>{about}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Forgotten() {
  const { items, note, text, title } = l.forgotten;
  const motion = useMotion();
  const wall = useRef<HTMLUListElement>(null);
  const [seen, setSeen] = useState(items.length);
  // A tile counts as soon as it stands in the lower half of the window.
  useProgress(wall, 'enter', motion, () => {
    const limit = window.innerHeight * 0.8;
    setSeen([...(wall.current?.children ?? [])].filter((tile) => tile.getBoundingClientRect().top < limit).length);
  });
  const sum = items.slice(0, seen).reduce((total, [key]) => total + toCents(gains[key] as string), 0);
  return (
    <section className="lp-section lp-forgotten" aria-labelledby="forgotten">
      <div className="lp-wrap lp-split">
        <div className="lp-split-head lp-stay">
          <h2 id="forgotten">{title}</h2>
          <p>{text}</p>
          <p className="lp-sum">
            <Amount cents={sum} gain />
          </p>
          <small>{note}</small>
        </div>
        <ul className="lp-wall" ref={wall}>
          {items.map(([key, name, tab, label], i) => (
            <li key={key} data-tab={tab} data-wait={i >= seen || undefined}>
              <Thing name={name} />
              <span>{label}</span>
              <b>
                + {(gains[key] as string).replace('.00', '')} €
              </b>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** The register tab and the picture of each group of people. */
const TOPICS: Record<string, [tab: string, picture: string]> = {
  briefcase: ['job', 'job'],
  shop: ['about', 'business'],
  armchair: ['provision', 'provision'],
  blocks: ['family', 'family'],
  key: ['home', 'rental'],
  chart: ['money', 'capital'],
  leaf: ['health', 'farm'],
  globe: ['abroad', 'abroad'],
};

export function Coverage() {
  const ref = useRef<HTMLUListElement>(null);
  useProgress(ref, 'enter', useMotion());
  return (
    <section id="abdeckung" className="lp-section" aria-labelledby="coverage">
      <div className="lp-wrap">
        <h2 id="coverage">{l.coverage.title}</h2>
        <ul className="lp-topics" ref={ref}>
          {l.coverage.topics.map(([icon, label], i) => {
            const [tab, picture] = TOPICS[icon as string] as [string, string];
            return (
              <li key={label} className="card" data-tab={tab} style={place({ '--col': i % 4, '--row': Math.floor(i / 4), '--i': i })}>
                {label}
                <Picture group={picture} />
              </li>
            );
          })}
        </ul>
        <details className="lp-coverage">
          <summary>
            {l.coverage.details}
            <Icon name="chevron" size={20} />
          </summary>
          <p>{l.coverage.lead}</p>
          <ul>
            {l.coverage.rows.map(([area, yes, no]) => (
              <li key={area}>
                <h3>{area}</h3>
                <Points items={(yes ?? '').split(', ').map((one) => ['check', one] as const)} />
                <h4>{l.coverage.no}</h4>
                <Points items={(no ?? '').split(', ').map((one) => ['close', one] as const)} />
              </li>
            ))}
          </ul>
        </details>
      </div>
    </section>
  );
}

const PAPERS: Array<[ThingName, string]> = [
  ['certificate', 'family'],
  ['receipts', 'job'],
  ['healthcard', 'health'],
];

export function Data() {
  return (
    <section className="lp-section lp-data" aria-labelledby="data">
      <Enter className="lp-wrap lp-split lp-split--even">
        <div className="lp-split-head">
          <h2 id="data">{l.data.title}</h2>
          <p>{l.data.text}</p>
          <details className="lp-more">
            <summary>
              {l.data.more}
              <Icon name="chevron" size={20} />
            </summary>
            <dl>
              {(useEdition() ? l.browser.data : l.data.items).map(([title, text]) => (
                <div key={title}>
                  <dt>{title}</dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
          </details>
        </div>
        <div className="lp-device" aria-hidden="true">
          {PAPERS.map(([name, tab], i) => (
            <span key={name} data-tab={tab} style={place({ '--i': i })}>
              <Thing name={name} />
            </span>
          ))}
          <svg viewBox="0 0 520 330" focusable="false">
            <path className="lid" d="M84 20h352a18 18 0 0 1 18 18v222H66V38a18 18 0 0 1 18-18z" />
            <path className="screen" d="M88 42h344v196H88z" />
            <path className="base" d="M20 260h480l-14 30a18 18 0 0 1-16 10H50a18 18 0 0 1-16-10z" />
            <path className="notch" d="M214 260h92v8a8 8 0 0 1-8 8h-76a8 8 0 0 1-8-8z" />
            <g className="lock">
              <path className="shackle" d="M236 132v-22a24 24 0 0 1 48 0v22" />
              <rect x="222" y="128" width="76" height="60" rx="10" />
              <circle cx="260" cy="156" r="8" />
            </g>
          </svg>
        </div>
      </Enter>
    </section>
  );
}

export function Install() {
  return (
    <section id="installieren" className="lp-section" aria-labelledby="get">
      <div className="lp-wrap lp-split">
        <div className="lp-split-head">
          <h2 id="get">{l.get.title}</h2>
          <p>{l.get.text}</p>
        </div>
        <ol className="lp-install">
          {l.get.steps.map(([title, text]) => (
            <li key={title} className="card">
              <strong>{title}</strong>
              {text?.startsWith('docker ') ? <code>{text}</code> : <span>{text}</span>}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/** The name of the product, large; the highlighter runs over its first word. */
export function Closing({ title, children }: { title: string; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useProgress(ref, 'enter', useMotion());
  return (
    <section ref={ref} className="lp-closing" aria-labelledby="closing">
      <div className="lp-wrap">
        <h2 id="closing">{title}</h2>
        {children}
        <p className="lp-name" aria-hidden="true">
          <Brand />
        </p>
      </div>
    </section>
  );
}
