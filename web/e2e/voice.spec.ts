import AxeBuilder from '@axe-core/playwright';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

declare global {
  interface Window {
    voice: { said: string[]; overlap: boolean; onDevice: boolean[]; listening: () => boolean; hear: (text: string) => void };
  }
}

/** The browser listens and speaks on the device; the test says the answers. */
function fakeVoice() {
  interface Utterance {
    text: string;
    onend?: () => void;
  }
  let ear: Recognition | null = null;
  let speaking: Utterance | null = null;
  class Recognition {
    processLocally = false;
    onresult?: (event: unknown) => void;
    onend?: () => void;
    static available = () => Promise.resolve('available');
    start() {
      if (speaking) window.voice.overlap = true;
      window.voice.onDevice.push(this.processLocally);
      ear = this;
    }
    stop() {
      if (ear === this) ear = null;
      setTimeout(() => this.onend?.(), 0);
    }
    abort() {
      this.stop();
    }
  }
  window.voice = {
    said: [],
    overlap: false,
    onDevice: [],
    listening: () => ear !== null,
    hear(transcript) {
      const now = ear;
      now?.onresult?.({ results: [Object.assign([{ transcript }], { isFinal: true })] });
      now?.stop();
    },
  };
  const end = (words: Utterance | null) => {
    if (!words || speaking !== words) return;
    speaking = null;
    words.onend?.();
  };
  const speech = {
    getVoices: () => [{ lang: 'de-DE', localService: true, name: 'Test' }],
    cancel: () => end(speaking),
    speak(words: Utterance) {
      if (!words.text) return;
      if (ear) window.voice.overlap = true;
      window.voice.said.push(words.text);
      speaking = words;
      setTimeout(() => end(words), 20);
    },
  };
  Object.defineProperties(window, {
    SpeechRecognition: { value: Recognition },
    speechSynthesis: { value: speech },
    SpeechSynthesisUtterance: { value: class { constructor(readonly text: string) {} } },
  });
}

async function newCase(request: APIRequestContext, name: string): Promise<number> {
  const household = (await (await request.post('/api/households', { data: { name } })).json()) as { id: number };
  const { id } = (await (await request.post(`/api/households/${household.id}/assessments`, { data: { year: 2025, filing: 'single', label: 'Anna' } })).json()) as { id: number };
  const stored = await request.post(`/api/assessments/${id}/changes`, {
    data: {
      add: [
        { kind: 'taxpayer', id: 'p1', label: 'Anna' },
        { kind: 'source', id: 's1', taxpayer_id: 'p1', source_kind: 'employment', label: 'Muster GmbH' },
      ],
      facts: [
        { key: 'tp.p1.birth_date', value: '1990-04-12' },
        { key: 'src.s1.gross_wage', value: '50000' },
      ],
      interview: { children: 0, seen: ['f:about:p1', 'f:cert_a:s1', 'f:cert_b:s1'], topics: { p1: { employment: true } } },
    },
  });
  expect(stored.ok(), await stored.text()).toBe(true);
  return id;
}

async function stateOf(request: APIRequestContext, id: number) {
  const facts = (await (await request.get(`/api/assessments/${id}/facts`)).json()) as { key: string; current: { value: unknown; origin: string } | null }[];
  const { interview } = (await (await request.get(`/api/assessments/${id}`)).json()) as { interview: { seen: string[]; topics: unknown } };
  return {
    values: Object.fromEntries(facts.flatMap((f) => (f.current ? [[f.key, f.current.value]] : []))),
    origins: Object.fromEntries(facts.flatMap((f) => (f.current ? [[f.key, f.current.origin]] : []))),
    interview: { seen: [...interview.seen].sort(), topics: interview.topics },
  };
}

const question = (page: Page, text: string) => expect(page.locator('h1')).toHaveText(text);
const listening = (page: Page) => page.waitForFunction(() => window.voice.listening());

/** Says one answer to the question on screen. */
async function say(page: Page, asked: string, text: string) {
  await question(page, asked);
  await listening(page);
  await page.evaluate((words) => window.voice.hear(words), text);
}

