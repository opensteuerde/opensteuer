// What the host adds to the program: `/host.json` names the language model and the speech service that invited people use
// without a key (docs/app/e5e-browser-edition.md, "Included services"). The program checks the entry (assist/included.py).
// A page that is open to everybody only says there where invited people sign in, and where the entry stands for them.

/** As JSON, like everything that goes to the program. */
export const NOTHING = 'null';
/** Without an answer the program goes on without the offer. */
const PATIENCE_MS = 4000;
/** Set once somebody was signed in here: this device asks for the login again by itself. Everybody else never sees one. */
const MEMBER = 'opensteuer.signed-in';
const TRIED = 'opensteuer.signing-in';

export interface Host {
  included?: unknown;
  /** Page for a new passkey. */
  passkey?: string;
  /** Page for signing in, only while nobody is. */
  signIn?: string;
}

let known: Promise<Host> | undefined;

const own = (address: unknown) => (typeof address === 'string' && /^\/[a-z]/.test(address) ? address : undefined);
const load = (address: string) => fetch(address, { cache: 'no-cache', signal: AbortSignal.timeout(PATIENCE_MS) });

async function ask(): Promise<Host> {
  const open = (await (await load('/host.json')).json()) as Record<string, unknown>;
  const members = own(open.members);
  if (!members) return { included: open.included, passkey: own(open.passkey) };
  const signIn = own(open.signIn);
  const answer = await load(members);
  if (answer.status === 401 && signIn) {
    signInAgain(signIn);
    return { signIn };
  }
  if (!answer.ok) return {};
  localStorage.setItem(MEMBER, 'yes');
  sessionStorage.removeItem(TRIED);
  const entry = (await answer.json()) as Record<string, unknown>;
  return { included: entry.included, passkey: own(entry.passkey) };
}

/** Once per tab, so that going back from the login leads to the program and not to the login. */
function signInAgain(address: string) {
  if (!localStorage.getItem(MEMBER) || sessionStorage.getItem(TRIED)) return;
  sessionStorage.setItem(TRIED, 'yes');
  location.assign(signInFrom(address));
}

/** The login leads back to the page somebody comes from. */
export const signInFrom = (address: string) => `${address}?rd=${encodeURIComponent(location.pathname + location.search)}`;

/** Asked once per page; without an answer it is asked again the next time. */
export function hostOf(): Promise<Host> {
  known ??= ask().catch(() => {
    known = undefined;
    return {};
  });
  return known;
}

/** The entry `included`, for the program. */
export const includedOf = async (): Promise<string> => JSON.stringify((await hostOf()).included ?? null);
