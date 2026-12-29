import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';

test('an uploaded certificate fills in the employer after the confirmation', async ({ page, request }) => {
  const path = join(mkdtempSync(join(tmpdir(), 'opensteuer-certificate-')), 'certificate.pdf');
  execFileSync('uv', ['run', '--locked', 'python', 'scripts/sample-certificate.py', path], { cwd: '..' });

  const household = (await (await request.post('/api/households', { data: { name: 'Upload' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [{ kind: 'taxpayer', id: 'p1', label: 'Anna' }],
      facts: [{ key: 'tp.p1.birth_date', value: '1990-04-12' }],
      interview: { children: 0, seen: ['f:about:p1'], topics: { p1: { employment: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);

  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:cert_a:s1')}`);
    const upload = page.getByRole('region', { name: 'Bescheinigung hochladen' });
    await upload.locator('input[type=file]').setInputFiles({ name: 'certificate.pdf', mimeType: 'application/pdf', buffer: readFileSync(path) });
    const dialog = page.getByRole('dialog', { name: 'Stimmt das so?' });
    await expect(dialog).toContainText('51.266,00 €', { timeout: 20_000 });
    await expect(dialog.getByLabel('Name des Arbeitgebers')).toHaveValue('Muster GmbH');
    for (const width of [1280, 360]) {
      await page.setViewportSize({ width, height: 800 });
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${width} ${colorScheme}`).toEqual([]);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
        if (process.env.UPLOAD_SHOTS) await page.screenshot({ path: `${process.env.UPLOAD_SHOTS}/dialog-${width}-${colorScheme}.png` });
      }
    }
    // Nothing is stored before the person agrees.
    expect((await (await request.get(`/api/assessments/${id}/facts`)).json()) as unknown[]).toHaveLength(1);
    await dialog.getByRole('button', { name: 'Übernehmen' }).click();

    // What is printed is filled in; only what is not printed is left to answer.
    await expect(page).toHaveURL(/s=f%3Acert_b%3As1|s=f:cert_b:s1/);
    await expect(page.getByLabel('Krankenkasse (Nr. 25)', { exact: true })).toHaveValue('4.383,24');
    const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown } }[];
    expect(facts.find((f) => f.key === 'src.s1.gross_wage')?.current.value).toBe('51266.00');
    if (process.env.UPLOAD_SHOTS) {
      await page.goBack();
      await page.setViewportSize({ width: 1280, height: 900 });
      await page.emulateMedia({ colorScheme: 'light' });
      await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:cert_a:s1')}`);
      await expect(upload).toBeVisible();
      await page.screenshot({ path: `${process.env.UPLOAD_SHOTS}/card-1280.png` });
      await page.setViewportSize({ width: 390, height: 844 });
      await page.screenshot({ path: `${process.env.UPLOAD_SHOTS}/card-390.png` });
    }
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
