import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';
import { App } from './App';
import type { Filing } from './filing/types';
import type { Assessment, Catalogue, Derivation, OfficialFormsView, Question, Refusal, Result, Years } from './types';

export function question(key: string, section: string, over: Partial<Question> = {}): Question {
  return {
    key, pattern: key, type: 'amount', section, entity: 'taxpayer', required: false, default: null, whole: false,
    min: null, max: null, options: [], screen: section, topic: null,
    text: { label: `Feld ${key}`, question: `Frage ${key}`, help: '', where_to_find: '', form: '' }, problem: null, ...over,
  };
}

export const catalogue: Catalogue = {
  year: 2026,
  questions: [
    question('tp.{taxpayer}.bonus', 'work'),
    question('tp.{taxpayer}.extra', 'work'),
    question('tp.{taxpayer}.birth_date', 'family', { type: 'date', required: true }),
  ],
  topics: [],
  screens: [
    { id: 'work', group: 'job', title: 'Arbeit', title_named: null, short: null },
    { id: 'family', group: 'about', title: 'Über dich', title_named: null, short: null },
  ],
  groups: {},
  tips: {},
};

export const assessment: Assessment = {
  id: 1, household_id: 1, year: 2026, filing: 'single', label: 'Fall', interview: {},
  entities: [{ id: 'p1', kind: 'taxpayer', label: 'Anna', taxpayer_id: null, source_kind: null }],
  child_links: [],
};

export const refusal = (over: Partial<Refusal> = {}): Refusal => ({
  code: 'holdings', kind: 'not_covered', title: 'Einzelne Wertpapiere', text: 'Das fehlt noch.', action: 'Nutze Mein ELSTER.', key: null, entity: null, item: null, ...over,
});

export interface Server {
  assessment: Assessment;
  facts: Record<string, string | boolean>;
  result: Result;
  calls: { method: string; path: string; body: unknown }[];
  failWith: Record<string, { status: number; detail?: string }>;
  catalogue?: Catalogue;
  derivation?: Derivation;
  forms?: OfficialFormsView;
  filing?: Filing;
  exported?: string;
  /** Fact saves wait for this promise, so a test can look at the screen before the server answers. */
  hold?: Promise<void>;
}

/** The last days to file, as the server works them out on 22 December 2026. */
export const years: Years = {
  years: [2025, 2026],
  usual: 2025,
  deadlines: {
    2025: { mandatory: '2026-07-31', mandatory_over: true, adviser: '2027-03-01', voluntary: '2029-12-31', voluntary_over: false, running: false },
    2026: { mandatory: '2027-08-02', mandatory_over: false, adviser: '2028-02-29', voluntary: '2030-12-31', voluntary_over: false, running: true },
  },
};

export function newServer(): Server {
  return {
    assessment: structuredClone(assessment),
    facts: {},
    result: { status: 'incomplete', balance: null, missing: [], unsupported: [], parameters_unchecked: [] },
    calls: [],
    failWith: {},
  };
}

/** Replaces fetch with a tiny in-memory API. */
export function mockApi(server: Server) {
  const respond = (status: number, body?: unknown) =>
    new Response(body === undefined ? null : JSON.stringify(body), { status });
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const path = url.replace(/^\/api/, '').replace(/^\/import\?.*$/, '/import');
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    server.calls.push({ method, path, body });
    if (method === 'PUT') await server.hold;
    const fail = server.failWith[`${method} ${path}`];
    if (fail) return respond(fail.status, { detail: fail.detail ?? 'x' });
    if (path === '/catalogue') return respond(200, years);
    if (path === '/catalogue/2026') return respond(200, server.catalogue ?? catalogue);
    if (path.startsWith('/assessments/1/derivation/') && server.derivation) return respond(200, server.derivation);
    if (path === '/assessments/1/forms') return respond(200, server.forms ?? { year: 2026, available: false, forms: [], sources: [] });
    if (path === '/assessments/1/filing' && server.filing) return respond(200, server.filing);
    if (/^\/assessments\/1\/(submission|notice)/.test(path)) return respond(method === 'DELETE' ? 204 : 200, method === 'DELETE' ? undefined : {});
    if (path === '/assessments/1/export') return new Response(server.exported ?? '{"version":1}', { status: 200 });
    if (path === '/import' && method === 'POST') return respond(201, { ...server.assessment, id: 1 });
    if (path === '/households') return respond(200, [{ id: 1, name: 'Haushalt' }]);
    if (path === '/households/1/assessments') return respond(200, [server.assessment]);
    if (path === '/assessments/1' && method === 'GET') return respond(200, server.assessment);
    if (path === '/assessments/1' && method === 'PATCH') {
      server.assessment = { ...server.assessment, interview: body.interview };
      return respond(200, server.assessment);
    }
    if (path === '/assessments/1/result') return respond(200, server.result);
    if (path === '/assessments/1/facts') {
      return respond(200, Object.entries(server.facts).map(([key, value]) => ({ key, current: { value, origin: 'user' }, conflict: false })));
    }
    if (path.startsWith('/assessments/1/facts/') && method === 'PUT') {
      server.facts[path.replace('/assessments/1/facts/', '')] = body.value;
      return respond(200, {});
    }
    if (path === '/assessments/1/entities' && method === 'POST') {
      server.assessment.entities = [...server.assessment.entities, { taxpayer_id: body.taxpayer_id ?? null, source_kind: body.source_kind ?? null, label: body.label ?? null, id: body.id, kind: body.kind }];
      return respond(201, {});
    }
    if (path.startsWith('/assessments/1/entities/') && method === 'DELETE') {
      server.assessment.entities = server.assessment.entities.filter((e) => !path.endsWith(`/${e.id}`));
      return respond(204);
    }
    return respond(404, { detail: 'unknown' });
  });
}

export function renderApp(route: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
