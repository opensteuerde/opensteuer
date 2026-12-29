import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { assessment, catalogue } from '../test-utils';
import type { Case } from '../plan';
import type { BankCertificate, ReadCertificate } from './api';
import { BankCertificates } from './BankCertificates';

const found: ReadCertificate = {
  year: 2026,
  blocked: null,
  issuer: 'Musterbank AG',
  holders: ['Anna Muster'],
  period: null,
  part: null,
  unread: [],
  unknown: ['Sonderposten 3,00 EUR'],
  notes: ['tax_unusual'],
  fields: [
    {
      suffix: 'cap_other',
      label: 'Zinsen und Dividenden',
      value: '1422.26',
      parts: [
        { name: 'Höhe der Kapitalerträge', zeile: '7', amount: '1834.56', minus: false },
        { name: 'Gewinn aus Aktienveräußerungen', zeile: '8', amount: '412.30', minus: true },
      ],
    },
    { suffix: 'capital_church_tax_withheld', label: 'Kirchensteuer', value: '10.00', parts: [{ name: 'Kirchensteuer', zeile: '41', amount: '10.00', minus: false }] },
  ],
  aside: [{ name: 'Sparer-Pauschbetrag', zeile: '13 oder 14', amount: '1000.00', text: 'Den Freibetrag rechnen wir selbst.' }],
  attention: [{ name: 'Lebensversicherungen', zeile: '26', amount: '50.00', text: 'Trag die Auszahlung selbst ein.' }],
  certificate: { sha256: 'x' },
  owner: 'p1',
  typed: { p1: [] },
};
const taken: BankCertificate = { id: 'c1', issuer: 'Musterbank AG', period: null, part: null, owner: 'p1', shares: { 'tp.p1.cap_other': '1422.26' }, attention: found.attention };
const facts = [{ key: 'tp.p1.cap_other', current: { value: '1422.26', origin: 'user' }, conflict: false }];

interface Call {
  method: string;
  path: string;
  body: unknown;
}

function show(options: { read?: Partial<ReadCertificate>; list?: BankCertificate[]; status?: number; detail?: string; joint?: boolean; before?: boolean; kept?: string[] } = {}) {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET';
      calls.push({ method, path, body: typeof init?.body === 'string' ? JSON.parse(init.body) : null });
      if (options.status && path.includes('/read')) return new Response(JSON.stringify({ detail: options.detail }), { status: options.status });
      const body = method === 'GET' ? (options.list ?? []) : path.includes('/read') ? { ...found, ...options.read } : { certificates: method === 'POST' ? [taken] : [], facts, kept: options.kept ?? [] };
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
  const people = options.joint ? [...assessment.entities, { ...assessment.entities[0]!, id: 'p2', label: 'Ben' }] : assessment.entities;
  const c: Case = { assessment: { ...assessment, entities: people }, catalogue, values: { 'tp.p1.church_member': false, 'tp.p2.church_member': true }, result: undefined };
  const onFacts = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <BankCertificates case={c} id={1} person="p1" disabled={false} before={async () => options.before ?? true} onFacts={onFacts} />
    </QueryClientProvider>,
  );
  const user = userEvent.setup({ applyAccept: false });
  const choose = () => user.upload(screen.getByLabelText('Steuerbescheinigung der Bank', { selector: 'input' }), new File(['%PDF-'], 'bank.pdf', { type: 'application/pdf' }));
  return { calls, onFacts, choose, user };
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
  };
});
afterEach(() => vi.unstubAllGlobals());

