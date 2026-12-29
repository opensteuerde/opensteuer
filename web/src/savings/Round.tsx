// The saving tips one at a time, before the result is shown for the first time: does it fit, yes or no. The page with the
// list has the same tips; this only makes going through them quick.

import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Button, buttonClass } from '../ui';
import type { Fitting } from './advice';
import { TipPicture } from './Teaser';
import { s } from './texts';

/** More of them would be a chore; the list has the rest. */
const MOST = 6;
const name = (id: number) => `opensteuer.round.${id}`;

/** How many tips the round still has; null once it is over or was left. It goes on after a tip was answered. */
export function roundLeft(id: number): number | null {
  try {
    const left = Number(sessionStorage.getItem(name(id)));
    return left > 0 ? left : null;
  } catch {
    return null;
  }
}

export function setRound(id: number, left: number): void {
  try {
    sessionStorage.setItem(name(id), String(Math.min(MOST, left)));
  } catch {
    // Without storage there is only the list.
  }
}

interface Props {
  tip: Fitting;
  left: number;
  worth: ReactNode;
  onTake: () => void;
  onAway: () => void;
  onList: () => void;
}

export function Round({ tip, left, worth, onTake, onAway, onList }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus({ preventScroll: true }), [tip.key]);
  return (
    <section className="sv-round" aria-labelledby="round-tip">
      <p className="sv-note">{s.round.left(left)}</p>
      <article key={tip.key} className="card sv-card" data-tab={tip.group}>
        <TipPicture tip={tip} />
        <div>
          <h2 id="round-tip" ref={heading} tabIndex={-1}>
            {tip.advice.title}
            {tip.about && `, ${tip.about}`}
          </h2>
          <p>{tip.advice.text}</p>
          {worth}
        </div>
        <div className="sv-choice">
          <Button variant="secondary" onClick={onAway}>
            {s.notMine}
          </Button>
          <Link to={tip.to ?? ''} className={buttonClass('primary')} onClick={onTake}>
            {s.round.take}
          </Link>
        </div>
      </article>
      <Button variant="link" onClick={onList}>
        {s.round.list}
      </Button>
    </section>
  );
}
