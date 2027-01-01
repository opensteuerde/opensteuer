/** What was paid in advance against the tax of the year; the difference is the result. */
import { useId, type CSSProperties } from 'react';
import { formatMoney } from '../money';
import './charts.css';
import { balanceBars, type Span } from './model';
import { ch } from './texts';
import { useSeen } from './useSeen';

export const place = ({ start, width }: Span) => ({ '--start': `${start}%`, '--width': `${width}%` }) as CSSProperties;

export function Balance({ tax, paid, reveal = false }: { tax: string; paid: string; reveal?: boolean }) {
  const id = useId();
  const { ref, seen } = useSeen<HTMLElement>();
  const bars = balanceBars(tax, paid);
  if (!bars) return null;
  const lines = [
    { kind: 'paid', name: ch.paid, amount: paid, span: bars.paid },
    { kind: 'tax', name: ch.tax, amount: tax, span: bars.tax },
    { kind: bars.refund ? 'refund' : 'payment', name: bars.refund ? ch.refund : ch.payment, amount: bars.amount, span: bars.difference },
  ];
  return (
    <section ref={ref} className={`card chart${reveal ? ' chart--new' : ''}${seen ? ' is-seen' : ''}`} aria-labelledby={id}>
      <h2 id={id}>{bars.refund ? ch.refundTitle : ch.paymentTitle}</h2>
      <p className="chart-text">{bars.refund ? ch.refundText : ch.paymentText}</p>
      <ul>
        {lines.map((line, n) => (
          <li key={line.kind} style={{ '--n': n } as CSSProperties}>
            <span>{line.name}</span>{' '}
            <span className="number">{formatMoney(line.amount)}</span>
            <span className="chart-track" aria-hidden="true">
              <span className={`chart-bar chart-bar--${line.kind}`} style={place(line.span)} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
