// What the host adds to the program: `/host.json` names the language model and the speech service that invited people use
// without a key (docs/app/e5e-browser-edition.md, "Included services"). The program checks the entry (assist/included.py).

/** As JSON, like everything that goes to the program. */
export const NOTHING = 'null';
/** Without an answer the program goes on without the offer. */
const PATIENCE_MS = 4000;

let known: Promise<string> | undefined;

/** The entry `included`, asked once per page; without an answer it is asked again the next time. */
export function includedOf(): Promise<string> {
  known ??= fetch('/host.json', { cache: 'no-cache', signal: AbortSignal.timeout(PATIENCE_MS) })
    .then(async (answer) => JSON.stringify(((await answer.json()) as { included?: unknown }).included ?? null))
    .catch(() => {
      known = undefined;
      return NOTHING;
    });
  return known;
}
