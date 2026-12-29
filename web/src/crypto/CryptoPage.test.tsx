import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { mockApi, newServer, renderApp, type Server } from '../test-utils';
import type { CoinSale, CryptoView, Movement } from './api';
import { parseQuantity, priceFile, quantity } from './format';
import { verdict } from './Result';

afterEach(() => vi.unstubAllGlobals());

const movement: Movement = { event: 'e1', kind: 'sell', day: '2026-05-01', wallet: 'Börse', coin: 'BTC', quantity: '1', into: null, price_day: '2026-05-01', typed: null };
const sale: CoinSale = { ...movement, state: 'taxable', taxable_quantity: '1', bought: ['2026-02-01', '2026-02-01'], proceeds: '2500.00', cost: '1000.00', gain: '1500.00', price_from: 'file' };
const none = { files: [], airdrops: [], purposes: [], origins: [], purchases: [], values: [], move_order: false };
const view: CryptoView = {
  files: [{ id: 'f1', name: 'export.csv', reader: 'template', provider: '', events: 2, known: 0, ignored: 0, rejected: [], notes: [], accepted: false, coin: null }],
  questions: none,
  answered: 0,
  coins: [{ coin: 'BTC', bought: '1', received: '0', rewards: '0.00', sold: '1', gain: '1500.00', sales: [sale] }],
  holdings: [
    { coin: 'BTC', wallet: 'Börse', acquired: '2020-01-01', quantity: '0.5', free_from: '2021-01-02' },
    { coin: 'ETH', wallet: 'Börse', acquired: '2098-01-01', quantity: '2', free_from: '2099-01-02' },
  ],
  last_day: '2026-05-01',
  method: 'average',
  methods: { average: '1500.00', fifo: '1500.00' },
  taking: {
    private_sales_gains: { crypto: '1500.00', others: '0.00', stored: null, ask: false, done: false },
    private_sales_losses: { crypto: '0.00', others: '0.00', stored: null, ask: false, done: false },
    crypto_services_income: { crypto: '0.00', others: '0.00', stored: null, ask: false, done: false },
  },
  limits: { sales: { net: '1500.00', limit: '1000', taxable: '1500.00', refusal: null }, rewards: { net: '0.00', limit: '256', taxable: '0.00', refusal: null } },
};

/** Answers of the crypto routes in turn; everything else comes from the usual test server. */
function crypto(first: CryptoView, answers: Record<string, unknown> = {}) {
  const server: Server = newServer();
  mockApi(server);
  const usual = globalThis.fetch;
  const sent: { path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (!url.includes('/crypto/')) return usual(url, init);
    const path = url.replace('/api/assessments/1/crypto/p1', '');
    if (!init?.method) return new Response(JSON.stringify(first));
    sent.push({ path, body: typeof init.body === 'string' ? JSON.parse(init.body) : init.body });
    const answer = answers[path.split('?')[0] as string];
    return typeof answer === 'string' ? new Response(JSON.stringify({ detail: answer }), { status: 422 }) : new Response(JSON.stringify(answer));
  });
  return sent;
}

const open = (page: string) => renderApp(`/fall/1/krypto/p1?schritt=${page}`);

describe('quantities', () => {
  it('are shown with a comma and at most eight decimals', () => {
    expect([quantity('0.00210000'), quantity('1200'), quantity('0.123456789'), quantity('0.0000000001')]).toEqual(['0,0021', '1.200', '0,12345678', '0,0000000001']);
  });
  it('are read without a dot, which could mean two things', () => {
    expect([parseQuantity('0,5'), parseQuantity('1.000'), parseQuantity('0'), parseQuantity('x')]).toEqual(['0.5', null, null, null]);
  });
  it('know the names of the price files', () => expect([priceFile('BTC'), priceFile('ADA')]).toEqual(['XBTEUR_1440.csv', 'ADAEUR_1440.csv']));
});

