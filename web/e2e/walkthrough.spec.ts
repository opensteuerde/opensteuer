import AxeBuilder from '@axe-core/playwright';
import { absMoney, formatMoney } from '../src/money';
import { expect, test, type APIRequestContext, type Locator, type Page } from '@playwright/test';

// Synthetic single employee: gross 51.266, wage tax 6.500, class 1 and the certificate figures below.
const UPPER: Array<[string, string]> = [
  ['Bruttoarbeitslohn (Nr. 3)', '51.266'],
  ['Lohnsteuer (Nr. 4)', '6.500'],
  ['Solidaritätszuschlag (Nr. 5)', '0'],
];
const CONTRIBUTIONS: Array<[string, string]> = [
  ['Rente, Arbeitgeber (Nr. 22)', '4767,74'],
  ['Rente, dein Anteil (Nr. 23)', '4767,74'],
  ['Krankenkasse (Nr. 25)', '4485,78'],
  ['Pflegeversicherung (Nr. 26)', '922,79'],
  ['Arbeitslosenvers. (Nr. 27)', '666,46'],
];

interface Balance {
  total: string;
}

/** Balance of a case as the API computes it (the engine value, as a string like "-4048.00"). */
async function apiBalance(request: APIRequestContext, id: number): Promise<string> {
  const response = await request.get(`/api/assessments/${id}/result`);
  expect(response.ok()).toBe(true);
  const body = (await response.json()) as { status: string; balance: Balance | null };
  expect(body.status).toBe('complete');
  return (body.balance as Balance).total;
}

/**
 * Builds the same case again through the API only, from the facts the UI stored. The engine value of
 * this second case is the reference: it does not depend on any rendering or on the form handling.
 */
async function referenceBalance(request: APIRequestContext, id: number): Promise<string> {
  const source = (await (await request.get(`/api/assessments/${id}`)).json()) as {
    year: number;
    filing: string;
    entities: Array<Record<string, unknown>>;
    child_links: Array<{ child_id: string; taxpayer_id: string; relation: string }>;
  };
  const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as Array<{
    key: string;
    current: { value: boolean | number | string; origin: string } | null;
  }>;
  const household = (await (await request.post('/api/households', { data: { name: 'Reference' } })).json()) as { id: number };
  const created = (await (
    await request.post(`/api/households/${household.id}/assessments`, {
      data: { year: source.year, filing: source.filing, label: 'Reference' },
    })
  ).json()) as { id: number };
  for (const kind of ['taxpayer', 'child', 'source']) {
    for (const entity of source.entities.filter((e) => e.kind === kind)) {
      const { id: entityId, label, taxpayer_id, source_kind } = entity as Record<string, string | null>;
      const data = { kind, id: entityId, label, taxpayer_id, source_kind, links: source.child_links.filter((l) => l.child_id === entityId).map((l) => ({ taxpayer_id: l.taxpayer_id, relation: l.relation })) };
      const added = await request.post(`/api/assessments/${created.id}/entities`, { data });
      expect(added.ok(), `${added.status()} ${await added.text()} for ${JSON.stringify(data)}`).toBe(true);
    }
  }
  for (const fact of facts) {
    if (!fact.current) continue;
    const put = await request.put(`/api/assessments/${created.id}/facts/${fact.key}`, {
      data: { value: fact.current.value, origin: 'user' },
    });
    expect(put.ok()).toBe(true);
  }
  return apiBalance(request, created.id);
}

async function expectNoViolations(page: Page) {
  // A half faded-in panel has too little contrast; endless animations never finish and are left out.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().endTime !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ).then(() => undefined),
  );
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

/** axe and no sideways scrolling on every page, light and dark, desktop to phone. */
async function checkPages(page: Page, addresses: string[]) {
  for (const address of addresses) {
    // Opened once at each width; the colours change in place, which halves the time.
    for (const width of [1280, 360]) {
      await page.setViewportSize({ width, height: 800 });
      await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
      await page.goto(address);
      // Generous, because the check runs beside the other test groups.
      await expect(heading(page), `${address} at ${width}`).toBeVisible({ timeout: 20_000 });
      await page.waitForLoadState('networkidle');
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
        await expectNoViolations(page);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth), `${address} at ${width}`).toBeLessThanOrEqual(width);
    }
  }
}

const heading = (page: Page) => page.getByRole('heading', { level: 1 });
const primary = (page: Page) => page.locator('form .actions button[type="submit"]');

