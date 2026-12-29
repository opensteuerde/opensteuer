/** `0.00210000` as "0,0021"; more than eight decimals only if nothing else would be left. */
export function quantity(value: string): string {
  const [whole = '0', fraction = ''] = value.split('.');
  const short = fraction.slice(0, 8).replace(/0+$/, '');
  const shown = short || Number(whole) !== 0 ? short : fraction.replace(/0+$/, '');
  return whole.replace(/\B(?=(\d{3})+$)/g, '.') + (shown ? `,${shown}` : '');
}

/** `1,5` as "1.5"; null if it is no quantity above zero. */
export function parseQuantity(text: string): string | null {
  const plain = text.replace(/\s/g, '');
  if (!/^\d{1,30}(,\d{1,30})?$/.test(plain) || !/[1-9]/.test(plain)) return null;
  return plain.replace(',', '.');
}

const dayFormat = new Intl.DateTimeFormat('de-DE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
export const day = (iso: string) => dayFormat.format(new Date(`${iso}T00:00:00Z`));

/** Name of the file with the prices of a coin in the archive of Kraken, which has its own codes for two coins. */
export const priceFile = (coin: string) => `${{ BTC: 'XBT', DOGE: 'XDG' }[coin] ?? coin}EUR_1440.csv`;
