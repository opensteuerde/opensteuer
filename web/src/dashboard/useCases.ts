/** All cases, and what the lists say about each of them. */
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { planSteps } from '../plan';
import type { Assessment } from '../types';
import { caseStatus } from '../useCase';
import { caseOf, caseState, type CaseState } from './model';

export const useCases = () =>
  useQuery({
    queryKey: ['cases'],
    queryFn: async () => {
      const households = await api.households();
      return (await Promise.all(households.map((h) => api.assessments(h.id)))).flat();
    },
  });

export interface Summary {
  state: CaseState;
  /** Steps that are still open. */
  open: number;
  /** Exact amount; negative means refund. */
  total: string | undefined;
}

/** By case id; a case is missing while its result is loading. */
export function useSummaries(cases: Assessment[]): Map<number, Summary> {
  const client = useQueryClient();
  const results = useQueries({
    queries: cases.map((a) => ({
      queryKey: ['summary', a.id],
      queryFn: async (): Promise<Summary> => {
        const [catalogue, result, facts] = await Promise.all([
          client.fetchQuery({ queryKey: ['catalogue', a.year], queryFn: () => api.catalogue(a.year), staleTime: Infinity }),
          api.result(a.id).catch(() => undefined),
          api.facts(a.id),
        ]);
        const c = caseOf(a, catalogue, facts, result);
        const status = caseStatus(c, planSteps(c));
        return { state: caseState(result, facts, status), open: status.open, total: result?.balance?.total };
      },
      retry: false,
    })),
  });
  return new Map(cases.flatMap((a, i) => (results[i]?.data ? [[a.id, results[i].data]] : [])));
}
