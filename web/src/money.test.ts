import { describe, expect, it } from 'vitest';
import { absMoney, formatMoney, formatMoneyPlain, fromCents, parseMoney, signOf, toCents } from './money';

const ok = (value: string) => ({ ok: true, value });

describe('parseMoney', () => {
  it('parses plain and German notation', () => {
    expect(parseMoney('1234')).toEqual(ok('1234'));
    expect(parseMoney('1234,5')).toEqual(ok('1234.5'));
    expect(parseMoney('1.234,50')).toEqual(ok('1234.5'));
    expect(parseMoney('1.234.567,89')).toEqual(ok('1234567.89'));
    expect(parseMoney('1.234')).toEqual(ok('1234'));
    expect(parseMoney(' 12,00 € ')).toEqual(ok('12'));
    expect(parseMoney('0,07')).toEqual(ok('0.07'));
    expect(parseMoney('007')).toEqual(ok('7'));
  });
  it('handles negative values', () => {
    expect(parseMoney('-1.234,50')).toEqual(ok('-1234.5'));
    expect(parseMoney('−5')).toEqual(ok('-5'));
    expect(parseMoney('-0')).toEqual(ok('0'));
    expect(parseMoney('-0,00')).toEqual(ok('0'));
  });
  it('rejects more than two decimals instead of rounding', () => {
    expect(parseMoney('1,234')).toEqual({ ok: false, error: 'decimals' });
    expect(parseMoney('0,005')).toEqual({ ok: false, error: 'decimals' });
  });
  it('rejects empty input', () => {
    expect(parseMoney('')).toEqual({ ok: false, error: 'empty' });
    expect(parseMoney('   ')).toEqual({ ok: false, error: 'empty' });
  });
  it('rejects malformed input', () => {
    for (const bad of ['abc', '1,2,3', '1.5', '12.34.5', ',5', '1e5', '--1', '1,5x', '1.23']) {
      expect(parseMoney(bad), bad).toEqual({ ok: false, error: 'format' });
    }
  });
});

describe('formatMoney', () => {
  it('formats with thousands separator and two decimals', () => {
    expect(formatMoneyPlain('1234.5')).toBe('1.234,50');
    expect(formatMoneyPlain('0')).toBe('0,00');
    expect(formatMoneyPlain('1234567.89')).toBe('1.234.567,89');
    expect(formatMoneyPlain('999')).toBe('999,00');
    expect(formatMoneyPlain('1000.00')).toBe('1.000,00');
  });
  it('adds the euro sign with a non-breaking space', () => {
    expect(formatMoney('548')).toBe('548,00 €');
  });
  it('shows negatives with a minus sign and never a negative zero', () => {
    expect(formatMoneyPlain('-1234.5')).toBe('−1.234,50');
    expect(formatMoneyPlain('-0.00')).toBe('0,00');
  });
  it('refuses values that would need rounding', () => {
    expect(() => formatMoneyPlain('1.005')).toThrow();
    expect(formatMoneyPlain('1.500')).toBe('1,50');
    expect(() => formatMoneyPlain('abc')).toThrow();
  });
  it('round-trips with parseMoney', () => {
    for (const value of ['0', '12.5', '-1234.56', '1000000']) {
      expect(parseMoney(formatMoneyPlain(value))).toEqual(ok(value));
    }
  });
});

describe('toCents and fromCents', () => {
  it('converts both ways without a number', () => {
    expect(toCents('4048.00')).toBe(404800n);
    expect(toCents('-12.5')).toBe(-1250n);
    expect(toCents('0.07')).toBe(7n);
    expect(fromCents(-1250n)).toBe('-12.50');
    expect(fromCents(7n)).toBe('0.07');
    expect(fromCents(0n)).toBe('0.00');
    expect(fromCents(toCents('123456789012.34'))).toBe('123456789012.34');
  });
});

describe('absMoney and signOf', () => {
  it('works on strings', () => {
    expect(absMoney('-548')).toBe('548');
    expect(absMoney('548')).toBe('548');
    expect(signOf('-0.01')).toBe(-1);
    expect(signOf('0.00')).toBe(0);
    expect(signOf('12')).toBe(1);
  });
});
