import { expect, type Page } from '@playwright/test';

export const heading = (page: Page) => page.getByRole('heading', { level: 1 });
const primary = (page: Page) => page.locator('form .actions button[type="submit"]');

/** Asked once per device, before the first page with own data; on a page of its own origin the introduction comes before it. */
export async function confirm(page: Page) {
  const skip = page.getByRole('button', { name: 'Überspringen' });
  const agree = page.getByRole('button', { name: 'Verstanden, weiter' });
  await skip.or(agree).first().waitFor();
  if (await skip.isVisible()) await skip.click();
  await agree.click();
}

/** An employee with one employer, typed in like a person would. */
export async function createCase(page: Page) {
  await confirm(page);
  await expect(heading(page)).toContainText('Für welches Jahr?');
  await page.getByRole('button', { name: /^2025/ }).click();
  await page.getByRole('button', { name: /^Ich allein/ }).click();
  await page.getByLabel('Wie heißt du?', { exact: true }).fill('Mara');
  await primary(page).click();
  await page.getByLabel('Wann bist du geboren?', { exact: true }).fill('15.03.1990');
  await primary(page).click();
  await page.getByRole('button', { name: /^0/ }).click();
  await page.getByRole('group', { name: 'Bist du evangelisch oder katholisch gemeldet?' }).getByRole('button', { name: 'Nein' }).click();
  await page.getByRole('button', { name: 'Weiß ich nicht' }).click();
  await primary(page).click();
  await expect(heading(page)).toContainText('Was war 2025 bei dir los?');
  await page.getByRole('button', { name: /^Angestellt/ }).click();
  await primary(page).click();
  await expect(heading(page)).toContainText('Dein Lohn im Jahr');
  await page.getByLabel('Name des Arbeitgebers', { exact: true }).fill('Muster GmbH');
  await page.getByRole('button', { name: '1 (Klasse 1)', exact: true }).click();
  for (const [label, value] of [['Bruttoarbeitslohn (Nr. 3)', '51.266'], ['Lohnsteuer (Nr. 4)', '9.500'], ['Solidaritätszuschlag (Nr. 5)', '0']] as const) await page.getByLabel(label, { exact: true }).fill(value);
  await primary(page).click();
  await expect(heading(page)).toContainText('Was für Rente und Krankenkasse abging');
  for (const [label, value] of [
    ['Rente, Arbeitgeber (Nr. 22)', '4767,74'],
    ['Rente, dein Anteil (Nr. 23)', '4767,74'],
    ['Krankenkasse (Nr. 25)', '4485,78'],
    ['Pflegeversicherung (Nr. 26)', '922,79'],
    ['Arbeitslosenvers. (Nr. 27)', '666,46'],
  ] as const) await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByRole('group', { name: /^Bekommst du Geld von der Krankenkasse/ }).getByRole('button', { name: 'Ja' }).click();
  await page.getByRole('group', { name: 'Steht in Zeile 24 ein Betrag?' }).getByRole('button', { name: 'Nein' }).click();
  await primary(page).click();
  await expect(heading(page)).not.toContainText('Was für Rente und Krankenkasse abging');
  await page.goto('/uebersicht');
}
