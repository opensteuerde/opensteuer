/** Geometry and order of the charts. Money stays a string; numbers are used for the length of bars only. */
import type { Station } from '../shell/Stations';
import { fromCents, signOf, toCents } from '../money';

/** A part of the scale, both in percent of the track. */
export interface Span {
  start: number;
  width: number;
}

const span = (from: bigint, to: bigint, low: bigint, range: bigint): Span => ({
  start: (Number(from - low) / Number(range)) * 100,
  width: (Number(to - from) / Number(range)) * 100,
});

export interface BalanceBars {
  refund: boolean;
  amount: string;
  paid: Span;
  tax: Span;
  difference: Span;
}

/** What was paid against what is owed. Null where a picture would be wrong: nothing between them, or an amount below zero. */
export function balanceBars(tax: string, paid: string): BalanceBars | null {
  const [owed, gone] = [toCents(tax), toCents(paid)];
  if (owed < 0n || gone < 0n || owed === gone) return null;
  const refund = gone > owed;
  const [low, high] = refund ? [owed, gone] : [gone, owed];
  return { refund, amount: fromCents(high - low), paid: span(0n, gone, 0n, high), tax: span(0n, owed, 0n, high), difference: span(low, high, 0n, high) };
}

/** Parts of a total one after the other: each starts where the last one ended. */
export function steps(amounts: string[]): Span[] {
  const cents = amounts.map(toCents);
  const total = cents.reduce((sum, c) => sum + c, 0n);
  let at = 0n;
  return cents.map((c) => {
    const from = at;
    at += c;
    return total > 0n ? span(from, at, 0n, total) : { start: 0, width: 0 };
  });
}

/** Refunds to the right of a shared zero, payments to the left. `zero` is the place of that line. */
export function yearBars(totals: (string | undefined)[]): { zero: number; bars: (Span | null)[] } {
  const gains = totals.map((total) => (total === undefined ? null : -toCents(total)));
  const known = gains.filter((g): g is bigint => g !== null);
  const low = known.reduce((a, b) => (b < a ? b : a), 0n);
  const high = known.reduce((a, b) => (b > a ? b : a), 0n);
  const range = high - low;
  if (range === 0n) return { zero: 0, bars: gains.map((g) => (g === null ? null : { start: 0, width: 0 })) };
  return { zero: (Number(-low) / Number(range)) * 100, bars: gains.map((g) => (g === null ? null : g < 0n ? span(g, 0n, low, range) : span(0n, g, low, range))) };
}

/** How the later year differs for the person: positive means more money for them. */
export function yearChange(before: string, after: string): { sign: -1 | 0 | 1; amount: string } {
  const gain = fromCents(toCents(before) - toCents(after));
  return { sign: signOf(gain), amount: gain.replace('-', '') };
}

export interface Area {
  group: string;
  done: boolean;
}

/** Every area once, also for a couple, and done only when both are. */
export function areasOf(sections: { group: string; state: Station['state'] }[]): Area[] {
  return [...new Set(sections.map((s) => s.group))].map((group) => ({ group, done: sections.every((s) => s.group !== group || s.state === 'done') }));
}
