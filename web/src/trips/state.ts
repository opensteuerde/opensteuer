import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';
import { ApiError } from '../api';
import type { Assessment } from '../types';
import { tripsApi, type Stored, type TripIn, type TripsView } from './api';
import { tt } from './texts';

const tripsKey = (id: number, source: string) => ['trips', id, source];

/** Read again on every visit: the answers beside it may have changed on another page. */
export const useTrips = (id: number, source: string, enabled = true) =>
  useQuery({ queryKey: tripsKey(id, source), queryFn: () => tripsApi.view(id, source), enabled, refetchOnMount: 'always' });

/** Shows what the server answered to a change; the result follows in the background. */
export function useTripChange(id: number, source: string) {
  const client = useQueryClient();
  return useCallback(
    async (request: Promise<Stored>): Promise<TripsView> => {
      const { view, facts } = await request;
      await Promise.all(['assessment', 'facts', 'trips'].map((key) => client.cancelQueries({ queryKey: [key, id] })));
      client.setQueryData(tripsKey(id, source), view);
      client.setQueryData(['facts', id], facts);
      if (view.way) {
        const { way } = view;
        client.setQueryData<Assessment>(['assessment', id], (before) => before && { ...before, trips: { ...before.trips, [source]: way } });
      }
      void client.invalidateQueries({ queryKey: ['result', id] }).then(() => client.invalidateQueries({ queryKey: ['why', id] }));
      return view;
    },
    [client, id, source],
  );
}

/** What the trip in the form brings, a moment after the last key; the old answer stays until the new one is there. */
export function usePreview(id: number, source: string, trip: TripIn | null, own: string | null) {
  const wanted = trip && JSON.stringify(trip);
  const [asked, setAsked] = useState(wanted);
  useEffect(() => {
    const timer = setTimeout(() => setAsked(wanted), 250);
    return () => clearTimeout(timer);
  }, [wanted]);
  return useQuery({
    queryKey: ['trip-preview', id, source, own, asked],
    queryFn: () => tripsApi.preview(id, source, JSON.parse(asked as string) as TripIn, own),
    enabled: asked !== null,
    placeholderData: (before) => (asked === null ? undefined : before),
    gcTime: 0,
    retry: false,
  });
}

/** The code of a refusal in plain words. */
export const saidBy = (error: unknown): string => (error instanceof ApiError && tt.problems[error.message]) || tt.list.failed;
