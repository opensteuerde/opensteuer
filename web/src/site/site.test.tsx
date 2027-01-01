import { readFileSync } from 'node:fs';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { compute } from './calculators';
import type { Guide, Page } from './guide-types';
import type { Operator } from './operator';

const BASE: Operator = JSON.parse(readFileSync('site/operator.example.json', 'utf8'));
const OPEN: Operator = { ...BASE, launched: true, app: 'https://app.example.org' };

async function build(operator: Operator) {
  vi.resetModules();
  vi.stubGlobal('__OPERATOR__', operator);
  const { pages, texts } = await import('./pages');
  const list = pages();
  const dom = (html: string) => new DOMParser().parseFromString(html, 'text/html');
  return { list, texts: texts(), whole: (page: (typeof list)[number]) => dom(`${page.before ?? ''}${page.html}${page.after ?? ''}`) };
}
const hrefs = (page: Document) => [...page.querySelectorAll('a')].map((link) => link.getAttribute('href') as string);

beforeEach(() => vi.unstubAllGlobals());

describe('before the start', () => {
  it('has four pages and no way into the program', async () => {
    const { list, texts, whole } = await build(BASE);
    expect(list.map((page) => page.path)).toEqual(['/', '/impressum/', '/datenschutz/', '/404.html']);
    expect(texts).toEqual({});
    const all = list.flatMap((page) => hrefs(whole(page)));
    expect(all.filter((href) => !/^(\/|#|mailto:)/.test(href))).toEqual([]);
    expect(list[0]?.html).toContain('Bald online');
  });
});

describe('after the start', async () => {
  const { list, texts, whole } = await build(OPEN);
  const { guides } = await import('./guides');
  const { info } = await import('./info');
  const paths = new Set(list.map((page) => page.path));

  it('leads to the program and never says that it is coming', () => {
    for (const page of list) {
      expect(hrefs(whole(page)), page.path).toContain('https://app.example.org/start');
      expect(page.html, page.path).not.toMatch(/Bald online|kommt bald/);
    }
  });

  it('has no dead link and no id twice', () => {
    for (const page of list) {
      const document = whole(page);
      const ids = [...document.querySelectorAll('[id]')].map((element) => element.id);
      expect(ids.filter((id, i) => ids.indexOf(id) !== i), page.path).toEqual([]);
      for (const href of hrefs(document)) {
        if (href.startsWith('#')) expect(ids, `${page.path} ${href}`).toContain(href.slice(1));
        else if (href.startsWith('/')) expect(paths, `${page.path} ${href}`).toContain(href);
      }
    }
  });

  it('can be reached from every other page', () => {
    for (const page of list) {
      const here = new Set(hrefs(whole(page)));
      expect([...paths].filter((path) => path !== '/404.html' && !here.has(path)), page.path).toEqual([]);
    }
  });

  it('says nothing about addresses that do not exist yet', () => {
    const all = list.map((page) => page.html + page.data).join('') + Object.values(texts).join('');
    expect(all).not.toMatch(/App Store|git clone|docker compose up|Quellcode \(AGPL\)/);
  });

  it('mentions source code and store once they have an address', async () => {
    const source = 'https://code.example.org/opensteuer';
    const store = 'https://apps.apple.com/de/app/opensteuer/id1';
    const { list: full, whole: read } = await build({ ...OPEN, source, store });
    const links = full.flatMap((page) => hrefs(read(page)));
    expect(links).toContain(source);
    expect(links).toContain(store);
    expect(full.map((page) => page.html).join('')).toContain(`git clone ${source}`);
  });

  it('loads nothing from elsewhere and sets no form that sends', () => {
    for (const page of list) {
      const document = whole(page);
      expect([...document.querySelectorAll('[src], link, iframe, form[action]')], page.path).toEqual([]);
      expect(page.html, page.path).not.toMatch(/url\(|@import/);
    }
  });

  it('has its own title, description and one heading on every page', () => {
    const seen = new Set<string>();
    for (const page of list) {
      expect(page.title.length, page.title).toBeLessThanOrEqual(70);
      expect(page.description.length, page.description).toBeLessThanOrEqual(160);
      expect(whole(page).querySelectorAll('h1'), page.path).toHaveLength(1);
      for (const text of [page.title, page.description]) {
        expect(seen, text).not.toContain(text);
        seen.add(text);
      }
    }
  });

  it('puts only what the page shows into the structured data', () => {
    for (const page of list.filter((one) => one.data)) {
      const text = whole(page).body.textContent?.replaceAll('\u00ad', '') ?? '';
      const nodes = JSON.parse(page.data as string)['@graph'] as Array<Record<string, unknown>>;
      for (const node of nodes) {
        if (node['@type'] === 'FAQPage')
          for (const { name, acceptedAnswer } of node.mainEntity as Array<{ name: string; acceptedAnswer: { text: string } }>) {
            expect(text, page.path).toContain(name);
            expect(text, page.path).toContain(acceptedAnswer.text);
          }
        if (node['@type'] === 'Article') expect(text, page.path).toContain(node.headline);
      }
    }
  });

  it('fills in every figure', () => {
    for (const page of list) expect(whole(page).body.textContent, page.path).not.toMatch(/[{}[\]]|undefined|NaN/);
    for (const text of Object.values(texts)) expect(text).not.toMatch(/\{[\w.:|€%#-]+\}|undefined|NaN/);
  });

  it('has a picture for every page that names one', () => {
    for (const page of list) if (page.picture) expect(readFileSync(`site/static/bilder/${page.picture}.png`).length, page.picture).toBeGreaterThan(1000);
  });

  /** A figure of the law comes from the rule files. Free are paragraphs, years and the names of systems and keys. */
  const typed = (text: string) =>
    text
      .replace(/\{[^{}]+\}|\]\([^)]*\)/g, '')
      .replace(/§+\s?\d+[a-z]?(\s(Abs\.|Satz|Nr\.)\s?\d+)*/g, '')
      .replace(/\b20\d\d\b|\bF12\b|iOS\s18|macOS\s15/g, '')
      .match(/.{0,30}(\d|\b(zehn|zwanzig|dreißig|fünfzig|achtzig|hundert|tausend)\w*\s(Prozent|Euro|Cent)).{0,20}/g) ?? [];
  const words = (page: Omit<Page, 'path'> & Partial<Guide>) => {
    const { title, description, heading, answer, questions, example } = page;
    return JSON.stringify([title, description, heading, answer, questions, example, page.blocks.map(({ code: _, ...block }) => block)]).replaceAll('\\u00a0', ' ');
  };

  it.each([...guides, ...info(OPEN)].map((page) => [page.name, page] as const))('has no figure typed by hand: %s', (_, page) => {
    expect(typed(words(page))).toEqual([]);
  });

  it('has no figure typed by hand on the start page', () => {
    const source = readFileSync('src/landing/texts.ts', 'utf8').split('\n').filter((line) => !/^\s*(\/\*|\*|\/\/)|localhost|demo\.balances/.test(line)).join('\n');
    expect(typed(source.replace(/\$\{[^}]+\}/g, '').replace(/',00'/g, ''))).toEqual([]);
  });

  it('answers in at most two sentences and keeps sentences short', () => {
    for (const page of [...guides, ...info(OPEN)]) {
      const sentences = (text: string) => text.replace(/\{[^{}]+\}/g, 'x').replace(/\]\([^)]*\)/g, '').split(/(?<=[.?!])\s+(?=[A-ZÄÖÜ„])/);
      expect(sentences(page.answer).length, page.name).toBeLessThanOrEqual(2);
      const texts = [page.answer, ...page.blocks.flatMap((block) => [...(block.text ?? []), ...(block.list ?? []), ...(block.steps ?? []).map(([, text]) => text)]), ...(page.questions ?? []).map(([, text]) => text)];
      for (const sentence of texts.flatMap(sentences)) expect(sentence.split(/\s+/).length, sentence).toBeLessThanOrEqual(24);
    }
  });

  it('keeps the start values of a calculator inside its limits', async () => {
    const { FORMS } = await import('./Calculator');
    for (const [name, form] of Object.entries(FORMS)) expect(compute(name as keyof typeof FORMS, Object.fromEntries(form.fields.map((field) => [field.name, field.start])), form.params()), name).toBeGreaterThan(0);
  });
});
