import { Link } from 'react-router';
import { useAdvice } from '../hooks';
import type { Case, Step } from '../plan';
import { buttonClass, GROUP_THINGS, Icon, Thing, TOPIC_THINGS } from '../ui';
import { fitting, isHidden, type Fitting } from './advice';
import './savings.css';
import { take } from './taken';
import { s } from './texts';

export const savingsLink = (id: number) => `/fall/${id}/sparen`;

/** The picture of what a tip is about, or of its area. */
export const TipPicture = ({ tip }: { tip: Fitting }) => <Thing name={TOPIC_THINGS[tip.advice.topic ?? ''] ?? GROUP_THINGS[tip.group] ?? 'coins'} />;

/** The tips of this return that are not put away; empty until the list is there. */
function useOpenTips(c: Case, steps: Step[]): Fitting[] {
  const list = useAdvice(c.assessment.year).data;
  return list ? fitting(c, steps, list).filter((tip) => tip.to !== null && !isHidden(c, tip)) : [];
}

/** On the overview: the three best tips, and the way to all of them. */
export function SavingsTeaser({ c, steps }: { c: Case; steps: Step[] }) {
  const { id } = c.assessment;
  const tips = useOpenTips(c, steps);
  // Two tips of one area say the same thing twice at this size.
  const shown = tips.filter((tip, i) => tips.findIndex((other) => other.group === tip.group) === i).slice(0, 3);
  const before = c.result?.balance?.total;
  if (shown.length === 0) return null;
  return (
    <section className="sv-teaser" aria-labelledby="savings">
      <h2 id="savings">{s.teaser.title}</h2>
      <ul className="card sv-list">
        {shown.map((tip) => (
          <li key={tip.key} data-tab={tip.group}>
            <Link to={tip.to ?? ''} className="sv-link" onClick={() => before && take(id, { key: tip.key, title: tip.advice.title, before })}>
              <TipPicture tip={tip} />
              <span className="sv-words">
                <strong>
                  {tip.advice.title}
                  {tip.about && `, ${tip.about}`}
                </strong>
                <span>{tip.advice.text}</span>
              </span>
              <Icon name="next" size={20} />
            </Link>
          </li>
        ))}
      </ul>
      <Link to={savingsLink(id)} className={buttonClass('secondary')}>
        {s.teaser.all}
      </Link>
    </section>
  );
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
