// Money is never a JS number: amounts are canonical decimal strings ("1234.5", "-12", "0.07").

export type MoneyParse =
  | { ok: true; value: string }
  | { ok: false; error: 'empty' | 'format' | 'decimals' };

const GROUPED = /^\d{1,3}(\.\d{3})+$/;
const PLAIN = /^\d+$/;

/** Parses German input ("1.234,50", "-12", "1234,5") into a canonical string. Never rounds. */
export function parseMoney(input: string): MoneyParse {
  let text = input.replace(/[\s ]/g, '').replace(/€$/, '').replace('−', '-');
  if (text === '') return { ok: false, error: 'empty' };
  let negative = false;
  if (text.startsWith('-')) {
    negative = true;
    text = text.slice(1);
  }
  const parts = text.split(',');
  if (parts.length > 2) return { ok: false, error: 'format' };
  const whole = parts[0] ?? '';
  const fraction = parts[1];
  if (!(PLAIN.test(whole) || GROUPED.test(whole))) return { ok: false, error: 'format' };
  if (fraction !== undefined && !PLAIN.test(fraction)) return { ok: false, error: 'format' };
  if (fraction !== undefined && fraction.length > 2) return { ok: false, error: 'decimals' };
  const digits = whole.replace(/\./g, '').replace(/^0+(?=\d)/, '');
  const decimals = (fraction ?? '').replace(/0+$/, '');
  const magnitude = decimals ? `${digits}.${decimals}` : digits;
  const isZero = /^0(\.0*)?$/.test(magnitude);
  return { ok: true, value: negative && !isZero ? `-${magnitude}` : magnitude };
}

const CANONICAL = /^(-)?(\d+)(?:\.(\d+))?$/;

function split(value: string): { negative: boolean; whole: string; cents: string } {
  const match = CANONICAL.exec(value);
  if (!match) throw new Error(`Not a canonical amount: ${value}`);
  const fraction = match[3] ?? '';
  if (fraction.length > 2 && /[1-9]/.test(fraction.slice(2))) {
    throw new Error(`More than two decimals: ${value}`);
  }
  return { negative: match[1] === '-', whole: (match[2] ?? '0').replace(/^0+(?=\d)/, ''), cents: fraction.padEnd(2, '0').slice(0, 2) };
}

/** Canonical form of a plain decimal string ("0.00" and "0" both give "0"); null when it is no decimal. */
export function canonicalDecimal(value: string): string | null {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!m) return null;
  const whole = (m[2] ?? '0').replace(/^0+(?=\d)/, '');
  const fraction = (m[3] ?? '').replace(/0+$/, '');
  const body = fraction ? `${whole}.${fraction}` : whole;
  return body === '0' ? '0' : `${m[1]}${body}`;
}

/** "1234.5" -> "1.234,50" (no unit). */
export function formatMoneyPlain(value: string): string {
  const { negative, whole, cents } = split(value);
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const isZero = /^0*$/.test(whole) && cents === '00';
  return `${negative && !isZero ? '−' : ''}${grouped},${cents}`;
}

/** "1234.5" -> "1.234,50 €". */
export function formatMoney(value: string): string {
  return `${formatMoneyPlain(value)} €`;
}

/** Absolute value of a canonical amount, still a string. */
export function absMoney(value: string): string {
  return value.startsWith('-') ? value.slice(1) : value;
}

/** Sign of a canonical amount: -1, 0 or 1. */
export function signOf(value: string): -1 | 0 | 1 {
  const { negative, whole, cents } = split(value);
  if (/^0*$/.test(whole) && cents === '00') return 0;
  return negative ? -1 : 1;
}

/** Canonical amount to whole cents. Only for display work such as the count-up of the result. */
export function toCents(value: string): bigint {
  const { negative, whole, cents } = split(value);
  const total = BigInt(whole) * 100n + BigInt(cents);
  return negative ? -total : total;
}

/** Whole cents back to a canonical amount with two decimals ("-1234.50"). */
export function fromCents(cents: bigint): string {
  const negative = cents < 0n;
  const magnitude = negative ? -cents : cents;
  const text = `${magnitude / 100n}.${String(magnitude % 100n).padStart(2, '0')}`;
  return negative && magnitude !== 0n ? `-${text}` : text;
}
