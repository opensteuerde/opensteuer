// The tip somebody is trying out: remembered in the browser until the page with the tips is open again,
// so that it can show what the refund did.

export interface Taken {
  key: string;
  title: string;
  /** Balance before, negative for a refund. */
  before: string;
}

const name = (id: number) => `opensteuer.tip.${id}`;

export function take(id: number, taken: Taken): void {
  try {
    sessionStorage.setItem(name(id), JSON.stringify(taken));
  } catch {
    // Without storage the page only does not mention the difference.
  }
}

export function takenTip(id: number): Taken | null {
  try {
    return JSON.parse(sessionStorage.getItem(name(id)) ?? 'null') as Taken | null;
  } catch {
    return null;
  }
}

export function forgetTaken(id: number): void {
  try {
    sessionStorage.removeItem(name(id));
  } catch {
    // Nothing was stored then.
  }
}
