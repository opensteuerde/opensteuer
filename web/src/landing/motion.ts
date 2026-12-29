/** Scroll-driven motion of the landing page. Without a script or with reduced motion everything stands in its final state. */
import { type RefObject, useEffect, useRef, useState, useSyncExternalStore } from 'react';

const QUERY = '(prefers-reduced-motion: reduce)';
const media = () => (typeof window.matchMedia === 'function' ? window.matchMedia(QUERY) : null);

/** Whether things may move; false on the server, in tests without `matchMedia` and with reduced motion. */
export function useMotion(): boolean {
  return useSyncExternalStore(
    (changed) => {
      const list = media();
      list?.addEventListener('change', changed);
      return () => list?.removeEventListener('change', changed);
    },
    () => {
      const list = media();
      return list ? !list.matches : false;
    },
    () => false,
  );
}

export const clamp = (value: number) => Math.min(1, Math.max(0, value));

/** Progress of `value` between two points, 0 to 1. */
export const between = (value: number, from: number, to: number) => clamp((value - from) / (to - from));

/**
 * Follows an element through the window and writes the progress into its `--p`; `onProgress` gets the same number.
 * `pin`: 0 when a tall section reaches the top, 1 when its end is reached. `enter`: 0 at the lower edge, 1 near the middle.
 */
export function useProgress(ref: RefObject<HTMLElement | null>, kind: 'pin' | 'enter' | 'leave', active: boolean, onProgress?: (p: number) => void) {
  const callback = useRef(onProgress);
  callback.current = onProgress;
  useEffect(() => {
    const element = ref.current;
    if (!element || !active) return;
    let frame = 0;
    const measure = () => {
      frame = 0;
      const box = element.getBoundingClientRect();
      const height = window.innerHeight;
      if (box.bottom < -height || box.top > 2 * height) return;
      const p = kind === 'pin' ? clamp(-box.top / Math.max(1, box.height - height)) : kind === 'leave' ? clamp(-box.top / Math.max(1, box.height)) : clamp((height - box.top) / Math.min(height * 0.75, box.height + height * 0.25));
      element.style.setProperty('--p', p.toFixed(4));
      callback.current?.(p);
    };
    const request = () => {
      frame ||= requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener('scroll', request, { passive: true });
    window.addEventListener('resize', request);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', request);
      window.removeEventListener('resize', request);
      element.style.removeProperty('--p');
    };
  }, [ref, kind, active]);
}

/** Counts whole cents from the last value to the new one. The amount itself is never computed here. */
export function useCount(cents: number, active: boolean): number {
  const [shown, setShown] = useState(cents);
  const at = useRef(cents);
  useEffect(() => {
    if (!active) {
      at.current = cents;
      setShown(cents);
      return;
    }
    const from = at.current;
    const start = performance.now();
    let frame = 0;
    const step = (now: number) => {
      const t = clamp((now - start) / 600);
      at.current = t === 1 ? cents : Math.trunc(from + (cents - from) * (1 - (1 - t) ** 4));
      setShown(at.current);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [cents, active]);
  return shown;
}
