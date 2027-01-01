/** The way to the tax office, see docs/app/e5d-filing.md. Amounts are exact strings. */

export type Route = 'online' | 'paper';

export interface FilingDocument {
  id: string;
  action: 'send' | 'keep';
  label: string;
  when: string | null;
  citation: string;
  source: string;
}

export type Figure = 'taxable_income' | 'assessed_income_tax' | 'solidarity_surcharge' | 'church_tax' | 'balance';

export interface NoticeRow {
  figure: Figure;
  ours: string;
  notice: string;
  /** Notice minus ours. */
  delta: string;
  /** Less than one euro apart. */
  same: boolean;
  citation: string | null;
}

export interface NoticeInput {
  dated: string;
  figures: Partial<Record<Figure, string>>;
}

export interface Notice extends NoticeInput {
  rows: NoticeRow[];
  deadline: { announced: string; announced_citation: string; objection: string; objection_citation: string } | null;
}

export interface SentStep {
  label: string;
  entity: string | null;
  block: 'income' | 'tax' | 'balance';
  op: 'add' | 'subtract' | 'equals';
  amount: string;
}

export interface Submission {
  sent_on: string;
  route: Route;
  figures: Record<Figure, string>;
  steps: SentStep[];
  reopened: boolean;
  notice: Notice | null;
}

/** One answer for every place that says who has to file (filing_duty.py). */
export interface Duty {
  state: 'must' | 'need_not' | 'unknown';
  /** The sections that oblige, as in the texts. */
  reasons: string[];
  /** Keys of the answers still needed to tell. */
  missing: string[];
  /** What the law leaves open, or `refused` for a case that is not calculated. */
  doubt: 'abroad' | 'separate' | 'no_wage_tax' | 'refused' | null;
}

export interface Filing {
  year: number;
  /** null while the result is not complete. */
  balance: string | null;
  forms_available: boolean;
  open_lines: number;
  paper_forms: string | null;
  /** null while it cannot be decided. */
  must_online: boolean | null;
  /** Whether the answers so far oblige to file. */
  duty: Duty;
  deadline: { mandatory: string; mandatory_citation: string; voluntary: string; voluntary_citation: string } | null;
  documents: FilingDocument[];
  /** The values to look at once more; null while there is no result. */
  review?: Review | null;
  submission: Submission | null;
}

export interface Review {
  items: ReviewItem[];
  /** The year `previous` is from. */
  previous_year: number | null;
  /** So many values of an assistant or estimates are not among the items. */
  others: number;
}

/** One value to compare with the paper. */
export interface ReviewItem {
  key: string;
  value: string;
  origin: string;
  /** Where it was taken from, as long as it is unchanged. */
  via: 'certificate' | 'bank' | 'crypto' | 'trips' | null;
  /** A sum of several entries: it is corrected where they stand. */
  sum: boolean;
  /** Why it looks unusual. */
  reasons: Reason[];
  previous: string | null;
}

export type Reason =
  | { code: 'wage_and_tax' | 'above_tax' | 'contribution' | 'one_way' | 'digit' | 'last_year' }
  | { code: 'days'; workdays: number }
  | { code: 'days_sum'; workdays: number; total: string }
  | { code: 'twice'; other: string };
