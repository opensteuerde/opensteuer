import { useSyncExternalStore } from 'react';

/** True from the given viewport width on; false where the browser cannot tell. */
export function useWide(minWidth: number): boolean {
  const query = `(min-width: ${minWidth}px)`;
  const list = () => (typeof window.matchMedia === 'function' ? window.matchMedia(query) : null);
  return useSyncExternalStore(
    (changed) => {
      const media = list();
      media?.addEventListener('change', changed);
      return () => media?.removeEventListener('change', changed);
    },
    () => list()?.matches ?? false,
    () => false,
  );
}
