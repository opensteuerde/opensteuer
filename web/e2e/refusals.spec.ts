import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

const EMPLOYEE: Record<string, string | boolean> = {
  'tp.a.birth_date': '1990-04-12',
  'tp.a.church_member': false,
  'tp.a.state': 'BY',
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
};

async function createCase(request: APIRequestContext, facts: Record<string, string | boolean>): Promise<number> {
  const household = (await (await request.post('/api/households', { data: { name: 'Refusals' } })).json()) as { id: number };
  const { id } = (await (
    await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2026, filing: 'single', label: 'Anna' } })
  ).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'a', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      facts: Object.entries({ ...EMPLOYEE, ...facts }).map(([key, value]) => ({ key, value })),
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  return id;
}

/** Both widths of the design check; the pictures go to REFUSAL_SHOTS if it is set. */
async function check(page: Page, name: string) {
  // Colours count when everything has come in.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const width of [360, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${width}`).toBe(0);
    const found = await new AxeBuilder({ page }).analyze();
    expect(found.violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${width}`).toEqual([]);
    if (process.env.REFUSAL_SHOTS) await page.screenshot({ path: `${process.env.REFUSAL_SHOTS}/${name}-${width}.png`, fullPage: true });
  }
}

test('a contradiction names both answers and leads to the question that solves it', async ({ page, request }) => {
  const id = await createCase(request, { 'src.s1.church_tax_withheld': '120' });
  try {
    await page.goto(`/uebersicht?fall=${id}`);
    await expect(page.getByRole('heading', { name: 'Bitte prüfe deine Angaben' })).toBeVisible();
    await expect(page.getByText('Kirchensteuer gezahlt, aber nicht in der Kirche')).toBeVisible();
    await check(page, 'contradiction-dashboard');

    await page.goto(`/fall/${id}/warum/balance`);
    await expect(page.getByText('Kirchensteuer gezahlt, aber nicht in der Kirche')).toBeVisible();
    await check(page, 'contradiction-why');

    await page.goto(`/fall/${id}/los?s=summary`);
    await expect(page.getByRole('heading', { level: 1, name: 'Bitte prüfe deine Angaben' })).toBeVisible();
    await check(page, 'contradiction-result');

    await page.getByRole('link', { name: /Zur Angabe/ }).click();
    await expect(page).toHaveURL(/frage=tp\.a\.church_member/);
    const panel = page.getByRole('complementary').getByText('Kirchensteuer gezahlt, aber nicht in der Kirche');
    await expect(panel).toBeVisible();
    await check(page, 'contradiction-step');
    await page.locator('[data-field="tp.a.church_member"]').getByRole('button', { name: 'Ja' }).click();
    // The yes brings the next question onto the same page.
    await page.locator('[data-field="tp.a.church_denomination"]').getByRole('button', { name: /^Evangelisch/i }).click();
    await page.getByRole('main').getByRole('button', { name: /^Weiter/ }).click();
    await expect(panel).toBeHidden();
    // The amount withheld now fits, so the engine goes on to what it needs next.
    const result = (await (await request.get(`/api/assessments/${id}/result`)).json()) as { unsupported: unknown[] };
    expect(result.unsupported).toEqual([]);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});

test('a case without a rule says so in German and offers a way out', async ({ page, request }) => {
  const id = await createCase(request, { 'hh.foreign_tax_paid': '10' });
  try {
    await page.goto(`/uebersicht?fall=${id}`);
    await expect(page.getByRole('heading', { name: 'Das kann opensteuer noch nicht rechnen' })).toBeVisible();
    await expect(page.getByText('Steuer aus einem anderen Land, aber kein Geld von dort')).toBeVisible();
    await check(page, 'uncomputable-dashboard');

    await page.goto(`/fall/${id}/los?s=summary`);
    await expect(page.getByRole('heading', { level: 1, name: 'Das kann opensteuer noch nicht rechnen.' })).toBeVisible();
    await expect(page.getByRole('main')).toContainText('Trag hier 0 € ein');
    await expect(page.getByRole('main')).not.toContainText(/not supported|foreign tax/i);
    await check(page, 'uncomputable-result');
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
