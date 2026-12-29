import type { LoadedCase } from '../useCase';

/** How far the flow is, in percent of its steps; the summary is the end. */
export function progressOf(loaded: LoadedCase, current: string | null): { step: number; total: number; percent: number } {
  const total = loaded.steps.length - 1;
  const at = loaded.steps.findIndex((s) => s.id === current);
  const step = Math.min(at < 0 ? 0 : at, total);
  return { step: Math.min(step + 1, total), total, percent: total > 0 ? Math.round((step / total) * 100) : 0 };
}
