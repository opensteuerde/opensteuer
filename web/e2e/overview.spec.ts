import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import example from '../src/landing/example.json' with { type: 'json' };

// The synthetic case of the landing page, entered through the API.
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
  'src.s1.commuting_km': '24',
  'src.s1.commuting_days': '190',
  'src.s1.commuting_own_car': true,
  'src.s1.home_office_days': '30',
  'hh.donations': '250',
  'hh.craftsmen_labour': '1180',
};

async function createCase(request: APIRequestContext): Promise<number> {
  const household = (await (await request.post('/api/households', { data: { name: 'Overview' } })).json()) as { id: number };
  const { id } = (await (
    await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2026, filing: 'single', label: 'Anna' } })
  ).json()) as { id: number };
  for (const data of [
    { kind: 'taxpayer', id: 'a', label: 'Anna' },
    { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment' },
  ]) {
    expect((await request.post(`/api/assessments/${id}/entities`, { data })).ok()).toBe(true);
  }
  for (const [key, value] of Object.entries(FACTS)) {
    expect((await request.put(`/api/assessments/${id}/facts/${key}`, { data: { value } })).ok()).toBe(true);
  }
  return id;
}

async function expectAccessible(page: Page) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 900 });
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const found = await new AxeBuilder({ page }).analyze();
      expect(found.violations, `${width} ${colorScheme}: ${JSON.stringify(found.violations.map((v) => [v.id, v.nodes[0]?.target]))}`).toEqual([]);
    }
  }
}

async function expectNoSidewaysScroll(page: Page) {
  for (const width of [360, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `width ${width}`).toBe(0);
  }
}

/** Tabs forward until the element has the focus. */
async function tabTo(page: Page, target: ReturnType<Page['locator']>) {
  for (let i = 0; i < 60; i += 1) {
    await page.keyboard.press('Tab');
    if (await target.evaluate((el) => el === document.activeElement)) return;
  }
  throw new Error('not reachable with the keyboard');
}

test('landing page: a tile works by keyboard and the page leads to the first question', async ({ page }) => {
  // Otherwise tiles tick themselves for the first seconds.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Mach deine Steuererklärung kostenlos selbst');
  await tabTo(page, page.getByRole('button', { name: /^Spenden/ }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status')).toContainText('545,00 €');
  await expectAccessible(page);
  await expectNoSidewaysScroll(page);
  await page.getByRole('link', { name: 'Jetzt starten' }).first().click();
  await expect(page).toHaveURL(/\/start$/);
});

test('dashboard: the chain of a finished case, accessible at every width', async ({ page, request }) => {
  const id = await createCase(request);
  try {
    await page.goto('/');
    await expect(page).toHaveURL(/\/uebersicht$/);
    await expect(page.getByTestId('result')).toHaveText('1.709,00 €');
    // The browser shows exactly what the landing page shows for the same case.
    const shown = await page.locator('.lg-line').evaluateAll((lines) => lines.map((l) => l.getAttribute('data-amount')));
    expect(shown).toEqual(example.steps.map((s) => s.amount));
    await page.getByText('So wurde gerechnet').click();
    await page.getByRole('button', { name: /Lohn minus Ausgaben für den Job/ }).click();
    const panel = page.getByRole('complementary', { name: 'Woher der Betrag kommt' });
    await panel.getByRole('button', { name: /Ausgaben für den Job/ }).click();
    await expect(panel.getByRole('heading', { name: 'Ausgaben für den Job' })).toBeFocused();
    await expect(panel.getByRole('link', { name: 'Alle Schritte ansehen' })).toHaveAttribute('href', `/fall/${id}/warum/work_expenses?entity=a`);
    await expectAccessible(page);
    await expectNoSidewaysScroll(page);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
