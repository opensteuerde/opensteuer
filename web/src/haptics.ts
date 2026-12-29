// What a tap feels like. In the app the device answers (native/App/Features/Haptics.swift), on other phones a short
// vibration, where the browser has one.

import { inApp, native } from './browser/native';

/**
 * `tap`: go on; `select`: chosen or taken back; `done`: something is finished; `wrong`: something is missing;
 * `gain`: an answer brought money; `tick`: one line of the receipt; `finale`: the result.
 */
export type Feel = 'tap' | 'select' | 'done' | 'wrong' | 'gain' | 'tick' | 'finale';

const BUZZ: Record<Feel, number | number[]> = { tap: 8, select: 6, done: [10, 60, 16], wrong: [18, 50, 18], gain: [8, 40, 22], tick: 5, finale: [14, 70, 14, 70, 40] };

export function feel(what: Feel): void {
  if (inApp) {
    // A Mac has nothing to answer with; that is no fault.
    void native.ask('haptics', new TextEncoder().encode(what)).catch(() => undefined);
    return;
  }
  if (typeof window.matchMedia !== 'function' || !window.matchMedia('(pointer: coarse)').matches) return;
  navigator.vibrate?.(BUZZ[what]);
}

const SELECT = '[aria-pressed], summary, input[type="checkbox"], input[type="radio"], .help-toggle';
const TAP = '.ui-button--primary, .nav-item, .answered, .back';

/** One listener for the whole page, so that every button of a kind feels the same. Returns how to stop it. */
export function feelTaps(root: Document = document): () => void {
  const onClick = (event: MouseEvent) => {
    // Only what a person did, not a click by script.
    if (!event.isTrusted || !(event.target instanceof Element)) return;
    const hit = event.target.closest(`${SELECT}, ${TAP}`);
    if (hit) feel(hit.matches(SELECT) ? 'select' : 'tap');
  };
  // Safari shows `:active` only where somebody listens for touches.
  const onTouch = () => undefined;
  root.addEventListener('click', onClick, { passive: true });
  root.addEventListener('touchstart', onTouch, { passive: true });
  return () => {
    root.removeEventListener('click', onClick);
    root.removeEventListener('touchstart', onTouch);
  };
}
