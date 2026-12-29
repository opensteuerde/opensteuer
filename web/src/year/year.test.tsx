import { fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { catalogue, mockApi, newServer, renderApp } from '../test-utils';
import type { Changes, Topic } from '../types';

const topic = (id: string, label: string, over: Partial<Topic> = {}): Topic => ({ id, label, hint: '', group: 'job', entity: 'taxpayer', source: null, requires: null, reuses: null, implies: [], confirms: [], unsupported: false, reason: null, ...over }) as Topic;

function open() {
  const server = newServer();
  server.catalogue = {
    ...catalogue,
    groups: { job: { title: 'Arbeit', title_named: null, short: null }, provision: { title: 'Rente', title_named: null, short: null } },
    topics: [topic('employment', 'Angestellt'), topic('commute', 'Weg zur Arbeit', { implies: ['employment'] }), topic('donations', 'Gespendet', { group: 'provision' }), topic('riester', 'Riester', { group: 'provision' })],
  } as typeof catalogue;
  mockApi(server);
  renderApp('/fall/1/jahr');
  return server;
}

const pressed = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}`) }).getAttribute('aria-pressed');

test('one sentence ticks the tiles, and one tap stores every area', async () => {
  const server = open();
  const field = await screen.findByLabelText('Oder in einem Satz');
  fireEvent.change(field, { target: { value: 'Ich pendle und habe gespendet' } });
  // Going on takes the sentence first, so that nothing is stored that was not seen.
  fireEvent.submit(field.closest('form') as HTMLFormElement);
  expect(pressed('Angestellt')).toBe('true');
  expect(pressed('Weg zur Arbeit')).toBe('true');
  expect(pressed('Gespendet')).toBe('true');
  expect(server.calls.some((call) => call.method !== 'GET')).toBe(false);

  fireEvent.click(screen.getByRole('button', { name: 'Weiter mit 3 Punkten' }));
  const stored = await waitFor(() => {
    const call = server.calls.find((c) => c.path.endsWith('/changes'));
    expect(call).toBeDefined();
    return (call as { body: Changes }).body;
  });
  expect(stored.interview?.topics).toEqual({ p1: { employment: true, commute: true, donations: true, riester: false } });
  expect(stored.interview?.seen).toEqual(['g:job:p1', 'g:provision:p1']);
});

test('without anything chosen the button says so', async () => {
  open();
  expect(await screen.findByRole('button', { name: 'Nichts davon' })).toBeEnabled();
  expect(screen.getByRole('link', { name: 'Lieber einzeln durchgehen' })).toHaveAttribute('href', '/fall/1/los');
});