async function check(page: Page) {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${width} ${colorScheme}`).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
  }
}

const TILES = 'Was trifft 2025 auf deine Arbeit zu?';
const COMPANY_CAR = 'Hattest du 2025 einen Firmenwagen?';
const KM = 'Wie viele Kilometer sind es von zu Hause zur Arbeit?';
const DAYS = 'An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?';
const CAR = 'Bist du mit dem eigenen Auto gefahren?';
const LINE = (n: number) => `Welcher Betrag steht in Zeile ${n} der Lohnsteuerbescheinigung?`;
const HOME = 'An wie vielen Tagen im Jahr hast du zu Hause gearbeitet?';

test('a spoken interview stores the same as a typed one', async ({ page, request }) => {
  const [spoken, typed] = [await newCase(request, 'Spoken'), await newCase(request, 'Typed')];
  const start = (id: number) => page.goto(`/fall/${id}/los?s=${encodeURIComponent('g:job:p1')}`);
  await page.addInitScript(fakeVoice);
  try {
    await start(spoken);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await listening(page);
    await check(page);
    await say(page, TILES, 'Weg zur Arbeit und Homeoffice');
    await say(page, COMPANY_CAR, 'nein');
    // Two answers in one sentence count at once, and the next question begins with them.
    await say(page, KM, 'achtzehn Kilometer, etwa hundertneunzig Tage');
    await question(page, CAR);
    await listening(page);
    expect(await page.evaluate(() => window.voice.said.at(-1))).toMatch(/18 Kilometer und 190 Tage/);
    await say(page, CAR, 'zurück zu den Kilometern');
    await say(page, KM, 'Warum fragst du das?');
    await say(page, KM, '24 Kilometer');
    // Back to where it was: the days stay answered.
    await say(page, CAR, 'falsch');
    // In a long story the number may be another one, so here it asks back.
    await say(page, DAYS, 'Also im Sommer war ich ja lange weg und danach noch krank, da waren es dann am Ende ungefähr 200 Tage');
    await expect(page.locator('.voice-offer mark')).toHaveText('200 Tage');
    await listening(page);
    await check(page);
    await say(page, DAYS, 'nein, 190');
    await question(page, CAR);
    await page.getByRole('button', { name: 'Ja', exact: true }).click();
    for (const n of [17, 18]) await say(page, LINE(n), 'nichts');
    await say(page, 'Hattest du mehrere Arbeitswege?', 'nein');
    await say(page, HOME, 'sechzig');
    await question(page, 'Was gab es 2025 in der Familie?');
    expect(await page.evaluate(() => [window.voice.overlap, window.voice.onDevice.every(Boolean)])).toEqual([false, true]);

    await start(typed);
    const next = page.locator('form .actions button[type=submit]');
    await page.getByRole('button', { name: /^Weg zur Arbeit/ }).click();
    await page.getByRole('button', { name: /^Homeoffice/ }).click();
    await next.click();
    await question(page, COMPANY_CAR);
    await page.getByRole('button', { name: 'Nein', exact: true }).click();
    for (const [label, text] of [[KM, '24'], [DAYS, '190']] as const) {
      await page.getByLabel(label, { exact: true }).fill(text);
      await next.click();
    }
    await page.getByRole('group', { name: CAR }).getByRole('button', { name: 'Ja' }).click();
    for (const n of [17, 18]) {
      await page.getByLabel(LINE(n)).fill('0');
      await next.click();
    }
    await page.getByLabel(HOME, { exact: true }).fill('60');
    await next.click();
    await question(page, 'Was gab es 2025 in der Familie?');

    const [said, written] = [await stateOf(request, spoken), await stateOf(request, typed)];
    expect(said.values).toEqual(written.values);
    expect(said.interview).toEqual(written.interview);
    expect(said.origins['src.s1.commuting_km']).toBe('voice');
    expect(written.origins['src.s1.commuting_km']).toBe('user');
  } finally {
    for (const id of [spoken, typed]) await request.delete(`/api/assessments/${id}`);
  }
});

test('a certificate stays with the hands and the interview goes on behind it', async ({ page, request }) => {
  const id = await newCase(request, 'Hands');
  await page.addInitScript(fakeVoice);
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('f:cert_a:s1')}`);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await expect(page.locator('.voice-hands')).toContainText('Mach am besten ein Foto davon');
    expect(await page.evaluate(() => window.voice.listening())).toBe(false);
    await page.getByRole('button', { name: 'Weiß ich nicht' }).click();
    await listening(page);
    await page.getByRole('button', { name: 'Lieber tippen' }).click();
    await expect(page.getByRole('button', { name: 'Lieber sprechen' })).toBeVisible();
    expect(await page.evaluate(() => window.voice.listening())).toBe(false);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});

