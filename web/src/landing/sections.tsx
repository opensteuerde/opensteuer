/** The sections below the story. Each has one picture that moves with the page. */
import { type CSSProperties, type ReactNode, useRef, useState } from 'react';
import { Brand } from '../components/Brand';
import { useEdition } from '../edition';
import { buttonClass, Icon, Picture, Points, Thing, type ThingName } from '../ui';
import { Amount, toCents } from './Amount';
import forgotten from './forgotten.json';
import { useMotion, useProgress } from './motion';
import { l } from './texts';
import { Vault } from './Vault';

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

/** Picture and register tab of each fact. */
const FACTS: Array<[ThingName, string]> = [
  ['piggy', 'family'],
  ['glasses', 'health'],
  ['scales', 'home'],
  ['calendar', 'about'],
];

/** `other` stands in for the fact about the source code while that cannot be seen. */
export function OpenSource({ other }: { other?: string[] }) {
  const { chain, text, title } = l.open;
  const facts = l.open.facts.map((fact) => (other && fact[0] === l.soon.source[0] ? other : fact));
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
          {facts.map(([name, about], i) => (
            <li key={name} data-tab={FACTS[i]?.[1]}>
              <Thing name={FACTS[i]?.[0] as ThingName} />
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

/** The groups of the public site: each tile leads to the page for these people. */
function Groups({ all }: { all: string }) {
  const { groups, name } = l.site.groups;
  return (
    <ul className="lp-topics">
      {groups.map(([address, tab, picture, label]) => (
        <li key={address}>
          <a href={address} className="card" data-tab={tab}>
            {label}
            {picture.startsWith('thing:') ? <Thing name={picture.slice(6) as ThingName} /> : <Picture group={picture} />}
          </a>
        </li>
      ))}
      <li>
        <a href={all} className="card lp-topics-all">
          {name}
          <Icon name="next" size={20} />
        </a>
      </li>
    </ul>
  );
}

/** The same people without pages of their own: the cards lie on one pile and spread out. */
function Pile() {
  const ref = useRef<HTMLUListElement>(null);
  useProgress(ref, 'enter', useMotion());
  return (
    <ul className="lp-topics lp-topics--pile" ref={ref}>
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
  );
}

/** `groups` is the address of the page with all groups. */
export function Coverage({ groups }: { groups?: string }) {
  return (
    <section id="abdeckung" className="lp-section" aria-labelledby="coverage">
      <div className="lp-wrap">
        <h2 id="coverage">{l.coverage.title}</h2>
        {groups ? <Groups all={groups} /> : <Pile />}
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

/** `more` leads to the page about this; without it the details unfold here. */
export function Data({ more }: { more?: { address: string; name: string } }) {
  const edition = useEdition();
  return (
    <section className="lp-section lp-data" aria-labelledby="data">
      <div className="lp-wrap">
        <div className="lp-data-head">
          <h2 id="data">{l.data.title}</h2>
          <p>{l.data.text}</p>
        </div>
        <Enter className="lp-data-vault">
          <Vault />
        </Enter>
        {more ? (
          <a href={more.address} className={buttonClass('secondary', 'lp-data-more')}>
            {more.name}
          </a>
        ) : (
          <details className="lp-more">
            <summary>
              {l.data.more}
              <Icon name="chevron" size={20} />
            </summary>
            <dl>
              {(edition ? l.browser.data : l.data.items).map(([title, text]) => (
                <div key={title}>
                  <dt>{title}</dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
          </details>
        )}
      </div>
    </section>
  );
}

/** With a language model or without: both are complete, only one of them sends something. */
export function Helpers({ more }: { more: string }) {
  const { link, title, ways } = l.site.helpers;
  return (
    <section className="lp-section lp-helpers" aria-labelledby="helpers">
      <div className="lp-wrap">
        <h2 id="helpers">{title}</h2>
        <ul>
          {ways.map(([thing, tab, name, text, goes]) => (
            <li key={name} data-tab={tab}>
              <Thing name={thing} />
              <h3>{name}</h3>
              <p>{text}</p>
              <p>
                <strong>{goes}</strong>
              </p>
            </li>
          ))}
        </ul>
        <a href={more} className={buttonClass('secondary')}>
          {link}
        </a>
      </div>
    </section>
  );
}

/** Some pages of the guide on the public site. */
export function Guides({ address }: { address: string }) {
  const { all, items, title } = l.site.guides;
  return (
    <section className="lp-section lp-guides" aria-labelledby="guides">
      <div className="lp-wrap">
        <h2 id="guides">{title}</h2>
        <ul>
          {items.map(([slug, name, tab, label]) => (
            <li key={slug}>
              <a href={`${address}${slug}/`} className="st-tile" data-tab={tab}>
                <Thing name={name} />
                <span>{label}</span>
              </a>
            </li>
          ))}
        </ul>
        <a href={address} className={buttonClass('secondary')}>
          {all}
        </a>
      </div>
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

/** Questions as rows over the whole width; each opens softly (landing.css). */
export function Questions({ of }: { of: string[][] }) {
  return (
    <div className="lp-faq">
      {of.map(([question, answer]) => (
        <details key={question}>
          <summary>
            {question}
            <Icon name="chevron" size={20} />
          </summary>
          <p>{answer}</p>
        </details>
      ))}
    </div>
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
