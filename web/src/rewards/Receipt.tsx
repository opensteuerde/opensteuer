// What the answers brought, like a receipt: one line for each area, and the lines add up. Every amount is a
// difference of two results of the kernel (docs/app/e8-rewards.md).

import { useEffect, type CSSProperties } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api';
import { isStill } from '../components/useCountUp';
import { feel } from '../haptics';
import { formatMoney, signOf } from '../money';
import type { Case } from '../plan';
import { t } from '../texts';
import { GROUP_THINGS, Thing } from '../ui';
import './rewards.css';
import { w } from './texts';

const LINE_MS = 260;

export function Receipt({ id, c, balance, reveal = false }: { id: number; c: Case; balance: string; reveal?: boolean }) {
  // The balance is part of the key: another result has another receipt.
  const { data } = useQuery({ queryKey: ['earned', id, balance], queryFn: () => api.earned(id), retry: false, staleTime: Infinity });
  const parts = data?.parts ?? [];
  const lines = parts.length;
  useEffect(() => {
    if (!reveal || lines === 0 || isStill()) return;
    const timers = Array.from({ length: lines }, (_, n) => setTimeout(() => feel('tick'), n * LINE_MS));
    return () => timers.forEach(clearTimeout);
  }, [reveal, lines]);
  if (!data?.total || signOf(data.total) <= 0) return null;
  const labels = new Map(c.catalogue.topics.map((topic) => [topic.id, topic.label]));
  return (
    <section className={`card receipt${reveal ? ' receipt--new' : ''}`} aria-labelledby="receipt" style={{ '--line-ms': `${LINE_MS}ms` } as CSSProperties}>
      <h2 id="receipt">{w.title}</h2>
      <ul>
        {parts.map((part, n) => (
          <li key={part.group} data-tab={part.group} style={{ '--n': n } as CSSProperties}>
            <Thing name={GROUP_THINGS[part.group] ?? 'receipts'} />
            <span>
              <strong>{t.groupNames[part.group]}</strong>
              <span>{part.topics.map((topic) => labels.get(topic) ?? '').join(', ')}</span>
            </span>
            <span className="number">+ {formatMoney(part.amount)}</span>
          </li>
        ))}
      </ul>
      <p className="receipt-total" style={{ '--n': lines } as CSSProperties}>
        <strong>{w.total}</strong>
        <span className="marked number">{formatMoney(data.total)}</span>
      </p>
      <p className="receipt-note">{w.note}</p>
    </section>
  );
}
