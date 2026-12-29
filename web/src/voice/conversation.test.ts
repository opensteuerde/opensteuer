import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Conversation, type Turn } from './conversation';
import { fakeVoice } from './fake.testing';
import { VoiceError } from './provider';
import { Script } from './script';
import { say } from './texts';
import type { Thought } from './thinking';
import type { Reading } from './understand';

function turn(over: Partial<Turn<string>> = {}) {
  const answers: string[] = [];
  const commands: string[] = [];
  const it: Turn<string> = {
    question: 'Wie viele Kilometer?',
    hint: 'Nur der Hinweg.',
    help: 'Der kürzeste Weg.',
    understand: (text): Reading<string> => {
      if (text === 'erklär') return { kind: 'command', command: 'explain' };
      if (text === 'weiß nicht') return { kind: 'command', command: 'unknown' };
      if (text === 'pause') return { kind: 'command', command: 'pause' };
      const number = /\d+/.exec(text)?.[0];
      return number ? { kind: 'answer', answer: number } : { kind: 'unclear', say: 'Bitte eine Zahl.' };
    },
    aloud: (n) => `${n} Kilometer`,
    onAnswer: (n) => answers.push(n),
    onCommand: (c) => commands.push(c),
    ...over,
  };
  return { turn: it, answers, commands };
}

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

async function begin(over: Partial<Turn<string>> = {}) {
  const fake = fakeVoice();
  const asked = turn(over);
  const talk = new Conversation<string>(fake.voice, () => undefined);
  talk.ask(asked.turn, false);
  await fake.finish();
  return { ...fake, ...asked, talk };
}

describe('an empty credit', () => {
  it('is named when the device goes on listening', async () => {
    const { talk, said, fail, finish, isListening } = await begin();
    await fail(new VoiceError('moved', 'no_credit'));
    expect(said.at(-1)).toBe(say.movedWithoutCredit);
    expect(talk.state).toMatchObject({ note: say.movedWithoutCredit, spent: true });
    await finish();
    expect(isListening()).toBe(true);
  });

  it('ends listening when nobody else can', async () => {
    const { talk, fail, isListening } = await begin();
    await fail(new VoiceError('no_credit'));
    expect(talk.state).toMatchObject({ activity: 'waiting', problem: 'no_credit', spent: true });
    expect(isListening()).toBe(false);
  });
});

