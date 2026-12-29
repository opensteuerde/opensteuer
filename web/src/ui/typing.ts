// Help while typing: what somebody means is clear from the digits, so nobody has to type the dots.

import { parseMoney } from '../money';

/** The dots of a date come by themselves; the number keys of a phone have none. Taking something back is left alone. */
export function typedDate(before: string, now: string): string {
  if (now.length <= before.length) return now;
  // Typed from habit, although the dot is already there.
  if (before.endsWith('.') && now === `${before}.`) return before;
  const eight = /^(\d{2})(\d{2})(\d{4})$/.exec(now);
  if (eight) return `${eight[1]}.${eight[2]}.${eight[3]}`;
  if (/^\d{2}$/.test(now) || /^\d{1,2}\.\d{2}$/.test(now)) return `${now}.`;
  // The dot was taken back and the next number begins.
  const next = /^(\d{2}|\d{1,2}\.\d{2})(\d)$/.exec(now);
  return next ? `${next[1]}.${next[2]}` : now;
}

/** "51266,5" as it stands on paper: "51.266,50". Null when it stands like that already or is no amount. */
export function groupedAmount(text: string): string | null {
  const parsed = parseMoney(text);
  if (!parsed.ok) return null;
  const [whole = '0', cents] = parsed.value.replace('-', '').split('.');
  const grouped = `${parsed.value.startsWith('-') ? '-' : ''}${whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.')}${cents ? `,${cents.padEnd(2, '0')}` : ''}`;
  return grouped === text ? null : grouped;
}

/** Changes the text of a field the way typing does, so that whoever listens hears of it. */
export function retype(input: HTMLInputElement, text: string): void {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, text);
  input.dispatchEvent(new Event('input', { bubbles: true }));
}
