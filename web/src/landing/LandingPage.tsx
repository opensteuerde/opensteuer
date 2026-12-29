/** `/` for visitors without a case and `/info`: the product itself on the first screen, then what it does as you scroll. */
import { useEffect } from 'react';
import { Link } from 'react-router';
import { Brand } from '../components/Brand';
import { useEdition } from '../edition';
import { t } from '../texts';
import { buttonClass, Icon, trackInputModality } from '../ui';
import { Demo } from './Demo';
import { useMotion } from './motion';
import { Closing, Coverage, Data, Forgotten, Install, OpenSource, Register } from './sections';
import { Story } from './Story';
import { l } from './texts';
import './landing.css';

/** `soon` is the public site before the start: nothing to sign up for, install or open yet. */
export function LandingPage({ hasCase = false, soon = false }: { hasCase?: boolean; soon?: boolean }) {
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
  const questions = soon ? [l.soon.faq, ...l.faq.items.slice(0, -1), [l.faq.items.at(-1)?.[0], l.soon.open]] : l.faq.items.map((item) => (edition && item[0] === l.browser.nextYear[0] ? l.browser.nextYear : item));
  return (
    <div className="lp" data-motion={motion || undefined}>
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
      <main id="main" tabIndex={-1}>
        <div className="lp-top">
          <div className="lp-hero lp-wrap">
            <div className="lp-pitch">
              <h1>{l.title}</h1>
              <p className="lp-lead">{l.lead}</p>
              {start}
              <p className="lp-soft">{l.leadNote}</p>
            </div>
            <Demo />
          </div>
          <Register />
        </div>
        <Story />
        <OpenSource soon={soon} />
        <Forgotten />
        <Coverage />
        <Data />
        {install && <Install />}
        <section id="fragen" className="lp-section" aria-labelledby="faq">
          <div className="lp-wrap lp-split">
            <h2 id="faq" className="lp-split-head">
              {l.faq.title}
            </h2>
            <div className="lp-faq">
              {questions.map(([question, answer]) => (
                <details key={question} className="card">
                  <summary>
                    {question}
                    <Icon name="chevron" size={20} />
                  </summary>
                  <p>{answer}</p>
                </details>
              ))}
            </div>
          </div>
        </section>
        <Closing title={soon ? l.soon.closing : l.closing.title}>
          {!soon && (
            <Link to="/start" className={buttonClass('primary', 'lp-start')}>
              {l.cta}
            </Link>
          )}
        </Closing>
      </main>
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
    </div>
  );
}