describe('a question', () => {
  it('takes an answer it heard well without asking back, and says it in front of the next question', async () => {
    const script = new Script();
    const place = { name: 'Arbeitsweg', begun: false };
    const fake = fakeVoice();
    const { turn: km, answers, commands } = turn();
    const talk = new Conversation<string>(fake.voice, () => undefined, undefined, script);
    talk.ask(km, false, script.before(place));
    await fake.finish();
    await fake.hear('18');
    expect(answers).toEqual(['18']);
    expect(talk.state.offer).toBeNull();
    script.stored();
    talk.ask({ ...km, question: 'Wie viele Tage?' }, false, script.before(place));
    expect(fake.said.at(-1)).toBe('18 Kilometer, gut. Wie viele Tage?');
    await fake.finish();
    // Only here is a "no" about the answer before.
    await fake.hear('nein');
    expect(commands).toEqual(['back']);
    expect(fake.state.overlap).toBe(false);
  });

  it('asks back when it was not sure of it, or when the answer is a long story', async () => {
    const { talk, said, answers, unsure, hear, finish } = await begin();
    await unsure('18');
    expect(said).toEqual(['Wie viele Kilometer?', '18 Kilometer, richtig?']);
    expect(talk.state.offer?.answer).toBe('18');
    expect(answers).toEqual([]);
    await finish();
    await hear('ja');
    expect(answers).toEqual(['18']);
    const story = await begin();
    await story.hear('Also ich bin da ja vor einer ganzen Weile umgezogen und seitdem sind es so ungefähr 18 Kilometer bis dorthin');
    expect([story.answers, story.talk.state.offer?.answer]).toEqual([[], '18']);
  });

  it('takes a yes or no at once and asks only when it was unsure', async () => {
    const yesNo = { yesNo: true, understand: (): Reading<string> => ({ kind: 'answer', answer: 'ja' }), aloud: (x: string) => x };
    for (const text of ['Ja, genau.', 'ja, im Januar']) {
      const clear = await begin(yesNo);
      await clear.hear(text);
      expect(clear.answers).toEqual(['ja']);
      expect(clear.said).toHaveLength(1);
    }
    const doubtful = await begin(yesNo);
    await doubtful.unsure('ja');
    expect(doubtful.answers).toEqual([]);
    await doubtful.finish();
    await doubtful.hear('ja');
    expect(doubtful.answers).toEqual(['ja']);
  });

  it('never listens before the last word was said', async () => {
    const fake = fakeVoice();
    new Conversation<string>(fake.voice, () => undefined).ask(turn().turn, true);
    await vi.advanceTimersByTimeAsync(5000);
    expect(fake.isListening()).toBe(false);
    expect(fake.said).toEqual(['Wie viele Kilometer? Nur der Hinweg.']);
    await fake.finish();
    expect(fake.isListening()).toBe(true);
  });

  it('stops talking at a tap and listens', async () => {
    const fake = fakeVoice();
    const talk = new Conversation<string>(fake.voice, () => undefined);
    talk.ask(turn().turn, false);
    await vi.advanceTimersByTimeAsync(10);
    talk.tap();
    await vi.advanceTimersByTimeAsync(500);
    expect(fake.isListening()).toBe(true);
    talk.tap();
    expect(fake.state.ends).toBe(1);
  });

  it.each(['nein, 20', 'ja, 20'])('takes "%s" as a correction', async (text) => {
    const { hear, unsure, finish, answers } = await begin();
    await unsure('18');
    await finish();
    await hear(text);
    expect(answers).toEqual(['20']);
  });

  it('asks again after a no', async () => {
    const { hear, unsure, finish, answers, talk, said } = await begin();
    await unsure('18');
    await finish();
    await hear('nein');
    expect(talk.state.offer).toBeNull();
    expect(said.at(-1)).toBe(say.again);
    expect(answers).toEqual([]);
  });

  it('takes nothing but a yes while a value waits', async () => {
    const { hear, unsure, finish, answers, talk } = await begin();
    await unsure('18');
    await finish();
    await hear('äh, vielleicht');
    expect(answers).toEqual([]);
    expect(talk.state.offer?.answer).toBe('18');
  });

  it('gives up asking after three answers nobody understood', async () => {
    const { hear, finish, talk, isListening } = await begin();
    for (const text of ['blau', 'grün', 'gelb']) {
      await hear(text);
      await finish();
    }
    expect(isListening()).toBe(false);
    expect(talk.state).toMatchObject({ activity: 'waiting', note: say.tooOften });
  });

  it('waits once through silence, then for a tap', async () => {
    const { hear, talk, isListening } = await begin();
    await hear('');
    expect(isListening()).toBe(true);
    await hear('');
    expect(talk.state).toMatchObject({ activity: 'waiting', note: say.nothingHeard });
    talk.tap();
    await vi.advanceTimersByTimeAsync(10);
    expect(isListening()).toBe(true);
  });

  it('explains, hands wishes on and pauses', async () => {
    const { hear, finish, said, commands, talk } = await begin();
    await hear('erklär');
    expect(said.at(-1)).toBe('Der kürzeste Weg. Zurück zur Frage. Wie viele Kilometer?');
    await finish();
    await hear('pause');
    expect(talk.state).toMatchObject({ activity: 'waiting', paused: true });
    talk.repeat();
    await finish();
    await hear('weiß nicht');
    expect(commands).toEqual(['unknown']);
  });

  it('says what is wrong with the microphone', async () => {
    const { fail, talk } = await begin();
    await fail(new VoiceError('denied'));
    expect(talk.state).toMatchObject({ activity: 'waiting', problem: 'denied' });
  });

  it('goes on with the device when a service fails', async () => {
    const { fail, talk, said, isListening, finish } = await begin();
    await fail(new VoiceError('moved'));
    expect(said.at(-1)).toBe(say.moved);
    await finish();
    expect(isListening()).toBe(true);
    expect(talk.state.problem).toBeNull();
  });

  it('says that its voice is gone and still listens', async () => {
    const fake = fakeVoice();
    const talk = new Conversation<string>({ ...fake.voice, speaker: { receiver: { local: true }, speak: () => Promise.reject(new VoiceError('network')) } }, () => undefined);
    talk.ask(turn().turn, false);
    await vi.advanceTimersByTimeAsync(10);
    expect(talk.state.note).toBe(say.silent);
    expect(fake.isListening()).toBe(true);
  });

  it('answers a doubt and comes back to the value that waits', async () => {
    const explain = vi.fn(() => Promise.resolve('Der Weg senkt die Steuer.'));
    const { hear, unsure, finish, said, talk, answers } = await begin({ explain });
    await unsure('18');
    await finish();
    await hear('Warum fragst du das?');
    expect(explain).toHaveBeenCalledWith('why', 'Warum fragst du das?');
    expect(said.at(-1)).toMatch(/^Der Weg senkt die Steuer\. 18 Kilometer, /);
    expect(talk.state.offer?.answer).toBe('18');
    await finish();
    await hear('ja');
    expect(answers).toEqual(['18']);
  });

  it('goes back to an answer that is named', async () => {
    const way = vi.fn();
    const goTo = vi.fn(() => way);
    const { hear, answers, isListening } = await begin({ goTo });
    await hear('zurück zu den Kilometern');
    expect(goTo).toHaveBeenCalledWith(['kilometern']);
    expect(way).toHaveBeenCalledOnce();
    expect([answers, isListening()]).toEqual([[], false]);
  });

  it('asks only again for the part that was wrong', async () => {
    const { hear, unsure, finish, talk } = await begin({ many: () => true, without: (_, words) => (words.includes('datum') ? 'rest' : null), aloud: (n) => n });
    await unsure('18');
    await finish();
    await hear('das Datum stimmt nicht');
    expect(talk.state.offer?.answer).toBe('rest');
  });

  it('hears nothing any more once it was stopped', async () => {
    const { talk, answers, isListening } = await begin();
    talk.stop();
    await vi.advanceTimersByTimeAsync(500);
    expect(isListening()).toBe(false);
    expect(answers).toEqual([]);
  });

  it('works without a voice of its own', async () => {
    const fake = fakeVoice();
    new Conversation<string>({ ...fake.voice, speaker: null }, () => undefined).ask(turn().turn, true);
    await vi.advanceTimersByTimeAsync(10);
    expect(fake.isListening()).toBe(true);
  });
});

