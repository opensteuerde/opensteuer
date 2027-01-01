/** Whether the introduction was looked at or skipped on this device. */
const NAME = 'opensteuer.intro';

export const INTRO_PATH = '/einfuehrung';

export function introSeen(): boolean {
  try {
    return localStorage.getItem(NAME) !== null;
  } catch {
    // Without a store it would come back on every page.
    return true;
  }
}

export function markIntroSeen(): void {
  try {
    localStorage.setItem(NAME, '1');
  } catch {
    // Then there is nothing to remember.
  }
}