/** Area by area instead of the whole year on one page (year.spec.ts). */
const oneByOne = (page: Page) => page.getByRole('link', { name: 'Lieber einzeln durchgehen' }).click();

async function question(page: Page, text: string | RegExp) {
  await expect(heading(page)).toContainText(text);
}

/** The outline a mouse or keyboard user sees on the focused element. */
const outline = (page: Page) => page.evaluate(() => getComputedStyle(document.activeElement as Element).outlineStyle);

test('a new case from the first question to export and re-import, with axe on every page', async ({ page, request, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  let steps = 1;

  await page.goto('/start');
  // The year most people file now is chosen already; the walk names its year, so that it stays the same later.
  const { usual } = (await (await request.get('/api/catalogue')).json()) as { usual: number };
  await question(page, 'Für welches Jahr?');
  await expect(page.getByRole('button', { name: new RegExp(`^${usual}`) })).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: /^2025/ }).click();
  // One question after the other: the next one appears with the answer to the one before.
  await question(page, 'Für wen ist die Steuererklärung?');
  await expect(page.getByLabel('Wie heißt du?', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: /^Ich allein/ }).click();
  // A click leaves no ring behind.
  expect(await outline(page)).toBe('none');
  await page.getByLabel('Wie heißt du?', { exact: true }).fill('Anna');
  await primary(page).click();
  await page.getByLabel('Wann bist du geboren?', { exact: true }).fill('15.03.1990');
  await primary(page).click();
  await page.getByRole('button', { name: /^0/ }).click();
  await page.getByRole('group', { name: 'Bist du evangelisch oder katholisch gemeldet?' }).getByRole('button', { name: 'Nein' }).click();
  await page.getByRole('button', { name: 'Weiß ich nicht' }).click();
  await expect(page.getByRole('button', { name: 'Anfangen' })).toBeFocused();
  // Keyboard navigation shows one; the button is the last thing on the page, so backwards.
  await page.keyboard.press('Shift+Tab');
  expect(await outline(page)).toBe('solid');
  await primary(page).click();
  await oneByOne(page);

  await question(page, 'Was trifft 2025 auf deine Arbeit zu?');
  steps++;
  const id = Number(/\/fall\/(\d+)/.exec(page.url())?.[1]);
  await expect(primary(page)).toHaveText('Nichts davon');
  // Arrow keys move through the list, Space ticks.
  await page.getByRole('button', { name: /^Angestellt/ }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('button', { name: /^Weg zur Arbeit/ })).toBeFocused();
  await page.keyboard.press('Space');
  await expect(page.getByRole('button', { name: /^Angestellt/ })).toHaveAttribute('aria-pressed', 'true');
  await primary(page).click();

  await question(page, 'Dein Lohn im Jahr');
  steps++;
  // Nothing is invented for a missing name: the field is named and focused.
  await primary(page).click();
  await expect(page.getByText('Bitte den Namen des Arbeitgebers eingeben.')).toBeVisible();
  await expect(page.getByLabel('Name des Arbeitgebers', { exact: true })).toBeFocused();
  await page.getByLabel('Name des Arbeitgebers', { exact: true }).fill('Muster GmbH');
  await page.getByRole('button', { name: '1 (Klasse 1)', exact: true }).click();
  // The label stands above the row of classes, which has the whole width.
  await page.setViewportSize({ width: 768, height: 1024 });
  const label = await page.locator('.row--codes .ui-field-head').boundingBox();
  const classes = await page.locator('.row--codes .ui-choices').boundingBox();
  expect((label?.y ?? 0) + (label?.height ?? 0)).toBeLessThanOrEqual(classes?.y ?? 0);
  await page.setViewportSize({ width: 1280, height: 800 });
  for (const [label, value] of UPPER) await page.getByLabel(label, { exact: true }).fill(value);
  await primary(page).click();

  await question(page, 'Was für Rente und Krankenkasse abging');
  steps++;
  // No amount is shown while the certificate is incomplete, neither as a result nor in the calculation.
  const running = page.getByRole('banner').getByRole('status', { name: 'Aktuelles Ergebnis' });
  await expect(running).toContainText('Noch kein Ergebnis');
  await expect(running).not.toContainText('€');
  for (const [label, value] of CONTRIBUTIONS) await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByRole('group', { name: /^Bekommst du Geld von der Krankenkasse/ }).getByRole('button', { name: 'Ja' }).click();
  await page.getByRole('group', { name: 'Steht in Zeile 24 ein Betrag?' }).getByRole('button', { name: 'Nein' }).click();
  await primary(page).click();

  await question(page, /einen Firmenwagen\?$/);
  steps++;
  await page.getByRole('button', { name: 'Nein', exact: true }).click();

  await question(page, 'Wie kommst du zur Arbeit?');
  steps++;
  await page.getByLabel('Wie viele Kilometer sind es von zu Hause zur Arbeit?', { exact: true }).fill('18');
  // One question at a time: the next one comes with the answer, and the answer stays one tap away.
  const days = page.getByLabel('An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?', { exact: true });
  await expect(days).toHaveCount(0);
  await page.keyboard.press('Enter');
  await expect(days).toBeFocused();
  await days.fill('21');
  await primary(page).click();
  await page.getByRole('button', { name: /^Fahrtage im Jahr 21/ }).click();
  await days.fill('210');
  await primary(page).click();
  // What nobody has to answer is left out.
  while (page.url().includes('commute')) {
    const asked = await page.locator('.row--large').getAttribute('data-field');
    await expect(primary(page)).toHaveText('Überspringen');
    await primary(page).click();
    await page.waitForFunction((before) => !location.search.includes('commute') || document.querySelector('.row--large')?.getAttribute('data-field') !== before, asked);
  }

  // Nothing else happened this year.
  while (!page.url().includes('s=summary')) {
    await expect(primary(page)).toHaveText('Nichts davon');
    const title = await heading(page).innerText();
    steps++;
    await primary(page).click();
    await expect(heading(page)).not.toHaveText(title);
    await pastSavings(page);
  }
  expect(steps).toBeLessThanOrEqual(12);
  await question(page, 'Dein Ergebnis');

  const balance = await apiBalance(request, id);
  expect(await referenceBalance(request, id)).toBe(balance);
  const calculation = page.getByRole('region', { name: 'Berechnung' });
  await expect(calculation.getByRole('status', { name: 'Aktuelles Ergebnis' })).toContainText(formatMoney(absMoney(balance)));
  // The lines of the calculation are the engine's values.
  await calculation.getByRole('group').first().locator('summary').click();
  await expect(calculation.getByRole('listitem').filter({ hasText: 'Lohn minus Ausgaben für den Job' })).toContainText('€');
  await expect(calculation).not.toContainText('noch offen');

  // Why chain down to a fact, whose link leads back to the focused field.
  await page.getByRole('main').getByRole('link', { name: 'Wie kommt das zustande?' }).click();
  await expect(page).toHaveURL(new RegExp(`/fall/${id}/warum/balance`));
  await expect(page.getByText('Daraus ergibt sich dieser Wert')).toBeVisible();
  await page.goto(`/fall/${id}/warum/wages?entity=p1`);
  await page.getByRole('main').getByRole('link', { name: /Bruttoarbeitslohn/ }).first().click();
  await expect(page).toHaveURL(new RegExp(`/fall/${id}/los`));
  await expect(page.getByLabel('Bruttoarbeitslohn (Nr. 3)', { exact: true })).toBeFocused();

  // Form view with a copy button per row.
  await page.goto(`/fall/${id}/formular`);
  await expect(page.getByText('opensteuer schickt nichts ans Finanzamt.', { exact: false })).toBeVisible();
  const grossRow = page.getByRole('listitem').filter({ hasText: 'Bruttoarbeitslohn' }).first();
  await expect(grossRow).toContainText('Zeile 5 · Kz 110');
  await expect(grossRow).toContainText('51.266');
  await grossRow.getByRole('button', { name: /kopieren/i }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('51266');

  // Export, then import as a new case: same balance.
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Als Datei sichern' }).click()]);
  const path = await download.path();
  await page.goto('/uebersicht');
  await page.getByLabel('Gesicherte Datei laden').first().setInputFiles(path);
  await page.waitForURL(/fall=\d+/);
  const importedId = Number(new URL(page.url()).searchParams.get('fall'));
  expect(importedId).not.toBe(id);
  expect(await apiBalance(request, importedId)).toBe(balance);

  // Invalid file: clear text, nothing of the file in it.
  await page.goto('/uebersicht');
  await page.getByLabel('Gesicherte Datei laden').first().setInputFiles({ name: 'bad.json', mimeType: 'application/json', buffer: Buffer.from('{"secret-marker": 1}') });
  const alert = page.getByRole('alert');
  await expect(alert).toBeVisible();
  expect(await alert.innerText()).not.toContain('secret-marker');

  const flow = ['g:job:p1', 'f:cert_a:s1', 'f:cert_b:s1', 'f:commute:s1', 'summary'].map((s) => `/fall/${id}/los?s=${encodeURIComponent(s)}`);
  await checkPages(page, ['/uebersicht', '/start', ...flow, `/fall/${id}/formular`, `/fall/${id}/warum/balance`]);
  expect(errors).toEqual([]);
});

