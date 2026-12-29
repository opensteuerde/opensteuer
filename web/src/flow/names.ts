import type { Step } from '../plan';
import { t } from '../texts';

/** What a button calls the step it leads to. */
export function stepName(step: Step): string {
  if (step.kind === 'summary') return t.step.toResult;
  if (step.kind === 'check') return t.nav.check;
  if (step.kind === 'group') return t.groupNames[step.group] as string;
  return step.short;
}

/** The line below a question that says which employer, business or child it is about. The mere kind of a source without a
 *  name tells nothing apart and is left out; an employer has a word in front of the name, unlike the own business. */
export function aboutLine(about: string | null, kind: string | null | undefined): string | null {
  const plain = t.sourceKinds[kind ?? ''];
  if (!about || about === plain) return null;
  if (plain && about.startsWith(`${plain}, `)) return about.slice(plain.length + 2);
  return kind === 'employment' ? t.step.atEmployer(about) : about;
}

export const stepPath = (id: number, step: Step | string) => `/fall/${id}/los?s=${encodeURIComponent(typeof step === 'string' ? step : step.id)}`;
