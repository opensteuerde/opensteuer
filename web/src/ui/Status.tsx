import type { ReactNode } from 'react';
import { Icon } from './Icon';

export type Tone = 'neutral' | 'done' | 'missing' | 'error';

/** A short state next to the thing it describes. Colour is never the only carrier of the meaning. */
export function Status({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`ui-status ui-status--${tone}`}>
      {tone === 'done' && <Icon name="check" />}
      {(tone === 'missing' || tone === 'error') && <Icon name="alert" />}
      {children}
    </span>
  );
}