interface Answers {
  start: (page: Page) => Promise<void>;
  /** Boxes to tick by the group and person of the step, e.g. `job:p1`; all others are left empty. */
  tiles: Record<string, RegExp[]>;
  /** Answers by the end of the question key; text for fields, the button name for choices. */
  fields: Record<string, string>;
  /** Buttons that add an entry to the list of a step, by the screen of the step; each is pressed once. */
  adds?: Record<string, string>;
  /** Pictures to tap on a wall and the amount of each, by the screen of the step. */
  picks?: Record<string, Record<string, string>>;
}

/** Labels carry soft hyphens for narrow tiles; the walk names them without. */
const soft = (label: string) => new RegExp(`^${[...label].join('\\u00AD?')}$`);

/** Before the result comes the page with the saving tips, once. */
async function pastSavings(page: Page) {
  if (!new URL(page.url()).pathname.endsWith('/sparen')) return;
  await question(page, /Steuern sparen|Hattest du auch so etwas/);
  await page.getByRole('main').getByRole('link', { name: 'Zum Ergebnis' }).last().click();
  await page.waitForURL(/s=summary/);
}

/** The answer for one field: longer endings first, so that `s2.gross_wage` wins over `gross_wage`. */
const answerFor = (key: string, fields: Answers['fields']) =>
  fields[Object.keys(fields).sort((a, b) => b.length - a.length).find((k) => key === k || key.endsWith(`.${k}`)) ?? ''];