describe('the verdict of the year', () => {
  const limits = (net: string, taxable: string | null, refusal: string | null = null) => ({ ...view, limits: { ...view.limits!, sales: { net, limit: '1000', taxable, refusal } } });
  it.each([
    ['above the limit', view, 'Gewinn zählen'],
    ['below the limit', limits('900.00', '0'), 'Dein Gewinn bleibt steuerfrei'],
    ['a loss', limits('-300.00', null, 'loss_without_waiver'), '300,00 € Verlust'],
    ['not known yet', limits('900.00', null), '900,00 € Gewinn'],
    ['held for more than a year', { ...limits('0.00', '0.00'), coins: [{ ...view.coins[0]!, sales: [{ ...sale, state: 'free' as const }] }] }, 'Keine Steuer auf deine Verkäufe'],
  ])('%s', (_, given, title) => expect(verdict(given, 2026).title.replace(/\u00a0/g, ' ')).toBe(title));
});

describe('the pages', () => {
  it('start with the files and say why one cannot be read', async () => {
    const sent = crypto({ ...view, files: [] }, { '/files': 'unknown_format' });
    open('ergebnis');
    await userEvent.upload(await screen.findByLabelText('Dateien deiner Börsen', { selector: 'input' }), new File(['a,b'], 'x.csv', { type: 'text/csv' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Diese Tabelle kennen wir nicht.');
    expect(sent[0]?.path).toBe('/files?name=x.csv');
    expect(screen.queryByRole('button', { name: 'Weiter' })).toBeNull();
  });

  it('ask for a missing purchase before they show a result', async () => {
    const sent = crypto({ ...view, questions: { ...none, purchases: [movement] }, taking: null, limits: null }, { '/answers': view });
    open('ergebnis');
    await screen.findByRole('heading', { name: 'Wann hast du diese Coins gekauft?' });
    await userEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(screen.getAllByRole('alert')).toHaveLength(2);
    await userEvent.type(screen.getByLabelText('Gekauft am'), '02.05.2026');
    await userEvent.type(screen.getByLabelText('Bezahlt, mit Gebühren'), '1.000,50');
    await userEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Der Kauf muss vor dem 1. Mai 2026 liegen.');
    await userEvent.clear(screen.getByLabelText('Gekauft am'));
    await userEvent.type(screen.getByLabelText('Gekauft am'), '1.2.2026');
    await userEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await screen.findByRole('heading', { name: 'Dein Krypto-Jahr 2026' });
    expect(sent).toEqual([{ path: '/answers', body: { purchases: [{ wallet: 'Börse', coin: 'BTC', quantity: '1', acquired: '2026-02-01', cost: '1000.5' }] } }]);
  });

  it('take the result over and then name the day from which selling is free', async () => {
    const asked = { ...view, taking: { ...view.taking!, private_sales_gains: { crypto: '1500.00', others: '600.00', stored: '600.00', ask: true, done: false } } };
    const done = { ...view, taking: { ...view.taking!, private_sales_gains: { ...view.taking!.private_sales_gains!, done: true } } };
    const sent = crypto(asked, { '/take': { crypto: done, facts: [] } });
    open('ergebnis');
    await userEvent.click(await screen.findByRole('button', { name: 'Übernehmen' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Bitte einen Betrag');
    await userEvent.type(screen.getByLabelText(/Gewinn aus anderen privaten Verkäufen/), '600');
    await userEvent.click(screen.getByRole('button', { name: 'Übernehmen' }));
    await screen.findByRole('heading', { name: 'Wann kannst du steuerfrei verkaufen?' });
    expect(sent).toEqual([{ path: '/take', body: { others: { private_sales_gains: '600' } } }]);
    expect(screen.getByRole('status')).toHaveTextContent('steht jetzt in der Steuererklärung');
    expect(within(screen.getByRole('region', { name: 'Noch warten' })).getByText('ab 2. Januar 2099')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Schon steuerfrei' })).getByText(/0,5.BTC/)).toBeInTheDocument();
  });

  it('offer both permitted methods only if they differ', async () => {
    crypto({ ...view, methods: { average: '1500.00', fifo: '1200.00' } }, { '/answers': { ...view, method: 'fifo', methods: { average: '1500.00', fifo: '1200.00' } } });
    open('ergebnis');
    await userEvent.click(await screen.findByRole('button', { name: /Preis der ältesten Coins/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Preis der ältesten Coins/ })).toHaveAttribute('aria-pressed', 'true'));
  });
});
