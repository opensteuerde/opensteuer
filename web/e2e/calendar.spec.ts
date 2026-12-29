import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/** The synthetic calendar of the backend tests, where every day in it is counted by hand. */
const CALENDAR = '../pakete/app/tests/calendar-2025.ics';

async function check(page: Page, step: string) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${step} ${colorScheme}`).toEqual([]);
  }
  const body = page.locator('dialog .proposal-body');
  expect(await body.evaluate((e) => e.scrollWidth - e.clientWidth), step).toBeLessThanOrEqual(0);
  if (process.env.CALENDAR_SHOTS) await page.screenshot({ path: `${process.env.CALENDAR_SHOTS}/${step}.png` });
}

test('a calendar fills in the days at work, at home and away', async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const household = (await (await request.post('/api/households', { data: { name: 'Calendar' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      addresses: { p1: 'Beispielstraße 2, 12345 Musterstadt' },
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'tp.p1.state', value: 'BW' },
        { key: 'src.s1.gross_wage', value: '50000' },
      ],
      interview: { children: 0, seen: ['f:about:p1', 'g:job:p1', 'f:cert_a:s1', 'f:cert_b:s1'], topics: { p1: { employment: true, commute: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);

  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:commute:s1')}`);
    // The calendar is offered with the question about the days.
    await page.locator('form .actions button[type=submit]').click();
    await page.getByRole('button', { name: 'Tage aus deinem Kalender holen' }).click();
    const dialog = page.getByRole('dialog');
    const next = () => dialog.getByRole('button', { name: 'Weiter' }).click();
    const heading = (name: string) => expect(dialog.getByRole('heading', { name })).toBeVisible();
    await check(page, '1-file');
    await dialog.locator('input[type=file]').setInputFiles(CALENDAR);

    await heading('Wo arbeitest du an einem normalen Tag?');
    await next();
    await expect(dialog.getByRole('alert')).toHaveText('Bitte wähle, wo du meistens arbeitest.');
    await dialog.getByRole('button', { name: 'Im Betrieb' }).click();
    await check(page, '2-week');
    await next();

    await heading('Was war an diesen Tagen?');
    await next();
    await expect(dialog.getByRole('alert')).toHaveText('Bitte beantworte noch einen Eintrag.');
    await dialog.getByLabel('Projekt Nord').selectOption('Unterwegs');
    await check(page, '3-unclear');
    await next();

    await heading('Stimmt das so?');
    // March has 21 weekdays: 3 with the customer, 4 at home (7th, 13th, 21st and 28th), 14 without an entry.
    const march = dialog.locator('details', { has: page.getByText('März', { exact: true }) }).first();
    await expect(march.locator('summary').first()).toContainText('14 Betrieb · 4 zu Hause · 3 unterwegs');
    await march.locator('summary').first().click();
    // 10 days of leave and 2 of illness are in the calendar, 5 more are not.
    await expect(dialog.getByText('Gefunden: 12 Tage.')).toBeVisible();
    await dialog.getByLabel('Wie viele Tage Urlaub oder Krankheit fehlen im Kalender?').fill('5');
    await check(page, '4-months');
    await next();

    await heading('Hast du dort übernachtet?');
    await dialog.getByRole('group', { name: 'Für alle 3 offenen Einträge' }).getByRole('button', { name: 'Ja' }).click();
    await check(page, '5-nights');
    await next();

    await heading('Wie lange warst du weg?');
    await expect(dialog.getByLabel('Kundentermin Muster AG', { exact: true })).toHaveValue('long');
    await dialog.getByLabel('Workshop').selectOption('Kürzer, sonst im Betrieb');
    await dialog.getByLabel('Projekt Nord').selectOption('Über 8 Stunden weg');
    await check(page, '6-trips');
    await next();

    await heading('War etwas davon im Ausland?');
    await dialog.getByRole('button', { name: 'Ja' }).click();
    await dialog.getByRole('button', { name: 'Dienstreise Wien' }).click();
    await check(page, '7-abroad');
    await next();

    await heading('Bist du mit dem eigenen Auto gefahren?');
    await dialog.getByRole('button', { name: 'Ja' }).click();
    await dialog.getByLabel('Kilometer für einen Weg: Kundentermin Muster AG').fill('20');
    await check(page, '8-car');
    await next();

    await heading('Das kommt heraus');
    await check(page, '9-result');
    // Nothing is stored before the confirmation.
    const facts = async () => (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown; origin: string } | null }[];
    expect((await facts()).find((f) => f.key === 'src.s1.commuting_days')?.current ?? null).toBeNull();
    await dialog.getByRole('button', { name: 'Übernehmen' }).click();
    await expect(dialog).toBeHidden();

    // 250 working days in Baden-Württemberg less 73 with an entry less 5 days of leave, and the day of the workshop.
    await expect(page.getByLabel('An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?', { exact: true })).toHaveValue('173');
    const after = await facts();
    const current = (key: string) => after.find((f) => f.key === `src.s1.${key}`)?.current;
    expect(current('commuting_days')).toEqual({ value: '173', origin: 'user' });
    expect(current('home_office_days')).toEqual({ value: '46', origin: 'user' });
    // Whole days: 13 May, 16 and 17 September. Half: 4 with the customer, 12 and 14 May, 15 and 18 September, 4 November.
    expect(current('travel_days_full')).toEqual({ value: '3', origin: 'user' });
    expect(current('travel_days_partial')).toEqual({ value: '9', origin: 'user' });
    expect(current('travel_abroad')).toEqual({ value: true, origin: 'user' });
    // Four times there and back, 20 km each way.
    expect(current('travel_car_km')).toEqual({ value: '160', origin: 'user' });
    const topics = ((await (await request.get(`/api/assessments/${id}`)).json()) as { interview: { topics: Record<string, Record<string, boolean>> } }).interview.topics.p1;
    expect(topics).toMatchObject({ commute: true, home_office: true, travel: true });
    // No title or place of the calendar ends up in the case.
    const file = await (await request.get(`/api/assessments/${id}/export`)).text();
    for (const word of ['Muster AG', 'Industriestraße', 'Hamburg', 'Workshop']) expect(file).not.toContain(word);

    // 3 x 28 + 9 x 14 = 210 EUR for meals and 160 km x 0.30 EUR = 48 EUR; the trip abroad is left out here.
    const rest = { travel_abroad: false, travel_three_month_limit_ok: true };
    const done = await request.post(`/api/assessments/${id}/changes`, { data: { facts: Object.entries(rest).map(([name, value]) => ({ key: `src.s1.${name}`, value })) } });
    expect(done.ok(), await done.text()).toBe(true);
    const derivation = (await (await request.get(`/api/assessments/${id}/derivation/business_travel_expenses?entity=p1`)).json()) as { steps: { node: string; value: unknown }[] };
    expect(derivation.steps.find((s) => s.node === 'business_travel_expenses')?.value).toBe('258.00');

    // The same flow is offered where business trips are asked for.
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:travel:s1')}`);
    await expect(page.getByRole('button', { name: 'Tage aus deinem Kalender holen' })).toBeVisible();
    if (process.env.CALENDAR_SHOTS) await page.screenshot({ path: `${process.env.CALENDAR_SHOTS}/10-travel.png`, fullPage: true });
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