describe('BankCertificates', () => {
  it('shows every amount with its printed lines and stores only after the confirmation', async () => {
    const { calls, onFacts, choose, user } = show();
    await choose();
    const dialog = await screen.findByRole('dialog', { name: 'Stimmt das so?' });
    for (const text of ['Musterbank AG · 2026 · Anna Muster', 'Zinsen und Dividenden1.422,26 €', 'Höhe der Kapitalerträge · Zeile 71.834,56 €', '− 412,30 €', 'Sonderposten 3,00 EUR', 'Lebensversicherungen: 50,00 €', 'Den Freibetrag rechnen wir selbst.', 'Steuer und Erträge passen nicht wie üblich zusammen.'])
      expect(dialog).toHaveTextContent(text);
    // One person: nothing to choose.
    expect(within(dialog).queryByText('Wessen Konto ist das?')).not.toBeInTheDocument();
    expect(calls.filter((call) => call.method === 'POST').map((call) => call.path)).toEqual(['/api/assessments/1/bank-certificates/read?person=p1']);
    await user.click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(calls.at(-1)).toMatchObject({ path: '/api/assessments/1/bank-certificates', body: { certificate: { sha256: 'x' }, owner: 'p1', existing: null } });
    expect(onFacts).toHaveBeenCalledWith(facts);
    // What fills no question stays in sight.
    expect(await screen.findByText(/Trag die Auszahlung selbst ein/)).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Musterbank AG entfernen' })).toBeInTheDocument();
  });

  it('halves a joint account and names whose church tax it is', async () => {
    const { calls, choose, user } = show({ joint: true, read: { owner: 'both' } });
    await choose();
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('button', { name: 'Beide' })).toHaveAttribute('aria-pressed', 'true');
    expect(dialog).toHaveTextContent('Jeder bekommt die Hälfte. Die Kirchensteuer zählt ganz bei Ben.');
    await user.click(within(dialog).getByRole('button', { name: 'Ben' }));
    await user.click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    await waitFor(() => expect(calls.at(-1)?.body).toMatchObject({ owner: 'p2' }));
  });

  it('asks where amounts come from that were typed in before', async () => {
    const { calls, choose, user } = show({ read: { typed: { p1: [{ label: 'Zinsen und Dividenden', value: '300.00' }] } } });
    await choose();
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Du hast schon etwas eingetragen: Zinsen und Dividenden 300,00 €.');
    await user.click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Bitte wähl eine Antwort.');
    await user.click(within(dialog).getByRole('button', { name: /Von dieser Bank/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    await waitFor(() => expect(calls.at(-1)?.body).toMatchObject({ existing: 'replace' }));
  });

  it.each([
    [{ read: { blocked: 'other_year', year: 2025 } }, 'Diese Bescheinigung ist für 2025, du machst gerade 2026.'],
    [{ read: { blocked: 'known' } }, 'Diese Bescheinigung ist schon eingetragen.'],
    [{ read: { blocked: 'unread', unread: [{ name: 'Kapitalertragsteuer', zeile: '39', amount: null }] } }, 'Das konnten wir nicht sicher lesen: „Kapitalertragsteuer“.'],
    [{ status: 422, detail: 'encrypted' }, 'Das PDF ist mit einem Passwort geschützt.'],
    [{ status: 500 }, 'Das hat nicht geklappt.'],
  ])('says why a file cannot be taken (%#)', async (options, text) => {
    const { choose } = show(options);
    await choose();
    expect(await screen.findByRole('alert')).toHaveTextContent(text);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('reads nothing while the form has an error', async () => {
    const { calls, choose } = show({ before: false });
    await choose();
    expect(calls.some((call) => call.method === 'POST')).toBe(false);
  });

  it('takes a dropped file', async () => {
    show();
    fireEvent.drop(screen.getByRole('region', { name: 'Steuerbescheinigung der Bank' }), { dataTransfer: { files: [new File(['%PDF-'], 'bank.pdf')] } });
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
  });

  it('removes a certificate and names what was changed since', async () => {
    const { onFacts, user } = show({ list: [taken, { ...taken, id: 'c2', issuer: 'Fremde Bank', shares: { 'tp.p2.cap_other': '1.00' } }], kept: ['Zinsen und Dividenden'] });
    await user.click(await screen.findByRole('button', { name: 'Musterbank AG entfernen' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('nicht angetastet: Zinsen und Dividenden.');
    expect(onFacts).toHaveBeenCalled();
    expect(screen.queryByText('Fremde Bank')).not.toBeInTheDocument();
  });
});
