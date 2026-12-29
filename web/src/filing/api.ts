import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { call, send } from '../api';
import type { Assessment, Interview } from '../types';
import type { Filing, NoticeInput, Route, Submission } from './types';

const path = (id: number, rest: string) => `/assessments/${id}/${rest}`;

export const pdfPath = (id: number, route: Route) => `/assessments/${id}/filing.pdf?route=${route}`;

/** Not kept: it depends on every answer. */
export const useFiling = (id: number) => useQuery({ queryKey: ['filing', id], queryFn: () => call<Filing>(path(id, 'filing')), gcTime: 0, retry: false });

type Action =
  | { do: 'send'; sent_on: string; route: Route }
  | { do: 'unsend' }
  | { do: 'reopen' }
  | { do: 'notice'; notice: NoticeInput }
  | { do: 'drop-notice' };

function run(id: number, action: Action): Promise<Submission | undefined> {
  if (action.do === 'send') return call(path(id, 'submission'), send('PUT', { sent_on: action.sent_on, route: action.route }));
  if (action.do === 'unsend') return call(path(id, 'submission'), send('DELETE'));
  if (action.do === 'reopen') return call(path(id, 'submission/reopen'), send('POST'));
  if (action.do === 'notice') return call(path(id, 'notice'), send('PUT', action.notice));
  return call(path(id, 'notice'), send('DELETE'));
}

/** Everything that happens after sending; the case and the lists show it too. */
export function useSubmission(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (action: Action) => run(id, action),
    onSuccess: () => Promise.all([['filing', id], ['assessment', id], ['cases']].map((queryKey) => client.invalidateQueries({ queryKey }))),
  });
}

/** Remembers whether there is an account at Mein ELSTER. */
export function useAccountAnswer(assessment: Assessment) {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (interview: Interview) => call<Assessment>(`/assessments/${assessment.id}`, send('PATCH', { interview })),
    onSuccess: (stored) => client.setQueryData(['assessment', assessment.id], stored),
  });
  return (elster_account: boolean) => save.mutate({ ...assessment.interview, elster_account });
}
