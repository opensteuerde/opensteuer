// A photo of an invented certificate in the browser edition: read on the device with files of the own origin, loaded at the first
// photo only, and afterwards without a network.

import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';
import { createCase } from './steps';

/** Amounts of scripts/sample-certificate.py. */
const PRINTED = ['51.266,00', '8.013,00', '721,17', '4.767,74', '4.383,24', '1.230,38', '666,46'];

/** The sample certificate as a phone with 12 megapixels sees it from above, on a table. */
function photo() {
  const folder = mkdtempSync(join(tmpdir(), 'opensteuer-photo-'));
  execFileSync('uv', ['run', '--locked', 'python', 'scripts/sample-certificate.py', join(folder, 'certificate.pdf')], { cwd: '..' });
  const code = `import sys
import pypdfium2 as pdfium
from PIL import Image
page = pdfium.PdfDocument(sys.argv[1] + "/certificate.pdf")[0].render(scale=4.5).to_pil()
table = Image.new("RGB", (3000, 4000), (110, 90, 70))
table.paste(page.rotate(0.6, Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255)), (140, 90))
table.save(sys.argv[1] + "/photo.jpg", quality=90)`;
  execFileSync('uv', ['run', '--locked', 'python', '-c', code, folder], { cwd: '..' });
  return { name: 'IMG_1.jpg', mimeType: 'image/jpeg', buffer: readFileSync(join(folder, 'photo.jpg')) };
}

test('a photo of a certificate is read on a small phone, the second time without a network', async ({ page, context, baseURL }) => {
  // Text recognition takes all of one core, twice; how long that is depends on what else the machine does.
  test.setTimeout(2_400_000);
  const asked: string[] = [];
  // Not a second time what the service worker passes on.
  context.on('request', (request) => /^(blob|data):/.test(request.url()) || request.serviceWorker() || asked.push(request.url()));
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(String(error)));
  await page.goto('/start');
  await createCase(page);
  await page.setViewportSize({ width: 360, height: 740 });
  await page.waitForFunction(async () => (await navigator.serviceWorker.getRegistration())?.active?.state === 'activated');
  const file = photo();
  const upload = page.getByRole('region', { name: 'Bescheinigung hochladen' });
  const dialog = page.getByRole('dialog', { name: 'Stimmt das so?' });
  const once = upload.getByText(/lädt dein Browser einmal \d MB/);
  const readIt = async () => {
    await page.goto(`/fall/1/los?s=${encodeURIComponent('f:cert_a:s1')}`);
    await upload.locator('input[type=file]').setInputFiles(file);
    await expect(upload.getByRole('progressbar')).toBeVisible();
    await expect(dialog).toBeVisible({ timeout: 900_000 });
    const amounts = (await dialog.locator('.proposal-values').innerText()).match(/[\d.]+,\d\d(?=\s€)/g) ?? [];
    // What the two readings do not agree on is asked and not proposed, so some may be missing, but none is wrong.
    expect(amounts).toContain('4.383,24');
    expect(amounts.filter((amount) => !PRINTED.includes(amount))).toEqual([]);
    await dialog.getByRole('button', { name: 'Abbrechen' }).click();
  };

  await page.goto(`/fall/1/los?s=${encodeURIComponent('f:cert_a:s1')}`);
  await expect(once).toBeVisible();
  expect(asked.filter((url) => url.includes('/reading-'))).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await readIt();
  expect(asked.filter((url) => url.includes('/reading-')).map((url) => url.split('/').pop()).sort()).toEqual(['deu.traineddata.gz', 'pictures.zip', 'tesseract.mjs', 'tesseract.wasm.gz']);
  expect(asked.every((url) => url.startsWith(baseURL as string))).toBe(true);

  await context.setOffline(true);
  await readIt();
  await expect(once).toHaveCount(0);
  expect(errors).toEqual([]);
});