test('a conversation begins with the first questions and stores the same as the form', async ({ page, request }) => {
  await page.addInitScript(fakeVoice);
  const ids: number[] = [];
  const created = async () => {
    await page.waitForURL(/\/fall\/\d+\/jahr/);
    ids.push(Number(/fall\/(\d+)/.exec(page.url())?.[1]));
    return ids.at(-1) as number;
  };
  try {
    await page.goto('/start');
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await listening(page);
    await check(page);
    const answers: [string, string][] = [
      ['Für welches Jahr?', '2025'],
      ['Wie heißt du mit Vornamen?', 'Ich heiße Anna'],
      ['Wann bist du geboren?', 'zwölfter April neunzehnhundertneunzig'],
      ['Für wen ist die Steuererklärung?', 'nur für mich'],
      ['Wie viele Kinder hast du?', 'keine'],
      ['Bist du evangelisch oder katholisch gemeldet?', 'nein'],
    ];
    for (const [asked, answer] of answers) await say(page, asked, answer);
    const spoken = await created();
    // It goes on by itself in the case.
    await question(page, 'Erzähl mal: Was war 2025 bei dir los?');
    await listening(page);
    await check(page);
    const said = await page.evaluate(() => window.voice.said);
    expect(said[0]).toMatch(/^Hallo, ich bin Batzi, ein Programm\. Ich ersetze keine Beratung\./);
    expect(said.filter((text) => text.includes('Hallo'))).toHaveLength(1);
    expect(said.at(-1)).toContain('Was war 2025 bei dir los?');
    expect(await page.evaluate(() => window.voice.overlap)).toBe(false);

    await page.goto('/start');
    await page.getByRole('button', { name: /^2025/ }).click();
    await page.getByRole('button', { name: /^Ich allein/ }).click();
    const next = page.locator('form button[type=submit]');
    await page.getByLabel('Wie heißt du?', { exact: true }).fill('Anna');
    await next.click();
    await page.getByLabel('Wann bist du geboren?', { exact: true }).fill('12.04.1990');
    await next.click();
    await page.getByRole('button', { name: /^0/ }).click();
    await page.getByRole('group', { name: 'Bist du evangelisch oder katholisch gemeldet?' }).getByRole('button', { name: 'Nein' }).click();
    await page.getByRole('button', { name: 'Weiß ich nicht' }).click();
    await next.click();
    const typed = await created();
    const [one, other] = [await stateOf(request, spoken), await stateOf(request, typed)];
    expect(one.values).toEqual(other.values);
    expect(one.interview).toEqual(other.interview);
    expect(one.origins['tp.p1.birth_date']).toBe('voice');
  } finally {
    for (const id of ids) await request.delete(`/api/assessments/${id}`);
  }
});

test('with a model several questions are answered by one sentence', async ({ page, request }) => {
  const id = await newCase(request, 'Told');
  await page.addInitScript(fakeVoice);
  const asked: { sentence: string; asked: string | null; area: string[] }[] = [];
  await page.route('**/api/assistant/status', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ json: { ...((await response.json()) as object), configured: true, local: true, case_data: true } });
  });
  await page.route('**/api/assistant/sentence', async (route) => {
    const body = route.request().postDataJSON() as (typeof asked)[number];
    asked.push(body);
    if (body.asked) return route.fulfill({ json: { understood: false, answers: [], unused: [] } });
    const answers = [
      { key: 'src.s1.commuting_km', value: '24', sure: true },
      { key: 'src.s1.commuting_days', value: '190', sure: false },
      { key: 'src.s1.home_office_days', value: '30', sure: true },
    ];
    await route.fulfill({ json: { understood: true, answers, unused: [] } });
  });
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('g:job:p1')}`);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await say(page, TILES, 'Weg zur Arbeit und Homeoffice');
    await say(page, COMPANY_CAR, 'nein');
    await question(page, 'Erzähl mir kurz von deinem Weg zur Arbeit.');
    await expect(page.getByText('Das hilft: Kilometer, Fahrtage')).toBeVisible();
    await listening(page);
    await check(page);
    await page.evaluate(() => window.voice.hear('Ich fahre 24 Kilometer, war wohl 190 Tage dort und 30 Tage daheim'));
    // Only the doubtful one is asked about, together with the name of what is sure.
    await expect(page.locator('.voice-offer mark')).toHaveText('190 Tage');
    await listening(page);
    expect(await page.evaluate(() => window.voice.said.at(-1))).toMatch(/24 Kilometer.*30 Tage.*190 Tage/);
    await page.evaluate(() => window.voice.hear('ja'));
    await say(page, CAR, 'Nein, 28 Kilometer');
    // Asked again: this could have been meant for either question.
    await expect(page.locator('.voice-offer mark')).toHaveText('Nein');
    await say(page, CAR, 'nein');
    await say(page, CAR, 'ja');
    for (const n of [17, 18]) await say(page, LINE(n), 'nichts');
    await say(page, 'Hattest du mehrere Arbeitswege?', 'nein');
    // The days at home were told before, so nobody asks for them.
    await question(page, 'Was gab es 2025 in der Familie?');
    const { values, origins } = await stateOf(request, id);
    expect(values).toMatchObject({ 'src.s1.commuting_km': '24', 'src.s1.commuting_days': '190', 'src.s1.commuting_own_car': true, 'src.s1.home_office_days': '30' });
    expect(origins['src.s1.home_office_days']).toBe('voice');
    expect(asked[0]).toMatchObject({ asked: null, area: ['src.s1.home_office_days'] });
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});

test('what stands behind pictures is asked aloud', async ({ page, request }) => {
  const id = await newCase(request, 'Pictures');
  await page.addInitScript(fakeVoice);
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('g:job:p1')}`);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await listening(page);
await say(page, TILES, 'Ausgaben für den Job');
    await say(page, COMPANY_CAR, 'nein');
    await say(page, 'Wie viel hast du für Kurse, Prüfungen oder Fachbücher bezahlt?', '300 Euro');
    await expect(page.locator('h1')).not.toHaveText('Wie viel hast du für Kurse, Prüfungen oder Fachbücher bezahlt?');
    await page.getByRole('button', { name: 'Lieber tippen' }).click();
    // The pictures know what was said.
    await expect(page.getByLabel('Wie viel hast du für Kurse, Prüfungen oder Fachbücher bezahlt?')).toHaveValue(/300/);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});

