import { useQuery } from '@tanstack/react-query';
import { call } from '../api';

export type FigureName = 'steps' | 'hundred' | 'flat';

export interface Term {
  id: string;
  term: string;
  plain: string;
  /** Other words it is found by. */
  also: string;
  /** Words that are underlined in a text. */
  words: string[];
  what: string;
  example: string;
  you: string;
  law: string;
  nodes: string[];
  asks: string[];
  figure: FigureName | null;
}

export interface StepsCase {
  wages: string;
  work_expenses: string;
  special_expenses: string;
  taxable_income: string;
  tariff_tax: string;
}

export interface Figures {
  steps: { basic: string; cases: StepsCase[] };
  hundred: { income: string; back: string; rest: string }[];
  flat: { amount: string; points: { spent: string; extra: string; missing: string }[] };
}

export interface Explanations {
  year: number;
  terms: Term[];
  figures: Figures;
}

/** The explanations with the amounts of one year; they only change with the tax rules. */
export function useExplanations(year: number | undefined) {
  return useQuery({
    queryKey: ['explanations', year],
    queryFn: () => call<Explanations>(`/explanations/${year}`),
    enabled: year !== undefined,
    staleTime: Infinity,
    retry: false,
  });
}
