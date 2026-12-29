// The blocks of an answer, as pakete/app/src/opensteuer_app/assist/blocks.py builds them. Amounts are canonical
// decimal strings; a balance below zero is a refund.

export interface ResultBlock {
  kind: 'result';
  year: number;
  balance: string;
  tax: string;
  paid: string;
  deductions: { label: string; amount: string }[];
}

export interface BreakdownBlock {
  kind: 'breakdown';
  label: string;
  amount: string;
  /** What comes back or has to be paid; below zero it is a refund. */
  balance: boolean;
  /** `op` is null where a part counts for the amount without adding up to it, `amount` where it is no money. */
  parts: { label: string; op: 'add' | 'subtract' | null; amount: string | null; text: string }[];
  /** A part is left out because the person did not release it. */
  hidden: boolean;
  explanation: string | null;
  rules: { label: string; text: string; citation: string }[];
  citation: string | null;
}

export interface CompareBlock {
  kind: 'compare';
  now: string | null;
  then: string;
  /** Positive: better for the person. */
  difference: string | null;
  changes: { key: string; value: string | boolean; question: string; shown: string }[];
  /** Why nothing changes, if the engine knows it. */
  reason?: string | null;
}

export interface TryBlock {
  kind: 'try';
  key: string;
  question: string;
  type: 'amount' | 'number';
  unit: string;
  whole: boolean;
  min: string | null;
  max: string | null;
  /** End and step of the slider. */
  end: string;
  step: string;
  /** The stored answer. */
  value: string | null;
  start: string;
  now: string;
}

export interface QuestionsBlock {
  kind: 'questions';
  keys: string[];
}

export interface Day {
  date: string;
  /** Until that day; negative once it is over. */
  days: number;
  citation: string;
}

export interface DeadlineBlock {
  kind: 'deadline';
  year: number;
  /** Null while it is not known. */
  must: boolean | null;
  last: Day;
  voluntary?: Day;
}

export interface FollowupsBlock {
  kind: 'followups';
  questions: string[];
}

export type Block = ResultBlock | BreakdownBlock | CompareBlock | TryBlock | QuestionsBlock | DeadlineBlock | FollowupsBlock;

const WITH_CASE = ['result', 'breakdown', 'compare', 'try', 'questions'];

/** What this page can draw. A newer server may send more kinds; they are left out. */
export const canShow = (block: Block, caseId: number | null): boolean => (caseId !== null && WITH_CASE.includes(block.kind)) || block.kind === 'deadline' || block.kind === 'followups';
