import { request } from '@playwright/test';

/** Confirms the disclaimer once, as somebody did at the first start; explain.spec.ts looks at that screen itself. */
export default async function setup() {
  const api = await request.newContext({ baseURL: `http://127.0.0.1:${process.env.E2E_PORT}` });
  const { version } = (await (await api.get('/api/disclaimer')).json()) as { version: number };
  const answer = await api.post('/api/disclaimer', { data: { version } });
  if (!answer.ok()) throw new Error('the disclaimer could not be confirmed');
  await api.dispose();
}
