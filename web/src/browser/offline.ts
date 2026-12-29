// The service worker (web/browser/sw.js) keeps the page itself for starts without a network. A new version is loaded in the
// background and takes over at the next start, never in the middle of the work.

const PATIENCE_MS = 3_000;

export async function registerOffline(): Promise<void> {
  if (!('serviceWorker' in navigator)) return;
  const known = await navigator.serviceWorker.getRegistration();
  if (known?.waiting) {
    const taken = new Promise<boolean>((resolve) => {
      navigator.serviceWorker.addEventListener('controllerchange', () => resolve(true), { once: true });
      setTimeout(() => resolve(false), PATIENCE_MS);
    });
    known.waiting.postMessage('take over');
    if (await taken) {
      location.reload();
      await new Promise(() => undefined);
    }
  }
  // Not waited for: the start does not depend on it.
  navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).catch((error: unknown) => console.warn('No offline start:', error));
}