test('an empty credit of the service is named, and typing is offered in place of the microphone', async ({ page, request }) => {
  const id = await newCase(request, 'Credit');
  await page.addInitScript(() => {
    // Nobody but the service listens, and the microphone is a tone.
    Object.assign(window, { SpeechRecognition: undefined, webkitSpeechRecognition: undefined });
    navigator.mediaDevices.getUserMedia = () => {
      const context = new AudioContext();
      const tone = context.createOscillator();
      const { stream } = tone.connect(context.createMediaStreamDestination()) as MediaStreamAudioDestinationNode;
      tone.start();
      return Promise.resolve(stream);
    };
    localStorage.setItem('opensteuer.voice', JSON.stringify({ listen: 'fish', speak: 'device', agreed: { fish: 'Fish Audio' }, sensitive: true }));
  });
  await page.route('**/api/assistant/speech', (route) => route.fulfill({ json: { offered: true, providers: { fish: { host: 'x', local: false, listens: true, speaks: false, has_key: true, url: '', voice: '' } } } }));
  await page.route('**/api/assistant/speech/fish/listen', (route) => route.fulfill({ status: 502, json: { detail: 'no_credit' } }));
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('g:job:p1')}`);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await page.getByRole('button', { name: 'Fertig gesprochen' }).click();
    await expect(page.getByRole('alert')).toHaveText('Das Guthaben fürs Zuhören ist leer. Tippe bitte weiter.');
    await expect(page.getByRole('link', { name: 'Guthaben aufladen' })).toHaveAttribute('href', /^https:/);
    await check(page);
    if (process.env.VOICE_SHOTS) await page.screenshot({ path: `${process.env.VOICE_SHOTS}/credit-390.png`, fullPage: true });
    await page.locator('.voice-stage').getByRole('button', { name: 'Lieber tippen' }).click();
    await expect(page.locator('.voice-stage')).toHaveCount(0);
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});

test('a trip is told in one sentence', async ({ page, request }) => {
  const id = await newCase(request, 'Trip');
  const chosen = await request.put(`/api/assessments/${id}/trips/s1/way`, { data: { way: 'trips' } });
  expect(chosen.ok(), await chosen.text()).toBe(true);
  await page.addInitScript(fakeVoice);
  try {
    await page.goto(`/fall/${id}/los?s=${encodeURIComponent('g:job:p1')}`);
    await page.getByRole('button', { name: 'Lieber sprechen' }).click();
    await listening(page);
    await say(page, TILES, 'Dienstreisen');
    await say(page, COMPANY_CAR, 'nein');
    const TRIP = 'Erzähl mir von einer Reise: Wann und wohin?';
    await say(page, TRIP, 'Vom vierten bis sechsten März zur Messe in Kassel, zweihundertvierzig Kilometer');
    // Clearly understood, so nobody asks back: the fields show it, and the rest is a tap.
    await expect(page.getByText('4. bis 6. März: 3 Tage, 2 Nächte')).toBeVisible();
    await page.getByRole('button', { name: 'Weiter', exact: true }).click();
    await expect(page.getByLabel('Wo warst du?')).toHaveValue('Kassel');
  } finally {
    await request.delete(`/api/assessments/${id}`);
  }
});