/** Types or picks one answer; true when a button was tapped. */
async function fillRow(row: Locator, value: string): Promise<boolean> {
  if ((await row.locator('input').count()) > 0) await row.locator('input').fill(value);
  else if ((await row.locator('select').count()) > 0) await row.locator('select').selectOption({ label: value });
  else {
    await row.getByRole('button', { name: value, exact: true }).click();
    return true;
  }
  return false;
}

async function fillRows(page: Page, selector: string, fields: Answers['fields'], here: () => boolean) {
  const rows = page.locator(selector);
  for (let i = 0; i < (await rows.count()) && here(); i++) {
    const row = rows.nth(i);
    const value = answerFor((await row.getAttribute('data-field')) ?? '', fields);
    if (value === undefined) continue;
    // Only the last fields are folded away; what is answered there is known by its key as well.
    if (!(await row.isVisible())) await page.locator('details.more > summary').click();
    await fillRow(row, value);
  }
}

/** Answers one question after the other until the step is left or `add` can be pressed. */
async function talk(page: Page, fields: Answers['fields'], add: string | undefined, here: () => boolean) {
  await fillRows(page, '.ledger--talk > .row:not(.helper, .row--large)', fields, here);
  const large = page.locator('.row--large');
  while (here() && (await large.count()) > 0) {
    const key = (await large.getAttribute('data-field')) ?? '';
    await fillRows(page, 'details.more .row', fields, here);
    const value = answerFor(key, fields);
    const tapped = value !== undefined && (await fillRow(large, value));
    if (add && (await page.getByRole('button', { name: add, exact: true }).count()) > 0) return;
    if (!tapped) await ((await primary(page).count()) > 0 ? primary(page) : page.getByRole('button', { name: 'Weiß ich nicht' })).click();
    // While the step is saved its last question stays; only then either the address or the question is another one.
    await expect
      .poll(async () => !here() || ((await page.locator('form [aria-busy="true"]').count()) === 0 && ((await large.count()) === 0 || (await large.getAttribute('data-field', { timeout: 1000 }).catch(() => key)) !== key)))
      .toBe(true);
  }
}

