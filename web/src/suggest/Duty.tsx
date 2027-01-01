// What a calculation commits to: nothing. Beside a payment it says whether the return has to be filed at all.

import { useQuery } from '@tanstack/react-query';
import { fetchOverview } from '../dashboard/api';
import type { Overview } from '../dashboard/types';
import './suggest.css';
import { g } from './texts';

export function DutyNote({ duty }: { duty: Overview['duty'] }) {
  const { state, reasons } = duty;
  const [title, text] = { need_not: [g.duty.free, g.duty.freeText], must: [g.duty.must, g.duty.mustText], unknown: [g.duty.unknown, g.duty.unknownText] }[state];
  return (
    <section className="card sg-note" aria-labelledby="duty">
      <h2 id="duty">{title}</h2>
      <p>{text}</p>
      {state === 'need_not' && <p>{g.duty.freeBut}</p>}
      {state === 'must' && reasons.length > 0 && <p className="muted">{g.duty.because(reasons.join('; ').replaceAll('§ ', '§\u00a0'))}</p>}
    </section>
  );
}

/** Right after the last question; on the overview the card with the result says it (`DutyWhy`). */
export function DutyOf({ id }: { id: number }) {
  const duty = useQuery({ queryKey: ['overview', id], queryFn: () => fetchOverview(id), retry: false }).data?.duty;
  return duty ? <DutyNote duty={duty} /> : null;
}
