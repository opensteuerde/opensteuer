import { Link } from 'react-router';
import { useAdvice } from '../hooks';
import type { Case, Step } from '../plan';
import { buttonClass, GROUP_THINGS, Thing, TOPIC_THINGS } from '../ui';
import { fitting, isHidden, type Fitting } from './advice';
import './savings.css';
import { s } from './texts';

export const savingsLink = (id: number) => `/fall/${id}/sparen`;

/** The picture of what a tip is about, or of its area. */
export const TipPicture = ({ tip }: { tip: Fitting }) => <Thing name={TOPIC_THINGS[tip.advice.topic ?? ''] ?? GROUP_THINGS[tip.group] ?? 'coins'} />;

/** The tips of this return that are not put away; empty until the list is there. */
function useOpenTips(c: Case, steps: Step[]): Fitting[] {
  const list = useAdvice(c.assessment.year).data;
  return list ? fitting(c, steps, list).filter((tip) => tip.to !== null && !isHidden(c, tip)) : [];
}

/** With the result: only that there are tips left, because the page with them came right before. */
export function SavingsNote({ c, steps }: { c: Case; steps: Step[] }) {
  const tips = useOpenTips(c, steps);
  if (tips.length === 0) return null;
  return (
    <section className="card after" aria-labelledby="savings">
      <div>
        <h2 id="savings">{s.title}</h2>
        <p>{s.teaser.count(tips.length)}</p>
      </div>
      <Link to={savingsLink(c.assessment.id)} className={buttonClass('secondary')}>
        {s.teaser.look}
      </Link>
    </section>
  );
}
