import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

// A model server of this test alone: two models and one fixed answer with an amount nobody looked up.
let model: Server;
let url: string;
const asked: string[] = [];

test.beforeAll(async () => {
  model = createServer((request, response) => {
    if (request.method === 'GET') {
      response.end(JSON.stringify({ data: [{ id: 'fake-small' }, { id: 'fake-large' }] }));
      return;
    }
    let body = '';
    request.on('data', (piece: Buffer) => (body += piece.toString()));
    request.on('end', () => {
      asked.push(body);
      response.setHeader('Content-Type', 'text/event-stream');
      const chunk = (delta: object, finish_reason: string | null) => response.write(`data: ${JSON.stringify({ choices: [{ delta, finish_reason }] })}\n\n`);
      chunk({ content: 'Das steht in der Hilfe [1]. ' }, null);
      chunk({ content: 'Du bekommst 98.765 € zurück.' }, null);
      chunk({}, 'stop');
      response.end('data: [DONE]\n\n');
    });
  });
  await new Promise<void>((resolve) => model.listen(0, '127.0.0.1', resolve));
  url = `http://127.0.0.1:${(model.address() as AddressInfo).port}`;
});

test.afterAll(async ({ request }) => {
  await request.put('/api/assistant/settings', { data: { provider: 'off', url: '', model: '' } });
  model.closeAllConnections();
  model.close();
});

async function expectGood(page: Page) {
  for (const width of [360, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `width ${width}`).toBe(0);
    if (width === 768 || width === 1920) continue;
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations, `${width} ${colorScheme}: ${JSON.stringify(violations.map((v) => [v.id, v.nodes[0]?.target]))}`).toEqual([]);
    }
  }
}

test('the assistant is set up in the app and answers without made-up amounts', async ({ page }) => {
  await page.goto('/uebersicht');
  await page.getByRole('link', { name: 'Einstellungen', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Womit soll Batzi antworten?' })).toBeVisible();
  await expectGood(page);

  await page.getByRole('button', { name: /^Ein anderer Server/ }).click();
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Adresse').fill(url);
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Modell').selectOption('fake-small');
  await page.getByRole('button', { name: 'Speichern' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Batzi ist eingerichtet' })).toBeVisible();
  await page.getByRole('button', { name: 'Verbindung prüfen' }).click();
  await expect(page.getByText('Die Verbindung steht.')).toBeVisible();
  await expectGood(page);

  await page.getByRole('button', { name: 'Frag Batzi' }).click();
  const panel = page.getByRole('dialog', { name: /Batzi/ });
  await panel.getByLabel('Deine Frage').fill('Kontoführungsgebühren');
  await panel.getByRole('button', { name: 'Fragen' }).click();
  // The first question builds the index, which takes a while on a loaded machine.
  await expect(panel).toContainText('Du bekommst (Zahl entfernt) zurück.', { timeout: 180_000 });
  await expect(panel).not.toContainText('98.765');
  await expect(panel.getByRole('list', { name: 'Quellen' }).getByRole('link')).toHaveCount(1);
  expect(asked.at(-1)).toContain('Kontoführungsgebühren');
  await expectGood(page);
});

test('the built-in help answers with blocks: ask, fill in, see the result, try a number', async ({ page, request }) => {
  await request.put('/api/assistant/settings', { data: { provider: 'off', url: '', model: '' } });
  const household = (await (await request.post('/api/households', { data: { name: 'Blocks' } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const facts = {
    'tp.p1.birth_date': '1990-03-15',
    'tp.p1.health_cost_support': true,
    'src.s1.gross_wage': '51266',
    'src.s1.wage_tax': '8900',
    'src.s1.solidarity_withheld': '0',
    'src.s1.tax_class': '1',
    'src.s1.pension_employee': '4767.74',
    'src.s1.pension_employer': '4767.74',
    'src.s1.health_employee': '4485.78',
    'src.s1.care_employee': '922.79',
    'src.s1.unemployment_employee': '666.46',
    'src.s1.health_sick_pay': true,
    'src.s1.employer_subsidy': false,
    'src.s1.company_car': false,
    // Above the flat allowance together with the days at home, so more days change the result.
    'src.s1.other_work_expenses': '800',
    'src.s1.home_office_days': '60',
  };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', label: 'Muster GmbH', taxpayer_id: 'p1', source_kind: 'employment' },
      ],
      facts: Object.entries(facts).map(([key, value]) => ({ key, value })),
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  try {
    await page.goto(`/uebersicht?fall=${id}`);
    await page.getByRole('button', { name: 'Frag Batzi' }).click();
    const panel = page.getByRole('dialog', { name: /Batzi/ });
    const last = panel.locator('.assistant-exchange').last();
    const ask = async (question: string) => {
      await panel.getByLabel('Deine Frage').fill(question);
      await panel.getByRole('button', { name: 'Fragen' }).click();
      await expect(last).toContainText(question);
    };

    await ask('Was fehlt noch?');
    // The first question builds the index, which takes a while on a loaded machine.
    await expect(last.getByText('1 von 1')).toBeVisible({ timeout: 180_000 });
    await expectGood(page);
    await last.getByRole('button', { name: 'Nein', exact: true }).click();
    const result = last.getByRole('region', { name: 'Erstattung für 2025' });
    await expect(result).toContainText('Schon gezahlt');
    await expectGood(page);

    await ask('Was bringt mir mehr Homeoffice?');
    const slider = last.getByRole('slider');
    await expect(slider).toHaveValue('60');
    await slider.fill('200');
    await expect(last).toContainText('mehr für dich');
    await expectGood(page);
    await last.getByRole('button', { name: 'Übernehmen' }).click();
    await expect
      .poll(async () => ((await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown } | null }[]).find((fact) => fact.key === 'src.s1.home_office_days')?.current?.value)
      .toBe('200');

    await ask('Bis wann muss ich abgeben?');
    await expect(last.getByRole('region')).toContainText('Freiwillig für 2025 bis31. Dezember 2029');
    await expectGood(page);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
