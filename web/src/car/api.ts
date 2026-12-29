import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { call, send } from '../api';
import type { FactValues } from '../conditions';
import type { Refusal } from '../types';

/** One period with the same amounts, see docs/engine/e4e-company-car.md. All amounts are for the whole period. */
export interface CarLine {
  first: number;
  last: number;
  private: string;
  commute: string;
  /** Null where the way to work stays as the employer worked it out. */
  trips: number | null;
  by_trips: string | null;
  paid: string;
  deducted: string;
  /** What the employer taxed, and what is left of it. */
  taxed: string;
  right: string;
}

export interface CarView {
  /** By how much the wage is lower; null while an answer is missing. */
  reduction: string | null;
  /** Tax saved; null while the return has no result yet. */
  saving: string | null;
  lines: CarLine[];
  refusal: Refusal | null;
  holidays: string[];
  rates: { month_percent: string; trip_percent: string; trips_per_month: string; max_trips: string };
}

/** The answers about the car of one employer by the last part of the key; null for one that was taken away. */
export function carAnswers(source: string, values: FactValues, stored: FactValues): Record<string, boolean | string | null> {
  const prefix = `src.${source}.`;
  const keys = new Set([...Object.keys(stored), ...Object.keys(values)].filter((key) => key.startsWith(`${prefix}company_car`)));
  return Object.fromEntries([...keys].sort().map((key) => [key.slice(prefix.length), values[key] ?? null]));
}

/** What the answers bring, a moment after the last tap. Nothing is stored. */
export function useCar(id: number, source: string, answers: Record<string, boolean | string | null>, enabled = true) {
  const wanted = JSON.stringify(answers);
  const [asked, setAsked] = useState(wanted);
  useEffect(() => {
    const timer = setTimeout(() => setAsked(wanted), 250);
    return () => clearTimeout(timer);
  }, [wanted]);
  const query = useQuery({
    queryKey: ['company-car', id, source, asked],
    queryFn: () => call<CarView>(`/assessments/${id}/company-car/${source}`, send('POST', { answers: JSON.parse(asked) as unknown })),
    enabled,
    placeholderData: keepPreviousData,
    gcTime: 0,
    refetchOnMount: 'always',
  });
  /** An amount on screen always belongs to the answers on screen. */
  return { view: query.data, settled: asked === wanted && !query.isFetching, failed: query.isError };
}
