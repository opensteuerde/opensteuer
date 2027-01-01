import { useMemo } from 'react';
import { ApiError } from './api';
import { useAssessment, useCatalogue, useFacts, useResult } from './hooks';
import { blockingSteps, planSteps, type Case, type Step } from './plan';
import { refusalsOf } from './refusals';
import type { Assessment, Catalogue, FactView, Refusal, Result } from './types';

export interface LoadedCase {
  case: Case;
  steps: Step[];
  result: Result | undefined;
  resultError: unknown;
  /** Props of the result bar: what keeps the result from being final. */
  status: { open: number; certificateMissing: boolean; refusals: Refusal[]; settled?: boolean };
}

export function caseStatus(c: Case, steps: Step[]): LoadedCase['status'] {
  const blocking = blockingSteps(c, steps);
  return {
    open: blocking.length,
    certificateMissing: blocking.some((s) => s.kind === 'fields' && s.screen.startsWith('cert_')),
    refusals: refusalsOf(c),
  };
}

export function caseOf(catalogue: Catalogue, assessment: Assessment, facts: FactView[], result: Result | undefined): Case {
  const values: Case['values'] = {};
  for (const f of facts) if (f.current) values[f.key] = f.current.value;
  return { catalogue, assessment, values, result };
}

/** There is no such case: a wrong address, or it was deleted. */
export const isMissing = (error: unknown): boolean => error instanceof ApiError && error.status === 404;

/** Everything the pages of one case need; null while loading. */
export function useCase(id: number): { loaded: LoadedCase | null; failed: boolean; missing: boolean } {
  const assessment = useAssessment(id);
  const catalogue = useCatalogue(assessment.data?.year);
  const facts = useFacts(id);
  const result = useResult(id);
  // The answers are here before the calculation with them is.
  const settled = result.isError || result.dataUpdatedAt >= facts.dataUpdatedAt;
  const loaded = useMemo(() => {
    if (!assessment.data || !catalogue.data || !facts.data || (result.isPending && !result.isError)) return null;
    const c = caseOf(catalogue.data, assessment.data, facts.data, result.data);
    const steps = planSteps(c);
    return { case: c, steps, result: result.data, resultError: result.error, status: { ...caseStatus(c, steps), settled } };
  }, [assessment.data, catalogue.data, facts.data, result.data, result.error, result.isPending, result.isError, settled]);
  return { loaded, failed: assessment.isError || catalogue.isError || facts.isError, missing: isMissing(assessment.error) };
}
