import { describe, expect, it } from 'vitest';
import { phrases } from './phrases';
import { ending, Script, type Place } from './script';
import { say, v } from './texts';

const place = (over: Partial<Place> = {}): Place => ({ group: 'job', name: 'Arbeitsweg', begun: false, ...over });

describe('the script', () => {
  it('greets once, says what it is, and bridges to a new area', () => {
    const script = new Script();
    expect(script.before(place({ group: 'about', name: 'Über dich' }))).toBe(`${phrases.greeting} ${phrases.way}`);
    expect(script.before(place({ group: 'about' }))).toBe('');
    script.stored();
    expect(script.before(place())).toBe('Gut. Jetzt geht es um deine Arbeit.');
    script.stored();
    expect(script.before(place())).toBe('');
  });

  it('says where they were, for a case of yesterday and after a break', () => {
    const script = new Script();
    expect(script.before(place({ begun: true }))).toBe(`${phrases.greetingBack} Wir waren bei: Arbeitsweg.`);
    script.pause();
    expect(script.before(place())).toBe('Wir waren bei: Arbeitsweg.');
  });

  it('tells one tip for an area, and whom it is about', () => {
    const script = new Script();
    script.before(place({ group: 'about' }));
    expect(script.before(place({ about: 'Anna', tip: 'Heb die Belege auf.' }))).toBe('Jetzt geht es um deine Arbeit. Es geht um Anna. Ein Tipp: Heb die Belege auf.');
    expect(script.before(place({ about: 'Anna', tip: 'Noch einer.' }))).toBe('');
  });

  it('uses no sentence twice before all had their turn', () => {
    const script = new Script();
    for (const list of [phrases.stored, phrases.one, phrases.plain, phrases.many, phrases.back]) {
      const said = list.map(() => script.pick(list[0] as string, list));
      expect(new Set(said).size).toBe(list.length);
      expect(script.pick(list[0] as string, list)).not.toBe(said.at(-1));
    }
  });

  it('keeps a value as it is, and is silent about one it may not say', () => {
    expect(new Script().check('18 $& Kilometer', false)).toBe('18 $& Kilometer, richtig?');
    expect(['Ja', 'Nein', 'Nichts davon'].map((said, i) => { const script = new Script(); for (let n = 0; n < i; n++) script.check('Ja', false); return script.check(said, false); })).toEqual(['Also ja, richtig?', 'Du sagst nein. Stimmt das?', 'Nichts davon, habe ich das richtig verstanden?']);
    expect(new Script().check('', false)).toBe(phrases.onScreen);
  });
});

describe('the end', () => {
  const outcome = { blocked: false, open: [], sign: -1, amount: '812,40 €', preliminary: false };
  it('names the result of the engine, or what is missing instead', () => {
    expect(ending(outcome)).toContain('bekommst du 812,40 € zurück');
    expect(ending({ ...outcome, sign: 1, preliminary: true })).toMatch(/812,40 € nachzahlen.*vorläufig/);
    const open = ending({ ...outcome, open: ['Arbeitsweg', 'Arbeitsweg', 'Spenden', 'Bank', 'Kind', 'Haus'] });
    expect(open).toContain('Arbeitsweg, Spenden, Bank und weitere Punkte');
    expect(open).not.toContain('812');
    for (const none of [{ blocked: true }, { amount: null }]) expect(ending({ ...outcome, ...none })).toBe(phrases.end.blocked);
  });
});

describe('what Batzi says', () => {
  const texts: string[] = [];
  const collect = (value: unknown): void => {
    if (typeof value === 'string') texts.push(value);
    else if (typeof value === 'function') texts.push((value as (...given: string[]) => string)('Anna', 'Anna'));
    else if (value && typeof value === 'object') Object.values(value).forEach(collect);
  };
  collect(phrases);
  collect(say);

  it('is short: no sentence over 20 words', () => {
    const long = texts.flatMap((text) => text.split(/[.!?:](?:\s|$)/)).filter((sentence) => sentence.split(/\s+/).length > 20);
    expect(long).toEqual([]);
  });

  it('never calls itself a tax advisor', () => {
    collect(v);
    expect(texts.filter((text) => /steuerberat|berater/i.test(text))).toEqual([]);
    expect(phrases.greeting).toMatch(/ein Programm.*ersetze keine Beratung/);
  });
});

it('says a sentence for the hands once, until a question came between', () => {
  const script = new Script();
  expect([script.fresh(phrases.filled), script.fresh(phrases.filled), script.fresh(phrases.check), script.fresh(phrases.filled)]).toEqual([true, false, true, true]);
  script.before(place());
  expect(script.fresh(phrases.filled)).toBe(true);
});
