// What is suggested to a person from the answers given so far, and why. The tips come from ../savings; here is
// what makes one of them likely, and which limits are almost reached. Pure: no server, no React.
// The rules are described in docs/app/e5a-saving-tips.md.

import { formatMoney, signOf, toCents } from '../money';
import { stepPath } from '../flow/names';
import { HOUSEHOLD, type Case, type Step } from '../plan';
import { answerKeys, applies, byWorth, fitting, isHidden, type Fitting } from '../savings/advice';
import type { Advice, EarlierYear, Saving } from '../types';
import { g } from './texts';

/** "1230.00" -> "1.230 €": what is estimated has no cents. Missing amounts are rounded up, never too low. */
export const euro = (amount: string) => formatMoney(amount).replace(',00', '');
export const missing = (amount: string) => euro(`${(toCents(amount) + 99n) / 100n}.00`);

/** A limit that is almost reached, or a choice that is better: known from calculations, not from one answer. */
export interface Near {
  /** As for tips: kept in `interview.advice_hidden` once it is put away. */
  key: string;
  kind: 'burden' | 'work' | 'capital';
  title: string;
  text: string;
  /** Question to answer; without one the page with the tips says more. */
  question: string | null;
}

export const ILLNESS = 'hh.illness_costs';
/** From the percentage of income tax of the bank on; the surcharges only make the difference bigger. */
const BANK_RATE = 25_00n;

const hidden = (c: Case, key: string) => c.assessment.interview.advice_hidden?.includes(key) ?? false;
/** At least half of the way: less is no news, and looking for receipts would hardly help. */
const close = (actual: string, limit: string, gap: string) => signOf(gap) > 0 && toCents(actual) * 2n >= toCents(limit);

/** The better choice first, because it is certain, then the limits with the least missing. Put away ones are
 *  left out. */
export function near(c: Case, steps: Step[], saving: Saving | undefined): Near[] {
  if (!saving) return [];
  const found: (Near & { gap: string })[] = [];
  const { capital, burden } = saving;
  if (capital && !capital.claimed && signOf(capital.saves) > 0) {
    found.push({ key: 'capital@hh', kind: 'capital', title: g.capital.title, text: g.capital.text(euro(capital.saves)), question: null, gap: '0.00' });
  }
  // Somebody who pays no tax gets nothing back from more costs.
  if (burden && signOf(burden.saves ?? '0') > 0 && close(burden.costs, burden.share, burden.gap)) {
    const asked = steps.some((s) => s.kind === 'fields' && s.questions.some((q) => q.key === ILLNESS));
    found.push({ key: 'near_burden@hh', kind: 'burden', title: g.burden.near(missing(burden.gap)), text: g.burden.nearText, question: asked ? ILLNESS : null, gap: burden.gap });
  }
  for (const [person, costs] of Object.entries(saving.work)) {
    if (signOf(costs.saves ?? '0') > 0 && close(costs.actual, costs.lump_sum, costs.gap)) {
      found.push({ key: `near_work@${person}`, kind: 'work', title: g.work.near(missing(costs.gap)), text: g.work.nearText, question: null, gap: costs.gap });
    }
  }
  return found.filter((item) => !hidden(c, item.key)).sort((a, b) => Number(toCents(a.gap) - toCents(b.gap)));
}

/** Why the tip probably concerns somebody: from calculations if there are any, else from an answer. */
export function why(c: Case, tip: Fitting, saving?: Saving): string | null {
  return fromAmounts(c, tip, saving) ?? fromAnswers(c, tip)?.text ?? null;
}

function fromAmounts(c: Case, { advice }: Fitting, saving: Saving | undefined): string | null {
  if (!saving) return null;
  const { burden, rate, work } = saving;
  if (advice.id === 'bundle_health' && burden && signOf(burden.gap) > 0) return g.computed.burdenLastYear(c.assessment.year, missing(burden.gap));
  if (advice.id === 'monthly_allowance' && Object.values(work).some((costs) => signOf(costs.gap) === 0)) return g.computed.workOver;
  if (advice.id === 'bank_tax' && rate !== null && toCents(rate) < BANK_RATE) return g.computed.lowRate;
  return null;
}

