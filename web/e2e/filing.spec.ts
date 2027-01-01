import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const FACTS: Record<string, string | boolean> = {
  'tp.a.birth_date': '1985-04-12',
  'tp.a.church_member': false,
  'tp.a.health_cost_support': true,
  'src.s1.gross_wage': '48250.60',
  'src.s1.wage_tax': '681.23',
  'src.s1.solidarity_withheld': '0',
  'src.s1.church_tax_withheld': '0',
  'src.s1.tax_class': '1',
  'src.s1.pension_employee': '4487.31',
  'src.s1.pension_employer': '4487.31',
  'src.s1.health_employee': '4125.42',
  'src.s1.health_sick_pay': true,
  'src.s1.care_employee': '900.10',
  'src.s1.unemployment_employee': '627.26',
};

/** Both widths, light and dark, on the page as it is. */
async function check(page: Page, name: string) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    await page.reload();
    await expect(page.locator('h1')).toBeVisible();
    for (const width of [360, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${width}`).toBe(0);
      const found = await new AxeBuilder({ page }).analyze();
      expect(found.violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${width} ${colorScheme}`).toEqual([]);
    }
  }
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
}

test('from the result to the notice', async ({ page, request }) => {
  const household = (await (await request.post('/api/households', { data: { name: 'Filing' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Mara' } })).json()) as { id: number };
  try {
    const stored = await request.post(`/api/assessments/${id}/changes`, {
      data: {
        add: [
          { kind: 'taxpayer', id: 'a', label: 'Mara' },
          { kind: 'source', id: 's1', taxpayer_id: 'a', source_kind: 'employment', label: 'Muster GmbH' },
        ],
        facts: Object.entries(FACTS).map(([key, value]) => ({ key, value })),
      },
    });
    expect(stored.ok(), await stored.text()).toBe(true);

    await page.goto(`/fall/${id}/formular`);
    await page.getByRole('link', { name: 'Abgeben' }).click();
    // The withheld tax has lost a digit: named, corrected right there, and the others are confirmed.
    await expect(page.getByRole('heading', { name: 'Erst noch ein Blick auf 3 Zahlen' })).toBeVisible();
    await check(page, 'look');
    await page.getByRole('link', { name: 'Zahlen ansehen' }).click();
    await expect(page.getByRole('heading', { name: 'Bruttoarbeitslohn' })).toBeVisible();
    await expect(page.getByText(/passen kaum zusammen/)).toBeVisible();
    await check(page, 'value');
    await page.getByRole('button', { name: 'Stimmt' }).click();
    await expect(page.getByRole('heading', { name: 'Lohnsteuer', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Ändern' }).click();
    await page.getByLabel('Richtiger Wert').fill('6.812,33');
    await page.getByRole('button', { name: 'Speichern' }).click();
    await expect(page.getByRole('heading', { name: /kasse$/ })).toBeVisible();
    await page.getByRole('button', { name: 'Stimmt' }).click();
    await expect(page.getByRole('heading', { name: 'Alles verglichen' })).toBeVisible();
    await check(page, 'looked');
    await page.getByRole('link', { name: 'Weiter zum Abgeben' }).click();
    await expect(page.getByRole('heading', { name: 'Wie willst du abgeben?' })).toBeVisible();
    await check(page, 'choice');
    const download = page.waitForEvent('download');
    await page.getByRole('link', { name: /Alle Werte als PDF/ }).click();
    expect((await download).suggestedFilename()).toBe('Steuererklaerung-2025.pdf');

    await page.getByRole('link', { name: /Online mit Mein ELSTER/ }).click();
    await page.getByRole('button', { name: 'Ja' }).click();
    await page.getByRole('link', { name: 'Weiter' }).click();
    await expect(page.getByText('Anlage Vorsorgeaufwand')).toBeVisible();
    await check(page, 'form');
    await page.getByRole('link', { name: 'Weiter' }).click();
    await expect(page.getByRole('heading', { name: 'Hauptvordruck ESt 1 A' })).toBeVisible();
    await check(page, 'values');
    for (const next = page.getByRole('link', { name: /^Weiter: / }); await next.isVisible(); ) {
      const form = page.getByRole('heading', { level: 1 });
      const before = await form.innerText();
      await next.click();
      // The address changes before the page does; the last form has no such link any more.
      await expect(form).not.toHaveText(before);
    }
    await page.getByRole('link', { name: 'Alles eingetragen' }).click();
    await check(page, 'send');
    await page.getByRole('button', { name: 'Ja, abgeschickt' }).click();
    await expect(page.getByRole('heading', { name: 'Geschafft, Mara' })).toBeVisible();
    await check(page, 'sent');

    // Changes are asked first.
    await page.getByRole('button', { name: 'Angaben ändern' }).click();
    await expect(page.getByRole('heading', { name: 'Schon abgegeben' })).toBeVisible();
    await check(page, 'locked');
    await page.getByRole('link', { name: 'Zum Stand der Abgabe' }).click();

    await page.getByRole('link', { name: 'Bescheid ist da' }).click();
    const today = await page.evaluate(() => new Intl.DateTimeFormat('sv').format(new Date()));
    await page.getByLabel('Datum des Bescheids').fill(today);
    await page.getByLabel('Betrag', { exact: true }).fill('100');
    await page.getByLabel('Zu versteuerndes Einkommen').fill('40.000');
    await check(page, 'notice');
    await page.getByLabel('Datum des Bescheids').fill(today);
    await page.getByLabel('Betrag', { exact: true }).fill('100');
    await page.getByLabel('Zu versteuerndes Einkommen').fill('40.000');
    await page.getByRole('button', { name: 'Vergleichen' }).click();
    await expect(page.getByRole('heading', { name: '2 Zahlen sind anders' })).toBeVisible();
    await expect(page.getByText(/Einspruch ist bis \d\d\.\d\d\.\d{4} möglich/)).toBeVisible();
    await check(page, 'compare');
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
