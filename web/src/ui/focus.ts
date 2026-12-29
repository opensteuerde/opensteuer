// Focus rings only for keyboard use. Browsers also match :focus-visible after a script moves the
// focus, so the last input device is tracked on <html data-modality>.

const NAVIGATION = ['Tab', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'];

export function trackInputModality(doc: Document = document): () => void {
  const root = doc.documentElement;
  const set = (modality: 'keyboard' | 'pointer') => {
    root.dataset.modality = modality;
  };
  const key = (event: KeyboardEvent) => {
    if (NAVIGATION.includes(event.key)) set('keyboard');
  };
  const pointer = () => set('pointer');
  set('pointer');
  doc.addEventListener('keydown', key, true);
  doc.addEventListener('pointerdown', pointer, true);
  return () => {
    doc.removeEventListener('keydown', key, true);
    doc.removeEventListener('pointerdown', pointer, true);
  };
}