/** Walks from the empty case to the summary with the given answers; returns the case and the steps. */
async function walk(page: Page, answers: Answers): Promise<{ id: number; steps: string[] }> {
  await page.goto('/start');
  await answers.start(page);
  await primary(page).click();
  await oneByOne(page);
  await page.waitForURL(/\/los\?s=/);
  const steps = ['start'];
  const current = () => new URL(page.url()).searchParams.get('s') ?? '';
  while (current() !== 'summary') {
    const step = current();
    expect(steps, 'no step comes twice').not.toContain(step);
    steps.push(step);
    const [kind, group, owner] = step.split(':');
    await expect(page.locator('.step-count')).toHaveText(new RegExp(`^Schritt ${steps.length} `));
    if (kind === 'g') {
      const boxes = answers.tiles[`${group}:${owner}`] ?? [];
      for (const name of boxes) await page.getByRole('main').getByRole('button', { name }).click();
    } else {
      const picks = answers.picks?.[group as string];
      if (picks) {
        const wall = page.locator('.pick-wall');
        for (const name of Object.keys(picks)) await wall.getByRole('button', { name: soft(name) }).click();
        await primary(page).click();
        for (const [name, amount] of Object.entries(picks)) await page.locator('.pick-lines').getByLabel(soft(name)).fill(amount);
      }
      const add = answers.adds?.[group as string];
      const here = () => current() === step && !new URL(page.url()).searchParams.has('frage');
      if (!(await page.locator('.ledger--talk').count())) {
        await fillRows(page, '.ledger .row:not(.helper)', answers.fields, here);
        // A tap may have saved the step already, or have led to more questions on it.
        await page.waitForTimeout(400);
        await expect.poll(async () => !here() || (await page.locator('form [aria-busy="true"]').count()) === 0).toBe(true);
      }
      if (here() && (await page.locator('.ledger--talk').count())) await talk(page, answers.fields, add, here);
    }
    const add = kind === 'f' ? answers.adds?.[group as string] : undefined;
    const left = () => current() !== step || new URL(page.url()).searchParams.has('frage');
    if (left()) { /* The last answer has led on already. */ }
    else if (add) await page.getByRole('button', { name: add, exact: true }).click();
    else if ((await primary(page).count()) > 0) await primary(page).click();
    // The step stays, without a new address for it, when its answers make one more question necessary.
    await page.waitForURL((url) => url.searchParams.get('s') !== step || url.searchParams.has('frage'));
    const wanted = new URL(page.url()).searchParams.get('frage');
    if (current() === step && wanted) {
      const last = Object.keys(answers.fields).find((k) => wanted.endsWith(`.${k}`));
      await page.locator(`[data-field="${wanted}"] input`).fill(answers.fields[last as string] as string);
      await primary(page).click();
      await page.waitForURL((url) => url.searchParams.get('s') !== step);
    }
    await pastSavings(page);
  }
  return { id: Number(/\/fall\/(\d+)/.exec(page.url())?.[1]), steps };
}

const person = (first: string, birth: string, filing: RegExp, children: string, year = 2026, partner?: string) => async (page: Page) => {
  await page.getByRole('button', { name: new RegExp(`^${year}`) }).click();
  await page.getByRole('button', { name: filing }).click();
  await page.getByLabel('Wie heißt du?', { exact: true }).fill(first);
  await primary(page).click();
  if (partner) {
    await page.getByLabel(/^Wie heißt dein Partner/).fill(partner);
    await primary(page).click();
  }
  await page.getByLabel('Wann bist du geboren?', { exact: true }).fill(birth);
  await primary(page).click();
  await page.getByRole('button', { name: new RegExp(`^${children} `) }).click();
  await page.getByRole('group', { name: 'Bist du evangelisch oder katholisch gemeldet?' }).getByRole('button', { name: 'Nein' }).click();
  await page.getByRole('button', { name: 'Weiß ich nicht' }).click();
};

const CERTIFICATE = {
  'source-name': 'Muster GmbH',
  tax_class: '1 (Klasse 1)',
  gross_wage: '51.266',
  wage_tax: '6.500',
  solidarity_withheld: '0',
  pension_employer: '4767,74',
  pension_employee: '4767,74',
  health_employee: '4485,78',
  care_employee: '922,79',
  unemployment_employee: '666,46',
  health_sick_pay: 'Ja',
  employer_subsidy: 'Nein',
  company_car: 'Nein',
  commuting_km: '18',
  commuting_days: '210',
};

