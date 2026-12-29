import { useEffect, useRef, useState } from 'react';
import { fromCents, signOf, toCents } from '../money';

const MS = 600;
export const REVEAL_MS = 1400;

/** Whether movement is unwanted, or nothing can say so. */
export const isStill = () => typeof window.matchMedia !== 'function' || window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** The amount on its way from the last one to the new one; with `reveal` the first one starts at zero. Text for assistive technology keeps the real amount. */
export function useCountUp(total: string | null, reveal = false): string | null {
  const [shown, setShown] = useState(reveal && total !== null && !isStill() ? '0.00' : total);
  const last = useRef(reveal ? null : total);
  const opening = useRef(reveal);
  useEffect(() => {
    const first = opening.current && total !== null;
    const from = first ? '0.00' : last.current;
    last.current = total;
    if (isStill() || from === null || total === null || from === total || (!first && signOf(from) !== signOf(total))) return setShown(total);
    const start = performance.now();
    const [a, b] = [toCents(from), toCents(total)];
    let frame = requestAnimationFrame(function step(now) {
      const part = Math.min(1, Math.max(0, (now - start) / (first ? REVEAL_MS : MS)));
      const eased = BigInt(Math.round((1 - (1 - part) ** 3) * 10_000));
      setShown(part === 1 ? total : fromCents(a + ((b - a) * eased) / 10_000n));
      if (part === 1) opening.current = false;
      else frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [total]);
  return shown;
}
