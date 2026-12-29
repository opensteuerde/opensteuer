import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';

async function check(page: Page, step: string) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 800 });
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${step} ${width} ${colorScheme}`).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth), step).toBeLessThanOrEqual(width);
    }
  }
}

test('the certificate of a bank fills in interest and dividends and can be taken back', async ({ page, request }) => {
  const folder = mkdtempSync(join(tmpdir(), 'opensteuer-bank-'));
  const sample = (layout: string) => {
    const path = join(folder, `${layout}.pdf`);
    execFileSync('uv', ['run', '--locked', 'python', 'scripts/sample-bank-certificate.py', path, '--layout', layout], { cwd: '..' });
    return { name: `${layout}.pdf`, mimeType: 'application/pdf', buffer: readFileSync(path) };
  };
  const household = (await (await request.post('/api/households', { data: { name: 'Bank' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Erika' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [{ kind: 'taxpayer', id: 'p1', label: 'Erika' }],
      facts: [{ key: 'tp.p1.birth_date', value: '1990-04-12' }],
      interview: { children: 0, seen: ['f:about:p1'], topics: { p1: { capital: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);

  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:capital:p1')}`);
    const card = page.getByRole('region', { name: 'Steuerbescheinigung der Bank' });
    const interest = page.getByLabel('Wie viel Zinsen, Dividenden und Ähnliches hast du bekommen?');
    // Typed in, but not saved yet: it must not get lost.
    await interest.fill('100');
    await card.locator('input[type=file]').setInputFiles(sample('table'));
    const dialog = page.getByRole('dialog', { name: 'Stimmt das so?' });
    await expect(dialog).toContainText('1.422,26 €', { timeout: 60_000 });
    await expect(dialog).toContainText('Höhe der Kapitalerträge · Zeile 7');
    await check(page, 'proposal');
    await dialog.getByRole('button', { name: /Von einer anderen Bank/ }).click();
    await dialog.getByRole('button', { name: 'Übernehmen' }).click();
    await expect(interest).toHaveValue('1.522,26');
    await expect(card.getByText('Musterbank AG')).toBeVisible();
    await check(page, 'taken');

    // The same certificate with another look.
    await card.locator('input[type=file]').setInputFiles(sample('pattern'));
    await expect(card.getByRole('alert')).toHaveText('Diese Bescheinigung ist schon eingetragen.', { timeout: 60_000 });

    await card.getByRole('button', { name: 'Musterbank AG entfernen' }).click();
    await expect(interest).toHaveValue('100,00');
    await expect(card.getByText('Musterbank AG ist wieder abgezogen.')).toBeVisible();
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
