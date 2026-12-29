import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const FACTS: Record<string, string | boolean> = {
  'tp.a.birth_date': '1985-04-12',
  'tp.a.church_member': true,
  'tp.a.church_denomination': 'rk',
  'tp.a.state': 'BY',
  'tp.a.health_cost_support': true,
  'tp.a.cap_other': '2000.90',
  'tp.a.capital_tax_withheld': '500.22',
  'tp.b.birth_date': '1987-09-30',
  'tp.b.church_member': false,
  'tp.b.state': 'BY',
  'src.s1.gross_wage': '48250.75',
  'src.s1.wage_tax': '6812.33',
  'src.s1.solidarity_withheld': '0',
  'src.s1.church_tax_withheld': '545.10',
  'src.s1.tax_class': '4',
  'src.s1.pension_employee': '4487.32',
  'src.s1.pension_employer': '4487.32',
  'src.s1.health_employee': '4125.44',
  'src.s1.care_employee': '900.10',
  'src.s1.unemployment_employee': '627.26',
  'src.s1.union_fees': '120.50',
  'src.s1.commuting_days': '210',
  'src.s1.commuting_km': '28',
  'src.s1.commuting_own_car': true,
};

/** Both widths of the design check; the pictures go to FORM_SHOTS if it is set. */
async function check(page: Page, name: string) {
  for (const width of [360, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${width}`).toBe(0);
    const found = await new AxeBuilder({ page }).analyze();
    expect(found.violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${width}`).toEqual([]);
    if (process.env.FORM_SHOTS) {
      await page.screenshot({ path: `${process.env.FORM_SHOTS}/${name}-${width}.png` });
      await page.screenshot({ path: `${process.env.FORM_SHOTS}/${name}-${width}-full.png`, fullPage: true });
    }
  }
}

test('the official lines can be copied and ticked off, and the ticks stay', async ({ page, request, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  const household = (await (await request.post('/api/households', { data: { name: 'Forms' } })).json()) as { id: number };
  const ids: number[] = [];
  const create = async (year: number) => {
    const response = await request.post(`/api/households/${household.id}/assessments`, { data: { year, filing: 'joint', label: 'Alex und Kim' } });
    const { id } = (await response.json()) as { id: number };
    ids.push(id);
    const stored = await request.post(`/api/assessments/${id}/changes`, {
      data: {
        add: [
          { kind: 'taxpayer', id: 'a', label: 'Alex' },
          { kind: 'taxpayer', id: 'b', label: 'Kim' },
          { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment', label: 'Muster GmbH' },
        ],
        facts: Object.entries(FACTS).map(([key, value]) => ({ key, value })),
      },
    });
    expect(stored.ok(), await stored.text()).toBe(true);
    return id;
  };
  try {
    const id = await create(2025);
    await page.goto(`/fall/${id}/formular`);
    const needed = page.getByRole('navigation', { name: 'Diese brauchst du' });
    for (const name of ['Hauptvordruck ESt 1 A', 'Anlage Vorsorgeaufwand', 'Anlage N, Alex', 'Anlage KAP, Alex']) {
      await expect(needed.getByRole('link', { name })).toBeVisible();
    }
    const wages = page.getByRole('listitem').filter({ hasText: 'Bruttoarbeitslohn' });
    await expect(wages).toContainText('Zeile 5 · Kz 110');
    await wages.getByRole('button', { name: /kopieren/ }).click();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('48250');

    const saved = page.waitForResponse((r) => r.request().method() === 'PATCH');
    await wages.getByRole('button', { name: /eingetragen/ }).click();
    expect((await saved).ok()).toBe(true);
    await page.reload();
    await expect(wages.getByRole('button', { name: /eingetragen/ })).toHaveAttribute('aria-pressed', 'true');
    await check(page, 'forms-2025');
    // Loaded anew, so that no colour is still on its way from light to dark.
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.reload();
    await expect(wages).toBeVisible();
    await check(page, 'forms-2025-dark');
    await page.emulateMedia({ colorScheme: 'light' });

    await page.goto(`/fall/${await create(2026)}/formular`);
    await expect(page.getByText('Die amtlichen Formulare für 2026 gibt es noch nicht')).toBeVisible();
    await check(page, 'forms-2026');
  } finally {
    for (const id of ids) await request.delete(`/api/assessments/${id}`);
  }
});
