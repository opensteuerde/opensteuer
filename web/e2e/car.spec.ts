import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

/** The synthetic calendar of the backend tests. */
const CALENDAR = '../pakete/app/tests/calendar-2025.ics';

async function look(page: Page, name: string) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    for (const width of [390, 1280]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 860 });
      await page.evaluate(() => window.scrollTo(0, 0));
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), `${name} ${width}`).toBeLessThanOrEqual(0);
      if (process.env.CAR_SHOTS) await page.screenshot({ path: `${process.env.CAR_SHOTS}/${name}-${width}-${colorScheme}.png`, fullPage: true });
    }
    // The pictures are for looking at; the rules are checked in a run of their own.
    if (process.env.CAR_SHOTS) continue;
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${colorScheme}`).toEqual([]);
  }
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
}

async function newCase(request: APIRequestContext): Promise<number> {
  const household = (await (await request.post('/api/households', { data: { name: 'Car' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'tp.p1.church_member', value: false },
        { key: 'tp.p1.health_cost_support', value: true },
        { key: 'tp.p1.state', value: 'BW' },
        { key: 'src.s1.gross_wage', value: '60000' },
        { key: 'src.s1.wage_tax', value: '13000' },
        { key: 'src.s1.tax_class', value: '1' },
        { key: 'src.s1.business_travel', value: true },
      ],
      interview: { children: 0, seen: ['f:about:p1', 'g:job:p1', 'f:cert_a:s1', 'f:cert_b:s1'], topics: { p1: { employment: true, travel: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  return id;
}

test('few trips with a company car lower the tax, with a list for the tax office', async ({ page, request }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 390, height: 844 });
  const id = await newCase(request);
  const button = (name: string | RegExp) => page.getByRole('button', { name, exact: typeof name === 'string' });
  const go = () => page.locator('form .actions button[type=submit]').click();
  const asks = (text: string | RegExp) => expect(page.locator('.row--large, h1').getByText(text).first()).toBeVisible();
  const facts = async () => {
    const all = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown } | null }[];
    return Object.fromEntries(all.flatMap((f) => (f.current ? [[f.key, f.current.value]] : [])));
  };
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:company_car:s1')}`);
    await asks('Hattest du 2025 einen Firmenwagen?');
    await look(page, '1-question');
    await button('Ja').click();
    await asks(/Was steht auf deiner Gehaltsabrechnung/);
    await look(page, '2-payslip');

    // Without the amounts of the employer there is a tip and no number.
    await button('Das finde ich nicht').click();
    await expect(page.getByText('Frag deine Firma nach den Beträgen')).toBeVisible();
    await expect(page.locator('.car-panel')).not.toContainText('€');
    await look(page, '3-tip');
    await page.locator('[data-answered="src.s1.company_car_method"]').click();
    await button(/0,03 %/).click();
    await asks(/Hast du die Gehaltsabrechnungen/);
    await button('Ja').click();
    // An answer was changed, so the step stays until the person goes on.
    await expect(page.locator('.car-panel')).toHaveCount(0);
    await go();
    await asks(/laut Vertrag selbst etwas/);
    await button('Nein').click();
    await asks(/Trifft davon etwas/);
    await look(page, '4-special');
    await button('Nichts davon').click();
    await asks(/Wie viele verschiedene Monatsbeträge/);
    await page.getByRole('textbox').fill('1');
    await go();

    // List price 40,000 EUR, 20 km: 400.00 and 240.00 a month.
    for (const [question, month] of [[/Ab welchem Monat/, 'Januar'], [/Bis zu welchem Monat/, 'Dezember']] as const) {
      await asks(question);
      await button(month).click();
    }
    for (const [question, value] of [[/für private Fahrten/, '400'], [/für den Weg zur Arbeit drauf/, '240']] as const) {
      await asks(question);
      if (value === '400') await look(page, '5-amount');
      await page.locator('.row--large').getByRole('textbox').fill(value);
      await go();
    }

    await asks(/An welchen Tagen bist du/);
    await look(page, '6-days-empty');
    await button('Di (Dienstag)').click();
    await expect(page.locator('.car-saves strong')).toBeVisible();
    await look(page, '7-days');
    await button(/^Dienstag, 7\. Januar/).click();
    // Of 52 Tuesdays none is a holiday in Baden-Württemberg, one was taken away.
    await expect(page.getByText('51 Tage im Jahr')).toBeVisible();
    // 2,880 EUR less 51 x 16 EUR.
    await expect(page.locator('.car-panel')).toContainText(/Dein Lohn sinkt um 2\.064,00/);

    // The calendar marks the days at the office instead.
    await button('Tage aus deinem Kalender holen').click();
    const dialog = page.getByRole('dialog');
    await dialog.locator('input[type=file]').setInputFiles(CALENDAR);
    const next = () => dialog.getByRole('button', { name: 'Weiter' }).click();
    await dialog.getByRole('button', { name: 'Im Betrieb' }).click();
    await next();
    await dialog.getByLabel('Projekt Nord').selectOption('Unterwegs');
    await next();
    await expect(dialog.getByRole('heading', { name: 'Stimmt das so?' })).toBeVisible();
    await next();
    await dialog.getByRole('group', { name: 'Für alle 3 offenen Einträge' }).getByRole('button', { name: 'Ja' }).click();
    await next();
    await dialog.getByLabel('Workshop').selectOption('Kürzer, sonst im Betrieb');
    await dialog.getByLabel('Projekt Nord').selectOption('Über 8 Stunden weg');
    await next();
    // Countries and the own car do not matter here. 250 working days less 73 with an entry, and the day of the workshop.
    await expect(dialog.getByRole('definition')).toHaveText('178');
    await dialog.getByRole('button', { name: 'Übernehmen' }).click();
    await expect(page.getByText('178 Tage im Jahr')).toBeVisible();
    // 2,880 EUR less 178 x 16 EUR: with nearly 15 trips a month there is little to gain.
    await expect(page.locator('.car-panel')).toContainText(/Dein Lohn sinkt um 32,00/);
    await page.reload();

    await button('Di (Dienstag)').click();
    await button(/^Dienstag, 7\. Januar/).click();
    await button('Rechnung fürs Finanzamt ansehen').click();
    await expect(page.getByRole('heading', { name: 'Firmenwagen 2025: geldwerter Vorteil' })).toBeVisible();
    await expect(page.locator('tfoot')).toContainText('2.064,00');
    await expect(page.getByText('Fahrten zur ersten Tätigkeitsstätte (51)')).toBeVisible();
    await look(page, '8-print');
    expect(String((await facts())['src.s1.company_car_days']).split(',')).toHaveLength(51);

    // The trips know the answer and do not ask again.
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:travel:s1')}`);
    await button(/^Tage antippen/).click();
    await expect(page.getByRole('heading', { name: 'Wann warst du unterwegs?' })).toBeVisible();
    await expect(page.getByText('Mit Firmenwagen')).toBeVisible();
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
