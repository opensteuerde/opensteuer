import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const HEADER = 'Datum;Uhrzeit;Vorgang;Wallet;Coin;Menge;Coin erhalten;Menge erhalten;Wert in Euro;Gebühr in Euro;Gebühr-Coin;Gebühr-Menge;Notiz';
const table = (...rows: string[]) => ({
  name: 'boerse.csv',
  mimeType: 'text/csv',
  buffer: Buffer.from([HEADER, ...rows.map((row) => row + ';'.repeat(12 - (row.match(/;/g)?.length ?? 0)))].join('\n')),
});

async function check(page: Page, step: string) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${step} ${colorScheme}`).toEqual([]);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), step).toBeLessThanOrEqual(0);
}

test('a file of coins becomes the gain of the tax return', async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const household = (await (await request.post('/api/households', { data: { name: 'Crypto' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [{ kind: 'taxpayer', id: 'p1', label: 'Anna' }],
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'tp.p1.state', value: 'BW' },
      ],
      interview: { children: 0, topics: { p1: { private_sales: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  const heading = (name: string) => expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  const next = () => page.getByRole('button', { name: 'Weiter' }).click();

  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:private_sales:p1')}`);
    await page.getByRole('link', { name: 'Krypto ausrechnen' }).click();
    await heading('Wo hast du Krypto gekauft und verkauft?');
    await page.getByText('Andere Börse oder eigene Wallet').click();
    const template = page.waitForEvent('download');
    await page.getByRole('link', { name: 'Leere Tabelle herunterladen' }).click();
    expect((await template).suggestedFilename()).toBe('opensteuer-krypto.csv');
    await check(page, 'files');
    const input = page.locator('input[type=file]');
    await input.setInputFiles({ name: 'x.csv', mimeType: 'text/csv', buffer: Buffer.from('a,b\n1,2') });
    await expect(page.getByRole('alert')).toContainText('Diese Tabelle kennen wir nicht.');
    // The purchase of 0.5 of the 1.5 coins is missing.
    await input.setInputFiles(table('01.02.2025;;Kauf;Börse;BTC;1;;;1000', '01.05.2025;;Verkauf;Börse;BTC;1,5;;;4500', '01.06.2025;;Kauf;Börse;ETH;2;;;3000'));
    await expect(page.getByText('3 Vorgänge')).toBeVisible();
    await next();

    await heading('Wann hast du diese Coins gekauft?');
    await expect(page.getByLabel('Menge')).toHaveValue('0,5');
    await page.getByLabel('Gekauft am').fill('01.03.2025');
    await page.getByLabel('Bezahlt, mit Gebühren').fill('800');
    await check(page, 'question');
    await next();

    await heading('Dein Krypto-Jahr 2025');
    await expect(page.getByRole('heading', { name: '2.700,00 € Gewinn zählen' })).toBeVisible();
    await page.locator('summary', { hasText: 'BTC' }).click();
    await expect(page.getByText('also höchstens ein Jahr gehalten: zählt.')).toBeVisible();
    await check(page, 'result');
    await page.getByRole('button', { name: 'Übernehmen' }).click();

    await heading('Wann kannst du steuerfrei verkaufen?');
    await expect(page.getByText(/2.ETH/)).toBeVisible();
    await check(page, 'free');
    await page.getByRole('link', { name: 'Fertig' }).click();
    await expect(page.locator('[data-answered="tp.p1.private_sales_gains"]')).toContainText('2.700 €');
    const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: string } }[];
    expect(facts.find((f) => f.key === 'tp.p1.private_sales_gains')?.current.value).toBe('2700.00');
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
