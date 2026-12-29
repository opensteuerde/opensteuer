import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('the way to work is worked out from two addresses and the working week', async ({ page, request }) => {
  const household = (await (await request.post('/api/households', { data: { name: 'Commute' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      addresses: { s1: 'Beispielweg 1, 12345 Musterstadt' },
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'src.s1.gross_wage', value: '50000' },
      ],
      interview: { children: 0, seen: ['f:about:p1', 'g:job:p1', 'f:cert_a:s1', 'f:cert_b:s1'], topics: { p1: { employment: true, commute: true, home_office: false } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);

  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:commute:s1')}`);
    await page.getByRole('button', { name: 'Kilometer ausrechnen lassen' }).click();
    await page.getByLabel('Wo wohnst du?').fill('Doppelgasse 3');
    await page.getByRole('button', { name: 'Ausrechnen', exact: true }).click();
    await page.getByRole('button', { name: 'Doppelgasse 3, 22222 Südheim' }).click();
    await expect(page.getByText('12 km, kürzester Weg')).toBeVisible();
    await expect(page.getByLabel('Wie viele Kilometer sind es von zu Hause zur Arbeit?', { exact: true })).toHaveValue('12');

    const next = page.locator('form .actions button[type=submit]');
    await next.click();
    await page.getByRole('button', { name: 'Tage ausrechnen lassen' }).click();
    // The state of the place of work is known from its address.
    await expect(page.getByText('Bayern')).toBeVisible();
    await page.getByRole('group', { name: 'Wie viele davon zu Hause?' }).getByRole('button', { name: '2' }).click();
    await page.getByRole('button', { name: 'Ausrechnen', exact: true }).last().click();
    // 261 weekdays less 12 holidays in Bavaria.
    await expect(page.getByText('249 Arbeitstage ohne Feiertage − 30 Urlaub − 0 krank = 219 Tage')).toBeVisible();
    for (const width of [1280, 360]) {
      await page.setViewportSize({ width, height: 800 });
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${width} ${colorScheme}`).toEqual([]);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      }
    }
    await page.getByRole('button', { name: 'Übernehmen' }).click();
    await expect(page.getByLabel('An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?', { exact: true })).toHaveValue('131');
    await next.click();
    await page.getByRole('group', { name: 'Bist du mit dem eigenen Auto gefahren?' }).getByRole('button', { name: 'Ja' }).click();
    for (const line of ['17', '18']) {
      await expect(page.getByLabel(`Welcher Betrag steht in Zeile ${line} der Lohnsteuerbescheinigung?`)).toBeVisible();
      await next.click();
    }
    await expect(page).not.toHaveURL(/commute/);

    const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown; origin: string } }[];
    const current = (key: string) => facts.find((f) => f.key === `src.s1.${key}`)?.current;
    // Confirmed by the person, so nothing about the result is provisional.
    expect(current('commuting_km')).toEqual({ value: '12', origin: 'user' });
    expect(current('commuting_days')).toEqual({ value: '131', origin: 'user' });
    expect(current('home_office_days')).toEqual({ value: '88', origin: 'user' });
    const after = (await (await request.get(`/api/assessments/${id}`)).json()) as { entities: { id: string; address: string }[]; interview: { topics: Record<string, Record<string, boolean>> } };
    expect(after.entities.map((e) => e.address)).toEqual(['Doppelgasse 3', 'Beispielweg 1, 12345 Musterstadt']);
    expect(after.interview.topics.p1?.home_office).toBe(true);
    expect(((await (await request.get(`/api/assessments/${id}/result`)).json()) as { status: string }).status).not.toBe('placeholder');
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
