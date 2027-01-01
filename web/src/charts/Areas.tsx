/** How many areas are finished: one piece for each, in its colour once it is done. */
import type { CSSProperties } from 'react';
import './charts.css';
import type { Area } from './model';
import { ch } from './texts';

export function Areas({ areas, fresh }: { areas: Area[]; fresh?: string }) {
  const done = areas.filter((a) => a.done).length;
  return (
    <div className="areas">
      <p>{ch.areas(done, areas.length)}</p>
      <span className="areas-line" aria-hidden="true">
        {areas.map((a, n) => (
          <span key={a.group} data-tab={a.group} className={a.group === fresh ? 'is-fresh' : undefined} data-done={a.done || undefined} style={{ '--n': n } as CSSProperties} />
        ))}
      </span>
    </div>
  );
}