/** The first reason that holds; `own`: it says more than that the tip fits at all. */
function fromAnswers(c: Case, { advice, owner }: Fitting): { text: string; own: boolean } | null {
  const reason = advice.reasons.find((one) => applies(c, one, owner));
  if (!reason) return null;
  const [first] = reason.when;
  const answer = first && answerKeys(c, first, owner).filter((key) => applies(c, { with: [], without: [], when: [first] }, owner) && c.values[key] !== undefined).map((key) => String(c.values[key]))[0];
  return { text: reason.text.replace('{answer}', answer ?? ''), own: reason.when.length > 0 || reason.with.length > 0 };
}

/** Tips with a reason go one place up; those that bring nothing at the moment stay last. */
export function ranked(c: Case, tips: Fitting[], saving: Saving | undefined): Fitting[] {
  const sorted = byWorth(tips, saving ?? null);
  const nothing = ({ key }: Fitting) => signOf(saving?.worth[key]?.saves ?? '1') === 0;
  const place = new Map(sorted.map((tip, i) => [tip, i - (why(c, tip, saving) !== null && !nothing(tip) ? sorted.length / 3 : 0)]));
  return [...sorted].sort((a, b) => (place.get(a) as number) - (place.get(b) as number));
}

/** Tips that lower an income on which there is no tax say nothing useful. */
const useless = (advice: Advice, saving: Saving | undefined) => saving?.rate != null && signOf(saving.rate) === 0 && advice.effect !== null && advice.effect !== 'tax';

/** The one suggestion for the overview: a limit almost reached, else the best tip that is left. */
export function best(c: Case, steps: Step[], list: Advice[], saving: Saving | undefined): { near: Near } | { tip: Fitting; why: string | null } | null {
  const [limit] = near(c, steps, saving);
  if (limit) return { near: limit };
  const open = fitting(c, steps, list).filter((tip) => tip.to !== null && !isHidden(c, tip) && !useless(tip.advice, saving));
  const [tip] = ranked(c, open, saving);
  return tip ? { tip, why: why(c, tip, saving) } : null;
}

/** The suggestion for a step of the questions: a tile not chosen yet or a question still open, with a reason
 *  from answers given before. Where the tip only repeats what the step is about, there is none. */
export function atStep(c: Case, steps: Step[], step: Step, list: Advice[]): { tip: Fitting; text: string } | null {
  if (step.kind !== 'group' && step.kind !== 'fields') return null;
  const { id } = c.assessment;
  const here = (tip: Fitting) =>
    step.kind === 'group'
      ? tip.to === `${stepPath(id, step)}&add=${tip.advice.topic}`
      : step.questions.some((q) => tip.to === `/fall/${id}/los?frage=${encodeURIComponent(q.key)}`);
  for (const tip of fitting(c, steps, list)) {
    if (tip.to === null || isHidden(c, tip) || !here(tip)) continue;
    const reason = fromAnswers(c, tip);
    if (!reason?.own) continue;
    const tile = c.catalogue.topics.find((topic) => topic.id === tip.advice.topic)?.label;
    return { tip, text: step.kind === 'group' && tile ? g.atTile(reason.text, tile) : g.atQuestion(reason.text, tip.advice.title) };
  }
  return null;
}

/** Whether the step asks for costs of illness or of work, where a limit almost reached is worth saying. */
export function limitAt(step: Step): { kind: 'burden' | 'work'; owner: string } | null {
  if (step.kind !== 'fields') return null;
  if (step.questions.some((q) => q.key === ILLNESS)) return { kind: 'burden', owner: HOUSEHOLD };
  return step.questions.some((q) => q.topic === 'work_costs') ? { kind: 'work', owner: step.owner } : null;
}

/** Years that can still be filed voluntarily and are not filed as far as we know. */
export const openYears = (years: EarlierYear[]) => years.filter((y) => !y.voluntary_over && y.filed !== true);

/** "2023, 2024 und 2025" */
export function listed(years: number[]): string {
  const sorted = [...years].sort((a, b) => a - b).map(String);
  return sorted.length < 2 ? sorted.join('') : `${sorted.slice(0, -1).join(', ')} und ${sorted.at(-1)}`;
}
