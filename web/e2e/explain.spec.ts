import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

async function expectGood(page: Page) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `width ${width}`).toBe(0);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const found = await new AxeBuilder({ page }).analyze();
      expect(found.violations, `${width} ${colorScheme}: ${JSON.stringify(found.violations.map((v) => [v.id, v.nodes[0]?.target]))}`).toEqual([]);
    }
  }
}

test('the first start asks once to confirm the disclaimer', async ({ page }) => {
  let confirmed = false;
  await page.route('**/api/disclaimer', async (route) => {
    if (route.request().method() === 'POST') confirmed = true;
    const answer = (await (await route.fetch()).json()) as object;
    await route.fulfill({ json: { ...answer, confirmed } });
  });
  await page.goto('/uebersicht');
  await expect(page.getByRole('heading', { level: 1, name: 'Bevor du anfängst' })).toBeFocused();
  await expect(page.getByText('ersetzt keine Steuerberatung')).toBeVisible();
  await expectGood(page);
  await page.getByRole('button', { name: 'Verstanden, weiter' }).click();
  await expect(page.getByRole('link', { name: 'Begriffe' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('link', { name: 'Begriffe' })).toBeVisible();
});

test('terms: search, open, move the picture, follow a word and go back', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/begriffe');
  await page.getByLabel('Wort suchen').fill('handwerker');
  await expect(page.getByRole('link', { name: /Haushaltsnahe Dienstleistungen/ })).toBeVisible();
  await expectGood(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/begriffe?wort=marginal_rate');
  await expect(page.getByRole('heading', { name: 'Grenzsteuersatz' })).toBeFocused();
  const slider = page.getByRole('slider', { name: 'Zu versteuerndes Einkommen im Jahr' });
  await slider.focus();
  await page.keyboard.press('Home');
  await expect(page.getByText('Bei diesem Einkommen zahlst du keine Steuer.')).toBeVisible();
  await page.keyboard.press('End');
  await expect(page.getByText('bekommst du etwa 42 € zurück')).toBeVisible();
  await expectGood(page);
  await page.goto('/begriffe?wort=taxable_income');
  await page.getByRole('button', { name: '75.000 €' }).click();
  await expectGood(page);
  await page.getByRole('button', { name: 'Steuerbescheid' }).click();
  await expect(page.getByRole('heading', { name: 'Steuerbescheid' })).toBeFocused();
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'Zu versteuerndes Einkommen' })).toBeVisible();
  await page.goto('/begriffe?wort=work_expenses');
  await page.getByRole('slider').fill('50');
  await expect(page.getByText('mehr als ohne Belege')).toBeVisible();
  await expectGood(page);
});

test('a question opens its explanation by keyboard and gets the focus back', async ({ page, request }) => {
  const household = (await (await request.post('/api/households', { data: { name: 'Explain' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  try {
    for (const data of [
      { kind: 'taxpayer', id: 'a', label: 'Anna' },
      { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment' },
    ]) {
      expect((await request.post(`/api/assessments/${id}/entities`, { data })).ok()).toBe(true);
    }
    expect((await request.put(`/api/assessments/${id}/facts/src.s1.commuting_km`, { data: { value: '24' } })).ok()).toBe(true);
    await page.goto(`/fall/${id}/los?frage=src.s1.commuting_km`);
    await page.locator('.help-toggle').first().click();
    const opener = page.getByRole('button', { name: 'Einfach erklärt: Entfernungspauschale' });
    await opener.focus();
    await page.keyboard.press('Enter');
    const sheet = page.getByRole('dialog', { name: 'Entfernungspauschale' });
    await expect(sheet.getByRole('heading', { name: 'Entfernungspauschale' })).toBeFocused();
    await expectGood(page);
    await sheet.getByRole('button', { name: 'Pauschbetrag' }).click();
    await page.getByRole('button', { name: 'Zurück' }).last().click();
    await expect(sheet).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(sheet).toBeHidden();
    await expect(opener).toBeFocused();
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
