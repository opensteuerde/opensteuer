import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

// A device that nobody has used yet.
test.use({ storageState: { cookies: [], origins: [] } });

test('the introduction comes once, can be swiped, walked and skipped, and can be opened again', async ({ page }) => {
  await page.route('**/api/households', (route) => route.fulfill({ json: [] }));
  await page.goto('/start');
  await page.waitForURL(/\/einfuehrung$/);
  const on = (title: string) => expect(page.getByRole('heading', { level: 1, name: title })).toBeInViewport();
  await on('Deine Steuer, Frage für Frage');
  for (const size of [{ width: 390, height: 844 }, { width: 1180, height: 820 }]) {
    await page.setViewportSize(size);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme });
      expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    }
  }
  await page.getByRole('button', { name: 'Weiter' }).click();
  await on('Meistens gibt es Geld zurück');
  await page.keyboard.press('ArrowRight');
  await on('Kostenlos, vom ersten Feld bis zum Ergebnis');
  await page.keyboard.press('ArrowLeft');
  await on('Meistens gibt es Geld zurück');
  // A swipe is a scroll of the row of screens.
  await page.locator('.in-track').evaluate((row) => row.scrollTo({ left: row.clientWidth * 3, behavior: 'instant' }));
  await on('Alles bleibt auf deinem Computer');
  await page.getByRole('link', { name: 'Genau erklärt' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Wo deine Daten bleiben' })).toBeVisible();
  await page.goBack();
  await on('Alles bleibt auf deinem Computer');
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByRole('button', { name: 'Los geht’s' }).click();
  await page.waitForURL(/\/start$/);
  // Once is enough.
  await page.goto('/uebersicht');
  await expect(page).toHaveURL(/\/uebersicht$/);
  await page.getByRole('link', { name: 'Kurz erklärt' }).click();
  await on('Deine Steuer, Frage für Frage');
  await page.getByRole('button', { name: 'Überspringen' }).click();
  await page.waitForURL(/\/start$/);
});