const PERSONAS: Array<{ name: string; most: number; answers: Answers; pages: string[] }> = [
  {
    name: 'a couple with a child in 2025',
    // One of them for each employer: the question about the company car.
    most: 25,
    answers: {
      start: person('Jana', '02.06.1987', /^Wir als Ehepaar gemeinsam/, '1', 2025, 'Tom'),
      tiles: { 'job:p1': [/^Weg zur Arbeit/], 'job:p2': [/^Homeoffice/], 'family:hh': [/^Kita und Schule/], 'home:hh': [/^Handwerker/] },
      fields: {
        ...CERTIFICATE,
        tax_class: '4 (Klasse 4)',
        's2.gross_wage': '38.400',
        's2.wage_tax': '3.900',
        'p2.birth_date': '14.11.1985',
        church_member: 'Nein',
        home_office_days: '80',
        'child-name': 'Lina',
        'k1.birth_date': '08.04.2020',
        child_benefit_months: '12',
        other_parent_full_share: 'Nein',
        single_parent_months: '0',
        childcare_costs: '2400',
      },
      picks: { craftsmen: { Schornsteinfeger: '85', Maler: '400' } },
    },
    pages: ['g:family:hh', 'f:child:k1', 'f:single_parent:hh', 'f:craftsmen:hh', 'summary'],
  },
  {
    name: 'a pensioner in 2025',
    most: 10,
    answers: {
      start: person('Karl', '11.01.1955', /^Ich allein/, '0', 2025),
      tiles: { 'provision:p1': [/^Ich bekomme Rente/] },
      fields: {
        'source-name': 'Deutsche Rentenversicherung',
        pension_kind: 'Rente von der Rentenversicherung (auch Witwenrente), vom Versorgungswerk oder Rürup-Rente',
        pension_annual: '21.600',
        pension_start_year: '2020',
        pension_reference_annual: '17.400',
        statutory_health_paid: '1.846,80',
        statutory_sick_pay: 'Nein',
        statutory_care_paid: '777,60',
        statutory_subsidy: '0',
        health_cost_support: 'Ja',
      },
    },
    pages: ['g:provision:p1', 'f:pension:s1', 'f:own_health:p1', 'summary'],
  },
  {
    name: 'an employee who lets a flat',
    most: 18,
    answers: {
      start: person('Mira', '20.09.1975', /^Ich allein/, '0'),
      tiles: { 'job:p1': [/^Weg zur Arbeit/], 'money:p1': [/^Vermietung/] },
      fields: {
        ...CERTIFICATE,
        rental_property_type: 'Haus oder Wohnung',
        rental_rent: '9.600',
        rental_service_charges: '1.800',
        rental_loan_interest: '2.400',
        rental_property_tax: '310',
        rental_repairs: '740',
        rental_completion_date: '01.06.1998',
        rental_acquired_date: '15.03.2019',
        rental_cost_total: '210.000',
        rental_land_cost: '42.000',
      },
    },
    pages: ['g:money:p1', 'g:rental:p1', 'f:rental_building:s2', 'summary'],
  },
  {
    name: 'a self-employed person with cash accounting and a business car',
    most: 30,
    answers: {
      start: person('Nora', '02.05.1984', /^Ich allein/, '0'),
      tiles: { 'money:p1': [/^Selbst.?ständig/], 'business:p1': [/^Telefon, Auto, Fahrten/, /^Anschaffungen/] },
      adds: { business_assets: 'Anschaffung hinzufügen', business_cars: 'Firmenwagen hinzufügen' },
      fields: {
        'source-name': 'Studio Nord',
        cash_accounting: 'Ja',
        disposal: 'Nein',
        trade_tax_base_amount: '1.085',
        trade_tax_payable: '4.450',
        eur_small_business: 'Ja',
        eur_special_items: 'Nein',
        eur_revenue: '84.000',
        eur_asset_1_kind: 'Auto, Motorrad oder Transporter',
        eur_asset_1_method: 'Linear, jedes Jahr der gleiche Betrag',
        eur_asset_1_net_price: '36.000',
        eur_asset_1_year: '2025',
        eur_asset_1_month: 'Januar',
        eur_asset_1_life_years: '6',
        eur_asset_1_book_value: '30.000',
        eur_asset_1_private_share: '0',
        eur_vehicle_km: '0',
        eur_vehicle: 'Mit einem Firmenwagen',
        eur_vehicle_costs: '5.400',
        eur_vehicle_private_use: 'Ja',
        eur_car_1_asset: '1',
        eur_car_1_list_price: '42.800',
        eur_car_1_fuel: 'Benzin, Diesel oder Gas',
        eur_car_1_mostly_business: 'Ja',
        eur_car_1_method: 'Ein-Prozent-Regel',
        eur_car_1_running_costs: '5.400',
        eur_car_1_private_months: '12',
        health_cost_support: 'Nein',
      },
    },
    pages: ['g:business:p1', 'f:business_assets:s1', 'f:asset:s1:1', 'f:business_cars:s1', 'f:business_car:s1:1', 'summary'],
  },
  {
    name: 'an employee with wages from abroad',
    most: 16,
    answers: {
      start: person('Lea', '30.10.1991', /^Ich allein/, '0'),
      tiles: { 'job:p1': [/^Angestellt/], 'special:hh': [/^Etwas mit Ausland/], 'abroad:hh': [/^Geld aus dem Ausland/] },
      adds: { abroad_count: 'Geld aus einem Land eintragen' },
      fields: {
        ...CERTIFICATE,
        abroad_rare_cases: 'Nichts davon',
        abroad_1_state: 'Polen',
        abroad_1_type: 'Lohn oder Gehalt',
        abroad_1_method: 'Nein, hier ist es steuerfrei',
        abroad_1_income: '12.400',
        abroad_1_proof: 'Ja',
        abroad_1_untaxed_reasons: 'Nichts davon',
      },
    },
    pages: ['g:abroad:hh', 'f:abroad_count:p1', 'f:abroad_item:p1:1', 'f:abroad_item_rules:p1:1', 'f:abroad_rare:p1', 'summary'],
  },
  {
    name: 'a border commuter to Switzerland',
    most: 17,
    answers: {
      start: person('Noa', '11.03.1988', /^Ich allein/, '0'),
      tiles: { 'job:p1': [/^Angestellt/], 'special:hh': [/^Etwas mit Ausland/], 'abroad:hh': [/^Geld aus dem Ausland/] },
      adds: { abroad_count: 'Geld aus einem Land eintragen' },
      fields: {
        ...CERTIFICATE,
        abroad_rare_cases: 'Nichts davon',
        abroad_1_state: 'Schweiz',
        abroad_1_type: 'Lohn oder Gehalt',
        abroad_1_method: 'Weiß ich nicht',
        abroad_1_income: '20.000',
        abroad_1_border_commuter: 'Ja',
        abroad_1_tax_paid: '900',
        abroad_1_wage_tax_withheld: 'Nein',
        abroad_1_border_days_away: '4',
        abroad_1_border_full_time: 'Ja',
      },
    },
    pages: ['f:abroad_item:p1:1', 'f:abroad_item_rules:p1:1', 'f:abroad_border:p1:1', 'summary'],
  },
  {
    name: 'a couple with one church member',
    most: 23,
    answers: {
      start: person('Jana', '02.06.1987', /^Wir als Ehepaar gemeinsam/, '0', 2026, 'Tom'),
      tiles: { 'job:p1': [/^Angestellt/], 'job:p2': [/^Angestellt/] },
      fields: {
        ...CERTIFICATE,
        tax_class: '4 (Klasse 4)',
        's2.gross_wage': '38.400',
        's2.wage_tax': '3.900',
        's2.church_tax_withheld': '351',
        'p2.birth_date': '14.11.1985',
        church_member: 'Ja',
        state: 'Nordrhein-Westfalen',
        church_denomination: 'Römisch-katholisch',
        church_fee_special_case: 'Nein',
      },
    },
    pages: ['f:about:p2', 'f:church_share:hh', 'g:special:hh', 'summary'],
  },
];

