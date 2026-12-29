/** The pieces the steps of the way to the tax office share. */
import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router';
import { absMoney, formatMoney, signOf } from '../money';
import type { OfficialForm } from '../types';
import { buttonClass, Icon, Thing, type ThingName } from '../ui';
import { titleOf } from '../forms/OfficialForms';
import { SaveFile } from '../components/SaveFile';
import { pdfPath } from './api';
import './filing.css';
import { f } from './texts';
import type { FilingDocument, Route } from './types';

export const filingLink = (id: number, step = '') => `/fall/${id}/abgeben${step && `?schritt=${step}`}`;

/** "850,00 € zurück" or "120,00 € nachzahlen". */
export function outcome(balance: string): string {
  const amount = formatMoney(absMoney(balance));
  const sign = signOf(balance);
  return sign < 0 ? f.compare.refund(amount) : sign > 0 ? f.compare.payment(amount) : amount;
}

/** Keeps the section sign on the line of its number. */
export const law = (citation: string) => citation.replaceAll('§ ', '§\u00a0').replaceAll('Abs. ', 'Abs.\u00a0');

/** One screen: what to do, one thing at a time. The heading takes the focus when the screen changes. */
export function Screen({ title, count, thing, children }: { title: string; count?: string; thing?: ThingName; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    window.scrollTo?.(0, 0);
  }, [title]);
  return (
    <div className="page filing" data-tab="about">
      <header className="filing-head">
        <div>
          {count && <p className="meta">{count}</p>}
          <h1 className="question" tabIndex={-1} ref={heading}>
            {title}
          </h1>
        </div>
        {thing && <Thing name={thing} />}
      </header>
      {children}
    </div>
  );
}

export function Next({ back, children }: { back: string; children: ReactNode }) {
  return (
    <div className="filing-next">
      {children}
      <Link to={back} className={buttonClass('quiet')}>
        <Icon name="back" />
        {f.back}
      </Link>
    </div>
  );
}

/** A link that leaves the app, always to an official page. */
export function Official({ href, primary = false, children }: { href: string; primary?: boolean; children: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className={buttonClass(primary ? 'primary' : 'secondary')}>
      {children}
    </a>
  );
}

export function PdfLink({ id, route }: { id: number; route: Route }) {
  return (
    <SaveFile path={pdfPath(id, route)} className="card filing-pdf">
      <Icon name="download" size={20} />
      <span>
        <strong>{f.pdf}</strong>
        <span className="meta">{f.pdfText}</span>
      </span>
    </SaveFile>
  );
}

export function FormNames({ title, forms }: { title: string; forms: OfficialForm[] }) {
  if (forms.length === 0) return null;
  return (
    <section>
      <h2>{title}</h2>
      <ul className="card filing-names">
        {forms.map((form) => (
          <li key={form.id}>
            <Icon name="form" size={20} />
            {titleOf(form)}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What the tax office may ask for later; folded, because nothing has to be done with it now. */
export function KeepReady({ items }: { items: FilingDocument[] }) {
  const kept = items.filter((item) => item.action === 'keep');
  if (kept.length === 0) return null;
  return (
    <details className="filing-more">
      <summary>{f.send.keep}</summary>
      <Documents text={f.send.keepText} items={kept} />
    </details>
  );
}

export function Documents({ title, text, items }: { title?: string; text: string; items: FilingDocument[] }) {
  if (items.length === 0) return null;
  return (
    <section>
      {title && <h2>{title}</h2>}
      <p className="muted">{text}</p>
      <ul className="card filing-names">
        {items.map((item) => (
          <li key={item.id}>
            <span>
              <strong>{item.label}</strong>
              <span className="meta">
                {item.when && `${item.when} `}
                <a href={item.source} target="_blank" rel="noreferrer">
                  {law(item.citation)}
                </a>
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
