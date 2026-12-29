import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { formatMoney } from '../src/money';

const FACTS: Record<string, string | boolean> = {
  'tp.p1.birth_date': '1990-04-12',
  'tp.p1.church_member': false,
  'tp.p1.health_cost_support': true,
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
};

async function newCase(request: APIRequestContext, facts: Record<string, string | boolean>): Promise<number> {
  const post = async (path: string, data: unknown) => {
    const response = await request.post(`/api${path}`, { data });
    expect(response.ok(), path).toBe(true);
    return (await response.json()) as { id: number };
  };
  const household = await post('/households', { name: 'Year' });
  const { id } = await post(`/households/${household.id}/assessments`, { year: 2025, filing: 'single', label: 'Anna' });
  await post(`/assessments/${id}/entities`, { kind: 'taxpayer', id: 'p1', label: 'Anna' });
  await post(`/assessments/${id}/entities`, { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' });
  await post(`/assessments/${id}/changes`, { facts: Object.entries(facts).map(([key, value]) => ({ key, value })) });
  return id;
}

async function expectAccessible(page: Page) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBe(0);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const found = await new AxeBuilder({ page }).analyze();
      expect(found.violations.map((v) => `${width} ${colorScheme} ${v.id}: ${v.nodes[0]?.target}`)).toEqual([]);
    }
  }
}

test('one sentence answers every area, and only what was chosen is asked', async ({ page, request }) => {
  const id = await newCase(request, FACTS);
  await page.goto(`/fall/${id}/jahr`);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Was war 2025 bei dir los?');
  await page.getByLabel('Oder in einem Satz').fill('Ich habe gespendet, aber war nie im Homeoffice');
  await page.getByRole('button', { name: 'Ankreuzen' }).click();
  await expect(page.getByRole('button', { name: /^Gespendet/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('button', { name: /^Homeoffice/ })).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByText('1 Punkt angekreuzt')).toBeVisible();
  await expectAccessible(page);
  await page.getByRole('button', { name: /^Weiter mit/ }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Wem hast du Geld gespendet?');
  await page.getByRole('main').locator('input').first().fill('240');
  // Nothing else is open: after the donation comes what could still save taxes, then the result.
  for (let i = 0; i < 6 && !page.url().endsWith('/sparen'); i++) {
    await page.locator('.primary').click();
    await page.waitForTimeout(400);
  }
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Hattest du auch so etwas?');
  await expect(page.getByText('Noch 6 Tipps')).toBeVisible();
  await page.getByRole('button', { name: 'Passt nicht' }).click();
  await expect(page.getByText('Noch 5 Tipps')).toBeVisible();
  await expectAccessible(page);
  await page.getByRole('link', { name: 'Zum Ergebnis' }).click();
  const receipt = page.getByRole('region', { name: 'Das bringen deine Ausgaben' });
  const earned = (await (await request.get(`/api/assessments/${id}/earned`)).json()) as { total: string; parts: unknown[] };
  expect(earned.parts).toHaveLength(1);
  await expect(receipt).toContainText(formatMoney(earned.total));
  await expectAccessible(page);
});