describe('a sentence with more than one answer', () => {
  type Answers = Record<string, string>;
  /** Asks for the kilometres; the model finds what the test says. */
  async function told(thought: Thought<Answers> | null, over: Partial<Turn<Answers>> = {}) {
    const fake = fakeVoice();
    const kept: Answers[] = [];
    const answers: Answers[] = [];
    const script = new Script();
    let left = 0;
    const km: Turn<Answers> = {
      question: 'Wie viele Kilometer?',
      understand: () => ({ kind: 'unclear', say: 'Bitte eine Zahl.' }),
      think: () => Promise.resolve(thought),
      fulfils: (answer) => 'km' in answer,
      keep: (answer) => void kept.push(answer),
      goOn: () => void (left += 1),
      aloud: (answer) => Object.entries(answer).map(([name, n]) => `${n} ${name}`).join(' und '),
      onAnswer: (answer) => void answers.push(answer),
      onCommand: () => undefined,
      ...over,
    };
    const talk = new Conversation<Answers>(fake.voice, () => undefined, undefined, script);
    talk.ask(km, false);
    await fake.finish();
    await fake.hear('Ich fahre mit der Bahn');
    return { ...fake, talk, kept, answers, left: () => left };
  }

  it('takes everything that is sure', async () => {
    const { answers, talk } = await told({ sure: { km: '20', Tage: '180' }, unsure: null });
    expect(answers).toEqual([{ km: '20', Tage: '180' }]);
    expect(talk.state.offer).toBeNull();
  });

  it('names what is sure and asks once about the rest', async () => {
    const { answers, kept, said, finish, hear } = await told({ sure: { km: '20' }, unsure: { Tage: '180' } });
    expect(kept).toEqual([{ km: '20' }]);
    expect(said.at(-1)).toBe('20 km, gut. 180 Tage, richtig?');
    await finish();
    await hear('ja');
    expect(answers).toEqual([{ Tage: '180' }]);
  });

  it('goes on after a no when the question itself was answered', async () => {
    const { answers, finish, hear, left } = await told({ sure: { km: '20' }, unsure: { Tage: '180' } });
    await finish();
    await hear('nein');
    expect([answers, left()]).toEqual([[], 1]);
  });

  it('keeps an answer to another question and asks its own again', async () => {
    const { answers, kept, said } = await told({ sure: { Tage: '180' }, unsure: null });
    expect([answers, kept]).toEqual([[], [{ Tage: '180' }]]);
    expect(said.at(-1)).toBe('180 Tage, gut. Wie viele Kilometer?');
    const unsure = await told({ sure: null, unsure: { Tage: '180' } });
    await unsure.finish();
    unsure.talk.confirm();
    await unsure.finish();
    expect([unsure.answers, unsure.kept]).toEqual([[], [{ Tage: '180' }]]);
    expect(unsure.said.at(-1)).toBe('Wie viele Kilometer?');
  });

  it('goes on as without a model when none answers', async () => {
    const { said, answers } = await told(null);
    expect(said.at(-1)).toBe('Bitte eine Zahl.');
    expect(answers).toEqual([]);
  });

  it('stops thinking when the person pauses', async () => {
    const { talk, answers } = await told(null, { think: () => new Promise((resolve) => setTimeout(() => resolve({ sure: { km: '9' }, unsure: null }), 3000)) });
    expect(talk.state.activity).toBe('thinking');
    talk.pause();
    await vi.advanceTimersByTimeAsync(4000);
    expect(answers).toEqual([]);
    expect(talk.state.paused).toBe(true);
  });
});

it('corrects the answer before with "Nein, 20 Kilometer" and asks its question again', async () => {
  const script = new Script();
  const place = { name: 'Arbeitsweg', begun: false };
  const fake = fakeVoice();
  const corrected: string[] = [];
  const { turn: days, answers } = turn({ question: 'Wie viele Tage?', correct: (text) => (/^20 /.test(text) ? (corrected.push(text), '20 Kilometer') : null) });
  const talk = new Conversation<string>(fake.voice, () => undefined, undefined, script);
  script.before(place);
  script.took('30 Kilometer');
  script.stored();
  talk.ask(days, false, script.before(place));
  await fake.finish();
  await fake.hear('Nein, 20 Kilometer');
  expect(corrected).toEqual(['20 Kilometer']);
  expect(answers).toEqual([]);
  expect(fake.said.at(-1)).toBe('20 Kilometer, alles klar. Wie viele Tage?');
});
