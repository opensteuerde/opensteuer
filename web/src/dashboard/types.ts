/** Read model of `GET /assessments/{id}/overview`; every amount is a string from the engine. */

import type { Duty } from '../filing/types';

export type Sign = 'add' | 'subtract';

/** One thing an amount was computed from: another amount (`ref`) or an answer (`key`). */
export interface Part {
  label: string;
  entity: string | null;
  kind: 'money' | 'number' | 'yes_no';
  value: string;
  /** Only set where the signed parts add up to the amount exactly. */
  op: Sign | null;
  ref?: string | null;
  key?: string;
  /** Where the person finds the value, and where it belongs in the tax return. */
  where?: string;
  form?: string;
}

/** A value from the law, with the place it was read from. */
export interface Rule {
  label: string;
  value: string;
  unit: string;
  citation: string;
  source: string;
}

export interface Origin {
  node: string;
  entity: string | null;
  label: string;
  explanation: string | null;
  citation: string;
  value: string;
  parts: Part[];
  rules: Rule[];
}

export type Origins = Record<string, Origin>;

export interface Step {
  node: string | null;
  entity: string | null;
  label: string;
  block: 'income' | 'tax' | 'balance';
  op: Sign | 'equals';
  amount: string;
  /** Id in `origins`, null for rounding and for totals that exist only here. */
  origin: string | null;
}

export interface Figure {
  node: string;
  label: string;
  amount: string;
}

export interface Deduction {
  node: string;
  entity: string | null;
  label: string;
  amount: string;
  effect: 'income' | 'tax';
  origin: string | null;
}

export interface Deadline {
  mandatory: string;
  mandatory_citation: string;
  voluntary: string;
  voluntary_citation: string;
}

export interface Settlement {
  tax: string;
  paid: string;
  balance: string;
}

export interface Overview {
  year: number;
  steps: Step[];
  settlement: Settlement | null;
  sections: Record<string, Figure[]>;
  deductions: Deduction[];
  origins: Origins;
  /** Whether the answers so far oblige to file, with the sections that say so. */
  duty: Duty;
  deadline: Deadline | null;
}
