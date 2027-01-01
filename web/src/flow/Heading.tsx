import type { ReactNode } from 'react';
import { Picture, Thing, type ThingName } from '../ui';
import { SpeakButton } from '../voice/mode';

interface Props {
  title: string;
  about?: string | null;
  intro?: string | null;
  /** The area of life the step belongs to; it gives the panel its colour and picture. */
  group?: string;
  /** What this step asks about, in place of the picture of the whole area. */
  thing?: ThingName;
  /** The first step of an area: on a phone only this one shows the picture. */
  opening?: boolean;
  tip?: ReactNode;
  /** Something to answer is on the page, so it can be said as well. */
  asks?: boolean;
}

/** The question of a step and the help beside it; the question receives the focus when the step changes. */
export function Heading({ title, about, intro, group, thing, opening = false, tip, asks = true }: Props) {
  return (
    <div className="step-side">
      <header className={`step-head${opening ? ' step-head--opening' : ''}`}>
        <h1 className="question" tabIndex={-1} key={title}>
          {title}
        </h1>
        {about && <p className="step-about">{about}</p>}
        {intro && <p className="step-intro">{intro}</p>}
        {asks && <SpeakButton />}
        {thing ? (
          <div className="picture picture--thing">
            <Thing name={thing} />
          </div>
        ) : (
          group && <Picture group={group} />
        )}
      </header>
      {tip}
    </div>
  );
}
