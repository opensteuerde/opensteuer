/** Head and foot around every page of the public site. Plain HTML: no page needs a script for them. */
import type { ReactNode } from 'react';
import { Brand } from '../components/Brand';
import { l } from '../landing/texts';
import { t } from '../texts';
import { buttonClass, Icon } from '../ui';
import { guideOf, guidePath, SHELVES, TOPICS } from './guides';
import { APPS, ASSISTANTS, GUIDES, HELP, IMPRINT, OPEN_SOURCE, PRIVACY, SECURITY } from './info';
import { operator } from './operator';
import { breakable } from './text';
import { overview } from './ways';

export const start = `${operator.app}/start`;
const MENU: Array<[address: string, name: string]> = [
  [overview.path, overview.name],
  [GUIDES, 'Ratgeber'],
  [SECURITY, 'Deine Daten'],
  [APPS, 'Apps'],
  [HELP, 'Hilfe'],
];
const PROGRAM: Array<[address: string, name: string]> = [
  ['/', 'Startseite'],
  [overview.path, 'Steuererklärung machen'],
  [SECURITY, 'So schützen wir deine Daten'],
  [APPS, 'Apps und Installation'],
  [ASSISTANTS, 'Mit Claude und ChatGPT'],
  ...(operator.source ? [[OPEN_SOURCE, 'Open Source'] as [string, string]] : []),
  [HELP, 'Hilfe und Kontakt'],
];
const LEGAL: Array<[address: string, name: string]> = [
  [IMPRINT, l.soon.imprint],
  [PRIVACY, l.soon.privacy],
];

function Links({ of, here }: { of: Array<[string, string]>; here?: string }) {
  return (
    <ul>
      {of.map(([address, name]) => (
        <li key={address}>
          <a href={address} aria-current={address === here ? 'page' : undefined}>
            {breakable(name)}
          </a>
        </li>
      ))}
    </ul>
  );
}

export function SiteHeader({ here }: { here: string }) {
  return (
    <header className="lp-top st-header">
      <a href="#main" className="skip">
        {t.skipLink}
      </a>
      <div className="lp-header lp-wrap">
        <a href="/" className="brand" aria-label={t.appName}>
          <Brand />
        </a>
        <nav aria-label="Seiten">
          <Links of={MENU} here={here} />
        </nav>
        <a href={start} className={buttonClass('secondary', here === '/' ? 'st-go st-go--quiet' : 'st-go')}>
          {l.cta}
        </a>
        <details className="st-menu">
          <summary aria-label="Menü">
            <Icon name="menu" />
          </summary>
          <nav aria-label="Menü">
            <Links of={[...MENU, [ASSISTANTS, 'Mit Claude und ChatGPT']]} here={here} />
          </nav>
        </details>
      </div>
    </header>
  );
}

export function SiteFooter({ here }: { here: string }) {
  return (
    <footer className="lp-footer st-footer">
      <div className="lp-wrap">
        <nav aria-label="Alle Seiten">
          <div>
            <h2>opensteuer</h2>
            <Links of={PROGRAM} here={here} />
          </div>
          {[...TOPICS, ...SHELVES].map(([name, tab, slugs]) => (
            <div key={name} data-tab={tab}>
              <h2>{name}</h2>
              <Links of={slugs.map((slug) => [guidePath(slug), guideOf(slug).name])} here={here} />
            </div>
          ))}
          <div>
            <h2>{l.soon.legal}</h2>
            <Links of={[...LEGAL, ...(operator.source ? [[operator.source, 'Quellcode'] as [string, string]] : [])]} here={here} />
          </div>
        </nav>
        <p>{l.footer}</p>
      </div>
    </footer>
  );
}

/** The way from the start page to here, as links. */
export function Path({ of }: { of: Array<[address: string, name: string]> }) {
  return (
    <nav aria-label="Du bist hier" className="st-path">
      <ol>
        {of.map(([address, name], i) => (
          <li key={address}>{i === of.length - 1 ? <span aria-current="page">{name}</span> : <a href={address}>{name}</a>}</li>
        ))}
      </ol>
    </nav>
  );
}

export function Site({ here, children }: { here: string; children: ReactNode }) {
  return (
    <div className="lp st">
      <SiteHeader here={here} />
      <main id="main" tabIndex={-1}>
        {children}
      </main>
      <SiteFooter here={here} />
    </div>
  );
}

/** The last line of a page: where to go from here. */
export function Start({ title, text }: { title: string; text: string }) {
  return (
    <section className="st-start" aria-labelledby="start">
      <div className="lp-wrap">
        <div>
          <h2 id="start">{title}</h2>
          <p>{text}</p>
        </div>
        <a href={start} className={buttonClass('primary', 'lp-start')}>
          {l.cta}
        </a>
      </div>
    </section>
  );
}
