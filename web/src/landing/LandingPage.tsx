/** `/` for visitors without a case and `/info`: the product itself on the first screen, then what it does as you scroll. */
import { useEffect } from 'react';
import { Link } from 'react-router';
import { Brand } from '../components/Brand';
import { useEdition } from '../edition';
import { t } from '../texts';
import { buttonClass, trackInputModality } from '../ui';
import { Asked } from './Asked';
import { Demo } from './Demo';
import { useMotion } from './motion';
import { Closing, Coverage, Data, Forgotten, Guides, Helpers, Install, OpenSource, Register } from './sections';
import { Story } from './Story';
import { l } from './texts';
import { Distance, Refunds, Years } from './Worth';
import './landing.css';

/** What the public site adds: the program is at another address, and head and foot of the page come from the site. */
export type PublicSite = { start: string; security: string; guides: string; groups: string; years: string; helpers: string; source?: string };

export function questionsOf({ soon, site, edition }: { soon?: boolean; site?: PublicSite; edition: unknown }): string[][] {
  const all = l.faq.items.map((item) => (edition && item[0] === l.browser.nextYear[0] ? l.browser.nextYear : item));
  if (soon) return [l.soon.faq, ...l.faq.items.slice(0, -1), [l.faq.items.at(-1)?.[0] as string, l.soon.open]];
  // Nobody can look at source code without an address.
  return site ? [l.site.account, ...all.slice(0, 2), l.site.early, ...all.slice(2, site.source ? undefined : -1)] : all;
}

/** `soon` is the public site before the start: nothing to sign up for, install or open yet. `site` is the one after it. */
export function LandingPage({ hasCase = false, soon = false, site }: { hasCase?: boolean; soon?: boolean; site?: PublicSite }) {
  const motion = useMotion();
  const edition = useEdition();
  const install = !soon && !edition;
  useEffect(() => trackInputModality(), []);
  useEffect(() => {
    document.title = 'opensteuer: Steuererklärung kostenlos selbst machen';
  }, []);
  const start = soon ? (
    <p className="lp-soon">
      <strong>{l.soon.badge}</strong>
      <span>{l.soon.note}</span>
    </p>
  ) : site ? (
    <a href={site.start} className={buttonClass('primary', 'lp-start')}>
      {l.cta}
    </a>
  ) : (
    <Link to="/start" className={buttonClass('primary', 'lp-start')}>
      {l.cta}
    </Link>
  );
  const sections = [
    ['ablauf', l.nav.how],
    ['offen', l.nav.open],
    ['abdeckung', l.nav.coverage],
    ...(install ? [['installieren', l.nav.get]] : []),
    ['fragen', l.nav.faq],
  ];
  const questions = questionsOf({ soon, site, edition });
  return (
    <div className="lp" data-motion={motion || undefined}>
      {!site && (
        <>
          <a href="#main" className="skip">
            {t.skipLink}
          </a>
          <header className="lp-top">
            <div className="lp-header lp-wrap">
              <Link to="/" className="brand" aria-label={t.appName}>
                <Brand />
              </Link>
              <nav aria-label={l.nav.label}>
                {sections.map(([id, label]) => (
                  <a key={id} href={`#${id}`}>
                    {label}
                  </a>
                ))}
              </nav>
              {soon ? (
                <span className="lp-badge">{l.soon.badge}</span>
              ) : (
                <Link to={hasCase ? '/uebersicht' : '/start'} className={buttonClass('secondary')}>
                  {hasCase ? l.overview : l.cta}
                </Link>
              )}
            </div>
          </header>
        </>
      )}
      <main id="main" tabIndex={-1}>
        <div className="lp-top">
          <div className="lp-hero lp-wrap">
            <div className="lp-pitch">
              <h1>{l.title}</h1>
              <p className="lp-lead">{l.lead}</p>
              {start}
              <p className="lp-soft">{site ? l.site.note : l.leadNote}</p>
            </div>
            <Demo />
          </div>
          <Register />
        </div>
        <Data more={site && { address: site.security, name: l.site.data }} />
        <Refunds linked={!soon} />
        <Story />
        <Distance />
        <OpenSource other={soon ? l.soon.source : site && !site.source ? l.site.fact : undefined} />
        <Years more={site?.years} />
        <Forgotten />
        {site && <Helpers more={site.helpers} />}
        <Coverage groups={site?.groups} />
        {site && <Guides address={site.guides} />}
        {install && <Install />}
        <section id="fragen" className="lp-section" aria-labelledby="faq">
          <div className="lp-wrap">
            <h2 id="faq">{l.faq.title}</h2>
            <Asked questions={questions} />
          </div>
        </section>
        <Closing title={soon ? l.soon.closing : l.closing.title}>
          {!soon && start}
        </Closing>
      </main>
      {!site && (
        <footer className="lp-footer">
          <div className="lp-wrap">
            <p>{l.footer}</p>
            {soon && (
              <nav aria-label={l.soon.legal}>
                <a href="/impressum/">{l.soon.imprint}</a>
                <a href="/datenschutz/">{l.soon.privacy}</a>
              </nav>
            )}
          </div>
        </footer>
      )}
    </div>
  );
}
