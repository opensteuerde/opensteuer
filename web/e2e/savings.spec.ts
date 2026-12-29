import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { absMoney, formatMoney } from '../src/money';

const FACTS: Record<string, string | boolean> = {
  'tp.a.birth_date': '1990-04-12',
  'tp.a.church_member': false,
  'tp.a.health_cost_support': true,
  'src.s1.gross_wage': '51266',
  'src.s1.wage_tax': '8400',
  'src.s1.solidarity_withheld': '0',
  'src.s1.tax_class': '1',
  'src.s1.pension_employee': '4767.74',
  'src.s1.pension_employer': '4767.74',
  'src.s1.health_employee': '4485.78',
  'src.s1.care_employee': '922.79',
  'src.s1.unemployment_employee': '666.46',
  'src.s1.health_sick_pay': true,
  'src.s1.employer_subsidy': false,
  'src.s1.company_car': false,
  'src.s1.other_work_expenses': '800',
};

/** An invented employee who has answered every tile with no. */
async function finishedCase(request: APIRequestContext): Promise<number> {
  const post = async (path: string, data: unknown) => {
    const response = await request.post(`/api${path}`, { data });
    expect(response.ok(), path).toBe(true);
    return (await response.json()) as { id: number };
  };
  const household = await post('/households', { name: 'Savings' });
  const { id } = await post(`/households/${household.id}/assessments`, { year: 2026, filing: 'single', label: 'Anna' });
  await post(`/assessments/${id}/entities`, { kind: 'taxpayer', id: 'a', label: 'Anna' });
  await post(`/assessments/${id}/entities`, { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment', label: 'Muster GmbH' });
  await post(`/assessments/${id}/changes`, { facts: Object.entries(FACTS).map(([key, value]) => ({ key, value })) });
  const { topics } = (await (await request.get('/api/catalogue/2026')).json()) as { topics: { id: string }[] };
  const none = Object.fromEntries(topics.map((topic) => [topic.id, false]));
  expect((await request.patch(`/api/assessments/${id}`, { data: { interview: { topics: { a: none, hh: none } } } })).ok()).toBe(true);
  return id;
}

const total = async (request: APIRequestContext, id: number) => ((await (await request.get(`/api/assessments/${id}/result`)).json()) as { balance: { total: string } }).balance.total;

async function expectAccessible(page: Page) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBe(0);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const found = await new AxeBuilder({ page }).analyze();
      expect(found.violations, `${width} ${colorScheme}: ${JSON.stringify(found.violations.map((v) => [v.id, v.nodes[0]?.target]))}`).toEqual([]);
    }
  }
}

test('a tip leads to its step, raises the refund and shows the difference', async ({ page, request }) => {
  const id = await finishedCase(request);
  await page.goto(`/uebersicht?fall=${id}`);
  await expect(page.getByRole('region', { name: 'Hast du noch etwas vergessen?' }).getByRole('listitem')).toHaveCount(3);
  await page.getByRole('link', { name: 'Alle Tipps ansehen' }).click();

  const tips = page.getByRole('region', { name: 'Noch möglich für 2026' });
  const craftsmen = tips.getByRole('link', { name: /^Handwerker zu Hause/ });
  await expect(craftsmen).toContainText('20 € zurück');
  await expect(page.getByText('800 € von 1.230 €')).toBeVisible();
  await expectAccessible(page);

  // Put away, kept after a reload, and brought back.
  await tips.getByRole('button', { name: 'Passt nicht: Deine Nebenkosten-Abrechnung' }).click();
  await expect(tips.getByText('1 Tipp weggelegt.')).toBeVisible();
  await page.reload();
  await expect(tips.getByText('1 Tipp weggelegt.')).toBeVisible();
  await expect(tips.getByRole('link', { name: /^Deine Nebenkosten/ })).toHaveCount(0);
  await tips.getByRole('button', { name: 'Wieder zeigen' }).click();
  await expect(tips.getByRole('link', { name: /^Deine Nebenkosten/ })).toBeVisible();

  const before = await total(request, id);
  await craftsmen.click();
  await expect(page.getByRole('main').getByRole('button', { name: /^Handwerker/ })).toHaveAttribute('aria-pressed', 'true');
  await page.locator('.primary').click();
  await page.getByRole('main').getByRole('button', { name: /^Maler/ }).click();
  await page.locator('.primary').click();
  await page.locator('.pick-lines').getByLabel('Maler', { exact: true }).fill('1000');
  for (let i = 0; i < 6 && !page.url().endsWith('/sparen'); i++) {
    const address = page.url();
    await page.locator('.primary').click();
    await page.waitForURL((url) => url.href !== address);
  }
  const after = await total(request, id);
  expect(Number(before) - Number(after)).toBe(200);
  const change = page.getByRole('main').getByRole('status').first();
  await expect(change).toContainText(`${formatMoney(absMoney('200.00'))} mehr für dich`);
  await expect(change).toContainText('durch „Handwerker zu Hause“');
  await page.reload();
  await expect(page.getByText('800 € von 1.230 €')).toBeVisible();
  await expect(page.getByText('mehr für dich')).toHaveCount(0);
  await page.getByRole('main').getByRole('link', { name: 'Zum Ergebnis' }).last().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Dein Ergebnis');
});
