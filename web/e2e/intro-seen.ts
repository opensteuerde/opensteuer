/** A device on which the introduction was looked at before; intro.spec.ts looks at it itself. */
export const introSeen = (origin: string) => ({ cookies: [], origins: [{ origin, localStorage: [{ name: 'opensteuer.intro', value: '1' }] }] });
