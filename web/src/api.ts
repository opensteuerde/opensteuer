import { request } from './transport';
import type { Advice, Assessment, CalendarFound, Carryforward, Catalogue, Changes, DaysProposal, DaysWorked, Derivation, Distance, EarlierYears, Earned, FactView, Filing, Household, Interview, OfficialFormsView, OtherYear, Result, Saving, WageCertificate, Years } from './types';

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Sent to the window when the session of the program has ended. */
export const LOGIN_REQUIRED = 'opensteuer:login-required';

export async function call<T>(path: string, init?: RequestInit, type = 'application/json'): Promise<T> {
  const response = await request(path, {
    ...init,
    headers: init?.body ? { 'Content-Type': type } : undefined,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      // keep the status text
    }
    if (response.status === 401) window.dispatchEvent(new Event(LOGIN_REQUIRED));
    throw new ApiError(response.status, detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const send = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

/** The raw case file as text, so that no number is ever parsed on the way. */
async function exportText(id: number): Promise<string> {
  const response = await request(`/assessments/${id}/export`);
  if (!response.ok) throw new ApiError(response.status, response.statusText);
  return response.text();
}

export const api = {
  derivation: (id: number, node: string, entity: string | null, context = 'assessment') =>
    call<Derivation>(`/assessments/${id}/derivation/${encodeURIComponent(node)}?${new URLSearchParams({ ...(entity ? { entity } : {}), context })}`),
  exportText,
  importCase: async (text: string, householdName: string): Promise<Assessment> => {
    return call<Assessment>(`/import?name=${encodeURIComponent(householdName)}`, { method: 'POST', body: text });
  },
  years: () => call<Years>('/catalogue'),
  catalogue: (year: number) => call<Catalogue>(`/catalogue/${year}`),
  households: () => call<Household[]>('/households'),
  assessments: (householdId: number) => call<Assessment[]>(`/households/${householdId}/assessments`),
  assessment: (id: number) => call<Assessment>(`/assessments/${id}`),
  result: (id: number) => call<Result>(`/assessments/${id}/result`),
  forms: (id: number) => call<OfficialFormsView>(`/assessments/${id}/forms`),
  /** Years that have ended and until when each can be filed; with a case, what its people have started or filed. */
  earlierYears: (id?: number) => call<EarlierYears>(`/earlier-years${id === undefined ? '' : `?assessment=${id}`}`),
  advice: (year: number) => call<Advice[]>(`/advice/${year}`),
  /** What the tips are worth, computed with changed answers; nothing is stored. */
  earned: (id: number) => call<Earned>(`/assessments/${id}/earned`),
  claim: (id: number, kind: string, on: boolean) => call<void>(`/assessments/${id}/claims/${kind}`, on ? send('PUT', {}) : send('DELETE')),
  saving: (id: number, advice: { id: string; owner: string }[]) => call<Saving>(`/assessments/${id}/saving`, send('POST', { advice })),
  /** Only the state of the pages, no answer: the result stays as it is. */
  saveInterview: (id: number, interview: Interview) => call<Assessment>(`/assessments/${id}`, send('PATCH', { interview })),
  facts: (id: number) => call<FactView[]>(`/assessments/${id}/facts`),
  createCase: async (name: string, filing: Filing, year: number): Promise<Assessment> => {
    const household = await call<Household>('/households', send('POST', { name }));
    return call<Assessment>(
      `/households/${household.id}/assessments`,
      send('POST', { year, filing, label: name }),
    );
  },
  /** Reads the file and answers with proposals; the server keeps neither. */
  readCertificate: (file: File, year: number) => call<WageCertificate>(`/documents/wage-certificate?year=${year}`, { method: 'POST', body: file }, file.type),
  /** Reads the calendar and answers with what each day looks like; the server keeps neither. `file` is base64. */
  readCalendar: (body: { year: number; state: string; home: string; work: string; file: string }) => call<CalendarFound>('/documents/calendar', send('POST', body)),
  commuteStatus: () => call<{ distance: boolean }>('/commute/status'),
  /** Sends both addresses to the map service; only after the person asked for it. */
  distance: (body: { home: string; work: string; home_choice?: number; work_choice?: number }) => call<Distance>('/commute/distance', send('POST', body)),
  workingDays: (body: DaysWorked) => call<DaysProposal>('/commute/days', send('POST', body)),
  /** What washing work clothes at home costs in a year. */
  laundry: (body: Record<string, unknown>) => call<{ kilograms: string; per_kilogram: string; amount: string }>('/laundry', send('POST', body)),
  /** A case of the same people for another year; the server decides which data stay the same. */
  startOtherYear: (id: number, year: OtherYear) => call<Assessment>(`/assessments/${id}/years`, send('POST', year)),
  /** The names in all years of these people, by the id of the person. */
  renamePeople: (id: number, label: string, people: Record<string, string>) => call<Assessment>(`/assessments/${id}/people`, send('PATCH', { label, people })),
  /** All years of these people. */
  deletePeople: (id: number) => call<void>(`/assessments/${id}/people`, send('DELETE')),
  deleteCase: (id: number) => call<void>(`/assessments/${id}`, send('DELETE')),
  /** Replaces what the case starts with from the years before. */
  storeCarryforwards: (id: number, items: Carryforward[]) => call<void>(`/assessments/${id}/carryforwards`, send('PUT', items.map((item) => ({ ...item, origin: 'previous_result' })))),
  /** All or nothing: an invalid part leaves the case as it was. */
  store: (id: number, { facts = {}, spoken = [], ...rest }: Changes) =>
    call<{ assessment: Assessment; facts: FactView[] }>(`/assessments/${id}/changes`, send('POST', { ...rest, facts: Object.entries(facts).map(([key, value]) => ({ key, value, ...(spoken.includes(key) && { origin: 'voice' }) })) })),
};
