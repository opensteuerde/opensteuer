import { describe, expect, it } from 'vitest';
import { questionLink, questionOfKey } from './questions';
import { assessment, question } from './test-utils';

describe('questionOfKey', () => {
  const patterns = [question('tp.{taxpayer}.birth_date', 'family'), question('src.{source}.route_{n}_km', 'work', { entity: 'source' })];
  it('finds the concrete question and links to its section', () => {
    const q = questionOfKey(patterns, 'tp.p1.birth_date', assessment.entities, false);
    expect(q?.key).toBe('tp.p1.birth_date');
    expect(q && questionLink(1, q)).toBe('/fall/1/los?frage=tp.p1.birth_date');
  });
  it('handles an index placeholder and returns null for unknown keys', () => {
    expect(questionOfKey(patterns, 'src.s1.route_2_km', [], false)?.key).toBe('src.s1.route_2_km');
    expect(questionOfKey(patterns, 'hh.unknown', [], false)).toBeNull();
  });
  it('names a taxpayer only in joint filing, like the interview', () => {
    const named = [question('tp.{taxpayer}.birth_date', 'family', {
      text: { label: 'Feld', question: 'Wann bist du geboren?', question_named: 'Wann ist {name} geboren?', help: '', where_to_find: '', form: '' },
    })];
    const ask = (joint: boolean) =>
      questionOfKey(named, 'tp.p1.birth_date', assessment.entities, joint)?.text?.question;
    expect(ask(false)).toBe('Wann bist du geboren?');
    expect(ask(true)).toBe('Wann ist Anna geboren?');
  });
});
