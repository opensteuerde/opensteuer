// Everything is answered: the drawings of all areas, each with its stamp. The first time a refund is shown they are
// stamped one after the other while the amount counts up.

import type { CSSProperties } from 'react';
import type { Area } from '../charts/model';
import { GROUP_THINGS, Icon, Thing } from '../ui';
import './rewards.css';
import { w } from './texts';

export function Stamps({ areas }: { areas: Area[] }) {
  return (
    <div className="stamps">
      <ul aria-hidden="true">
        {areas.map((area, n) => (
          <li key={area.group} data-tab={area.group} style={{ '--n': n } as CSSProperties}>
            <Thing name={GROUP_THINGS[area.group] ?? 'box'} />
            <Icon name="check" size={16} />
          </li>
        ))}
      </ul>
      <p>{w.allDone(areas.length)}</p>
    </div>
  );
}
