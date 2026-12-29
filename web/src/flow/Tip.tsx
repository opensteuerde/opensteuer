// One tip per step, said by Batzi. The law behind an amount stands in the calculation, not here.

import { Mascot } from '../components/Mascot';
import { t } from '../texts';
import type { Tip as TipText } from '../types';

export function Tip({ tip }: { tip: TipText }) {
  return (
    <aside className="tip" aria-label={t.step.tip}>
      <Mascot size={32} />
      <div>
        <p>{tip.text}</p>
      </div>
    </aside>
  );
}
