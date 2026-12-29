import { describe, expect, it } from 'vitest';
import { need, siblingKey } from './conditions';

describe('need', () => {
  it('maps boolean rules', () => {
    expect(need({ key: 'a.b.c', required: true }, {})).toBe('required');
    expect(need({ key: 'a.b.c', required: false }, {})).toBe('optional');
  });
  it('resolves sibling conditions', () => {
    const q = { key: 'tp.x.church', required: { when: 'member', equals: true } };
    expect(siblingKey(q.key, 'member')).toBe('tp.x.member');
    expect(need(q, { 'tp.x.member': true })).toBe('required');
    expect(need(q, { 'tp.x.member': false })).toBe('hidden');
    expect(need(q, {})).toBe('hidden');
  });
  it('needs only one of two conditions with `either`', () => {
    const q = { key: 'tp.x.c', required: { when: 'a', above: '0', either: { when: 'b', above: '0' } } };
    expect(need(q, { 'tp.x.a': '5' })).toBe('required');
    expect(need(q, { 'tp.x.a': '0', 'tp.x.b': '1' })).toBe('required');
    expect(need(q, { 'tp.x.a': '0', 'tp.x.b': '0' })).toBe('hidden');
    expect(need(q, {})).toBe('hidden');
  });
  it('supports present rules', () => {
    const q = { key: 'tp.x.b', required: { when: 'a', present: true } };
    expect(need(q, { 'tp.x.a': '5' })).toBe('required');
    expect(need(q, {})).toBe('hidden');
  });
});
