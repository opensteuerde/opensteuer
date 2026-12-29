/** An amount that counts up to its value. Readers get the final value at once. */
import { formatMoney } from '../money';
import { useCount, useMotion } from './motion';

/** "-477.00" as whole cents. */
export const toCents = (value: string) => Number(value.replace('.', ''));
const fromCents = (cents: number) => `${Math.trunc(cents / 100)}.${String(cents % 100).padStart(2, '0')}`;

/** `gain`: with a plus and without the cents, for amounts that are whole euros. */
export function Amount({ cents, gain = false }: { cents: number; gain?: boolean }) {
  const shown = useCount(cents, useMotion());
  const text = (value: number) => (gain ? `+ ${formatMoney(fromCents(value)).replace(/,\d\d/, '')}` : formatMoney(fromCents(value)));
  return (
    <>
      <span aria-hidden="true">
        {text(shown)}
      </span>
      <span className="sr-only">{text(cents)}</span>
    </>
  );
}
