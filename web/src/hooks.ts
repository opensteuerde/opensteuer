import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback } from 'react';
import { api } from './api';
import type { Assessment, Changes, Interview } from './types';

export const useYears = () => useQuery({ queryKey: ['years'], queryFn: api.years, staleTime: Infinity });

export const useCatalogue = (year: number | undefined) =>
  useQuery({ queryKey: ['catalogue', year], queryFn: () => api.catalogue(year as number), enabled: year !== undefined, staleTime: Infinity });

/** Whether the server may ask a map service for the way to work. */
export const useDistanceOffered = () =>
  useQuery({ queryKey: ['commute'], queryFn: api.commuteStatus, staleTime: Infinity, retry: false }).data?.distance === true;

export const useAssessment = (id: number) => useQuery({ queryKey: ['assessment', id], queryFn: () => api.assessment(id) });

export const useFacts = (id: number) => useQuery({ queryKey: ['facts', id], queryFn: () => api.facts(id) });

export const useResult = (id: number) => useQuery({ queryKey: ['result', id], queryFn: () => api.result(id), retry: false });

/** The saving tips of a year; which of them fit a case is decided in savings/advice.ts. */
export const useAdvice = (year: number | undefined) =>
  useQuery({ queryKey: ['advice', year], queryFn: () => api.advice(year as number), enabled: year !== undefined, staleTime: Infinity });

/** Which earlier years can still be filed; without a case for somebody who has none yet. */
export const useEarlierYears = (id?: number) => useQuery({ queryKey: ['earlier-years', id ?? null], queryFn: () => api.earlierYears(id), gcTime: 0, retry: false });

/** Not kept: what a tip is worth depends on every answer. */
export const useSaving = (id: number, asked: { id: string; owner: string }[], enabled: boolean) =>
  useQuery({ queryKey: ['saving', id, asked], queryFn: () => api.saving(id, asked), enabled, gcTime: 0, retry: false });

/** Changes the state of the pages, no answer. Shown at once; the saves run one after the other. */
export function useInterviewState(id: number) {
  const client = useQueryClient();
  const key = ['assessment', id];
  const { mutate } = useMutation({
    scope: { id: `interview-${id}` },
    mutationFn: () => api.saveInterview(id, (client.getQueryData<Assessment>(key) as Assessment).interview),
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  return useCallback(
    (change: (before: Interview) => Partial<Interview>) => {
      client.setQueryData<Assessment>(['assessment', id], (before) => before && { ...before, interview: { ...before.interview, ...change(before.interview) } });
      mutate();
    },
    [client, id, mutate],
  );
}

/** Not kept: the lines depend on every answer, and the page is opened after them. */
export const useForms = (id: number) => useQuery({ queryKey: ['forms', id], queryFn: () => api.forms(id), gcTime: 0 });

/** Ticks lines of the official forms on or off. Shown at once; the saves run one after the other. */
export function useFormTicks(id: number) {
  const client = useQueryClient();
  const key = ['assessment', id];
  const save = useMutation({
    scope: { id: `form-ticks-${id}` },
    // Reads the state when it is sent, so that a later tick never gets lost behind an earlier one.
    mutationFn: () => api.saveInterview(id, (client.getQueryData<Assessment>(key) as Assessment).interview),
    onError: () => client.invalidateQueries({ queryKey: key }),
  });
  const tick = (line: string, value: string | null) => {
    client.setQueryData<Assessment>(key, (before) => {
      if (!before) return before;
      const { [line]: _, ...rest } = before.interview.form_done ?? {};
      return { ...before, interview: { ...before.interview, form_done: value === null ? rest : { ...rest, [line]: value } } };
    });
    save.mutate();
  };
  return { tick, failed: save.isError };
}

/** Stores the changes of a step. The case is up to date afterwards; the result follows in the background. */
export function useStore() {
  const client = useQueryClient();
  return useCallback(
    async (id: number, changes: Changes) => {
      const stored = await api.store(id, changes);
      await Promise.all(['assessment', 'facts'].map((key) => client.cancelQueries({ queryKey: [key, id] })));
      client.setQueryData(['assessment', id], stored.assessment);
      client.setQueryData(['facts', id], stored.facts);
      // One after the other: both are full calculations, and the result is waited for.
      void client.invalidateQueries({ queryKey: ['result', id] }).then(() => client.invalidateQueries({ queryKey: ['why', id] }));
    },
    [client],
  );
}
