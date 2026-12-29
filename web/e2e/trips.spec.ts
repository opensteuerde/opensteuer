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
      if (process.env.TRIPS_SHOTS) await page.screenshot({ path: `${process.env.TRIPS_SHOTS}/${name}-${width}-${colorScheme}.png`, fullPage: true });
    }
    // The pictures are for looking at; the rules are checked in a run of their own.
    if (process.env.TRIPS_SHOTS) continue;
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${colorScheme}`).toEqual([]);
  }
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
}

async function newCase(request: APIRequestContext): Promise<number> {
  const household = (await (await request.post('/api/households', { data: { name: 'Trips' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'tp.p1.state', value: 'BW' },
        { key: 'src.s1.gross_wage', value: '50000' },
        { key: 'src.s1.business_travel', value: true },
      ],
      interview: { children: 0, seen: ['f:about:p1', 'g:job:p1', 'f:cert_a:s1', 'f:cert_b:s1'], topics: { p1: { employment: true, travel: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  return id;
}

test('business trips are entered one by one and give the yearly figures', async ({ page, request }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const id = await newCase(request);
  const button = (name: string | RegExp) => page.getByRole('button', { name, exact: true });
  const next = () => page.getByRole('button', { name: 'Weiter', exact: true }).click();
  const heading = (name: string | RegExp) => expect(page.getByRole('heading', { name })).toBeVisible();
  const facts = async () => {
    const all = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown } | null }[];
    return Object.fromEntries(all.flatMap((f) => (f.current && f.key.startsWith('src.s1.t') ? [[f.key.slice(7), f.current.value]] : [])));
  };
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:travel:s1')}`);
    await heading('Wie willst du deine Reisen eintragen?');
    await look(page, '1-way');
    await button(/^Tage antippen/).click();

    // Tuesday to Thursday: two small allowances and one full one. Two taps, no times.
    await heading('Wann warst du unterwegs?');
    await button('Monat vor').click();
    await button('Monat vor').click();
    await button(/^Dienstag, 4\. März/).click();
    await expect(page.getByRole('group', { name: 'Mit Fahrt länger als 8 Stunden weg?' })).toBeVisible();
    await look(page, '2-one-day');
    await button(/^Donnerstag, 6\. März/).click();
    await expect(page.getByText('4. bis 6. März: 3 Tage, 2 Nächte')).toBeVisible();
    await expect(page.getByText(/2 An- und Abreisetage, 1 ganzer Tag/)).toBeVisible();
    await look(page, '3-when');
    await next();
    await heading('Wohin ging es?');
    await page.getByLabel('Wo warst du?').fill('Kassel, Messe');
    await page.getByLabel('Wofür?').fill('Aufbau');
    await look(page, '3b-where');
    await next();
    await heading('Trifft etwas davon zu?');
    await look(page, '4-costs-none');
    await button(/^Mit dem eigenen Auto/).click();
    await page.getByLabel('Kilometer mit dem eigenen Auto').fill('240');
    await page.getByRole('group', { name: 'Hattest du auch einen Firmenwagen?' }).getByRole('button', { name: 'Ja' }).click();
    await expect(page.getByText(/zählen dann meistens nicht/)).toBeVisible();
    await button(/Der Firmenwagen war nicht da/).click();
    await button(/^Hotel bezahlt/).click();
    await page.getByLabel('Hotel', { exact: true }).fill('189,50');
    await button(/^Essen vom Arbeitgeber/).click();
    await button('Frühstück, Jeden Tag').click();
    // 56 EUR less 2 x 5.60 EUR, 240 km x 0.30 EUR and the hotel.
    await expect(page.locator('.trips-sum strong')).toHaveText(/306,30/);
    await look(page, '4-costs');
    await button('Speichern und noch eine').click();

    await expect(page.getByText(/^Gespeichert: 306,30/)).toBeVisible();
    await button('Monat vor').click();
    await button('Monat vor').click();
    await button(/^Montag, 12\. Mai/).click();
    await button(/^Dienstag, 13\. Mai/).click();
    await next();
    await page.getByLabel('Wo warst du?').fill('Wien, Kunde Muster');
    await button('Ausland').click();
    await page.getByLabel('Land', { exact: true }).selectOption({ label: 'Österreich' });
    await look(page, '5-abroad');
    await next();
    await button('Speichern').click();

    // The same trip again needs its first day only.
    await heading('Deine Reisen');
    await button('Kassel, Messe noch einmal, an einem anderen Tag').click();
    for (let month = 0; month < 4; month++) await button('Monat vor').click();
    await button(/^Dienstag, 9\. September/).click();
    await expect(page.getByText('9. bis 11. Sept.: 3 Tage, 2 Nächte')).toBeVisible();
    await button('Speichern').click();
    await heading('Deine Reisen');
    await expect(page.locator('.trips-list li')).toHaveCount(3);
    await look(page, '6-list');
    expect(await facts()).toMatchObject({ travel_days_partial: '4', travel_days_full: '2', travel_car_km: '480', travel_accommodation: '379.00', trip_abroad_items: '1' });

    // Several appointments at one place are tapped at once.
    await button('Noch eine Reise').click();
    await button('Einzelne Tage').click();
    for (const day of ['Dienstag, 2. September', 'Mittwoch, 17. September', 'Donnerstag, 25. September']) await button(new RegExp(`^${day}`)).click();
    await page.getByRole('group', { name: /länger als 8 Stunden/ }).getByRole('button', { name: 'Ja' }).click();
    await look(page, '6b-several');
    await next();
    await look(page, '6c-known-places');
    await page.getByLabel('Wo warst du?').fill('Ulm, Baustelle');
    await next();
    await button('Speichern').click();
    await expect(page.getByText(/^3 Tage gespeichert: 42,00/)).toBeVisible();
    expect(await facts()).toMatchObject({ travel_days_partial: '7', travel_days_full: '2' });

    await button('Aus dem Kalender holen').click();
    await look(page, '7-calendar-file');
    await page.getByRole('dialog').locator('input[type=file]').setInputFiles(CALENDAR);
    await expect(page.getByRole('dialog').getByRole('heading', { name: 'Welche Reisen sollen in die Liste?' })).toBeVisible();
    await look(page, '8-calendar-pick');
    if (await button('Alle waren länger als 8 Stunden').isVisible()) await button('Alle waren länger als 8 Stunden').click();
    for (const no of await page.getByRole('group', { name: /[lL]änger als 8 Stunden/ }).all()) if ((await no.locator('[aria-pressed=true]').count()) === 0) await no.getByRole('button', { name: 'Ja' }).click();
    await button(/^\d+ Reisen übernehmen$/).click();
    await expect(page.getByText(/Reisen sind jetzt in der Liste/)).toBeVisible();
    expect(await page.locator('.trips-list li').count()).toBeGreaterThan(5);

    await page.getByRole('link', { name: 'Liste drucken' }).click();
    await heading('Dienstreisen 2025');
    await look(page, '9-print');
    if (process.env.TRIPS_SHOTS) await page.pdf({ path: `${process.env.TRIPS_SHOTS}/9-print.pdf`, preferCSSPageSize: true, printBackground: true });
    await page.getByRole('link', { name: 'Zurück zur Liste' }).click();

    // The figures stay when the list is left, and the way back asks first.
    await button('Lieber die Zahlen fürs ganze Jahr eintragen').click();
    await look(page, '10-leave');
    const before = await facts();
    await button('Zahlen von Hand ändern').click();
    await expect(button('Lieber Reise für Reise eintragen')).toBeVisible();
    await look(page, '11-totals');
    expect(await facts()).toEqual(before);
    await button('Lieber Reise für Reise eintragen').click();
    await heading('Deine Reisen');
    expect(await facts()).toEqual(before);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
