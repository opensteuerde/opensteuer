// The result counts up once: when it is there for the first time or has changed since it was last looked at.

import { useEffect, useState } from 'react';
import { isStill, REVEAL_MS } from '../components/useCountUp';
import { feel } from '../haptics';
import { signOf } from '../money';

const name = (id: number) => `opensteuer.result.${id}`;

function isNew(id: number, total: string): boolean {
  try {
    if (sessionStorage.getItem(name(id)) === total) return false;
    sessionStorage.setItem(name(id), total);
    return true;
  } catch {
    // Without storage it would run on every visit.
    return false;
  }
}

/** Whether this visit shows the refund for the first time. Owing taxes is nothing to celebrate. */
export function useReveal(id: number, total: string | null): boolean {
  const [reveal] = useState(() => total !== null && signOf(total) < 0 && isNew(id, total));
  useEffect(() => {
    if (!reveal) return;
    const timer = setTimeout(() => feel('finale'), isStill() ? 0 : REVEAL_MS);
    return () => clearTimeout(timer);
  }, [reveal]);
  return reveal;
}