for (const { name, most, answers, pages } of PERSONAS) {
  test(`${name} gets from an empty case to the result`, async ({ page, request }) => {
    const { id, steps } = await walk(page, answers);
    expect(steps.length).toBeLessThanOrEqual(most);
    await question(page, 'Dein Ergebnis');
    const balance = await apiBalance(request, id);
    expect(await referenceBalance(request, id)).toBe(balance);
    const calculation = page.getByRole('region', { name: 'Berechnung' });
    await expect(calculation).toContainText(formatMoney(absMoney(balance)));
    await expect(calculation).not.toContainText('noch offen');
    if (answers.picks?.craftsmen) {
      const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as Array<{ key: string; current: { value: unknown } | null }>;
      expect(facts.find((f) => f.key === 'hh.craftsmen_labour')?.current?.value).toBe('485.00');
    }
    await checkPages(page, pages.map((s) => `/fall/${id}/los?s=${encodeURIComponent(s)}`));
  });
}

test('another year takes over the people and the employer, but no amount', async ({ page, request }) => {
  const { id } = await walk(page, {
    start: person('Edda', '15.03.1990', /^Ich allein/, '0', 2025),
    tiles: { 'job:p1': [/^Weg zur Arbeit/] },
    fields: { ...CERTIFICATE, commuting_km: '32' },
  });
  // 210 days: 20 km at 0.30 EUR and 12 km at 0.38 EUR = 10.56 EUR a day = 2,217.60 EUR.
  const overview = (await (await request.get(`/api/assessments/${id}/overview`)).json()) as { deductions: unknown };
  expect(JSON.stringify(overview)).toContain('2217.60');

  await page.goto(`/uebersicht?fall=${id}`);
  // Generous: the dashboard computes every case of the tests before this one as well.
  await page.getByRole('link', { name: 'Personen und Jahre' }).click({ timeout: 60_000 });
  await question(page, 'Für wen?');
  const edda = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'Edda', exact: true }) });
  await expect(edda.getByRole('link', { name: /^2025/ })).toContainText(formatMoney(absMoney(await apiBalance(request, id))), { timeout: 60_000 });
  await edda.getByRole('link', { name: /^2026 beginnen/ }).click();
  await question(page, 'Deine Steuer 2026');
  await expect(page.getByRole('button', { name: /^Nur für Edda/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel('Wie heißt du?', { exact: true })).toHaveCount(0);
  await checkPages(page, ['/personen', `/start?von=${id}&jahr=2026`, `/uebersicht?fall=${id}`]);
  await page.goto(`/start?von=${id}&jahr=2026`);
  await primary(page).click();
  await page.waitForURL(/\/fall\/\d+\/los\?s=check/);
  const next = Number(/\/fall\/(\d+)/.exec(page.url())?.[1]);
  expect(next).not.toBe(id);
  await question(page, 'Stimmt das noch?');
  await expect(page.getByText('15.03.1990')).toBeVisible();

  const created = (await (await request.get(`/api/assessments/${next}`)).json()) as { year: number; entities: Array<{ label: string }> };
  expect(created.year).toBe(2026);
  expect(created.entities.map((e) => e.label)).toEqual(['Edda', 'Muster GmbH']);
  const facts = async () => ((await (await request.get(`/api/assessments/${next}/facts`)).json()) as Array<{ key: string; current: { value: unknown } | null }>).filter((f) => f.current);
  expect((await facts()).map((f) => f.key).sort()).toEqual(['src.s1.commuting_km', 'src.s1.health_sick_pay', 'tp.p1.birth_date', 'tp.p1.church_member']);

  // One answer is changed in place, then only what belongs to the new year is asked.
  await page.getByRole('button', { name: 'Arbeit ändern' }).click();
  await expectNoViolations(page);
  await page.getByLabel(/^Wie viele Kilometer/).fill('30');
  await page.getByRole('button', { name: 'Übernehmen', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Arbeit ändern' })).toBeFocused();
  await checkPages(page, [`/fall/${next}/los?s=check`]);
  await primary(page).click();
  await question(page, 'Lohn');
  await expect(page.getByText('Voriges Jahr: 51.266,00', { exact: false })).toBeVisible();
  await expect(page.getByLabel('Bruttoarbeitslohn (Nr. 3)', { exact: true })).toHaveValue('');
  expect((await facts()).find((f) => f.key === 'src.s1.commuting_km')?.current?.value).toBe('30');
  await page.goto(`/fall/${next}/los?s=${encodeURIComponent('f:commute:s1')}`);
  await expect(page.getByLabel(/^An wie vielen Tagen/)).toHaveValue('');
  await page.getByRole('button', { name: /: Übernehmen$/ }).click();
  await expect(page.getByLabel(/^An wie vielen Tagen/)).toHaveValue('210');
  await expectNoViolations(page);
});

test('the assistant opens beside the question and gives the focus back', async ({ page }) => {
  await walkToCertificate(page);
  const ask = page.getByRole('button', { name: 'Frag Batzi' });
  await ask.focus();
  await page.keyboard.press('Enter');
  const panel = page.getByRole('dialog', { name: /Batzi/ });
  await expect(panel).toBeVisible();
  await expectNoViolations(page);
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(ask).toBeFocused();
});

async function walkToCertificate(page: Page) {
  await page.goto('/start');
  await person('Anna', '15.03.1990', /^Ich allein/, '0', 2025)(page);
  await primary(page).click();
  await oneByOne(page);
  await question(page, 'Was trifft 2025 auf deine Arbeit zu?');
  await page.getByRole('main').getByRole('button', { name: /^Angestellt/ }).click();
  await primary(page).click();
  await question(page, 'Dein Lohn im Jahr');
}
