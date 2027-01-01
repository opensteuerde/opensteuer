import { useId, useState, useSyncExternalStore } from 'react';
import { t } from '../texts';
import { Button, Icon } from '../ui';

/** The button whose text lies in the clipboard: only one line can say "copied", and it says so until the next one. */
let copied: string | null = null;
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};
function say(id: string | null) {
  copied = id;
  listeners.forEach((listener) => listener());
}

interface Props {
  /** Names the line for screen readers. */
  label: string;
  text: string;
  /** Shown on the button: the whole value is the place to press. */
  value?: string | null;
}

/** Copies the text of one line. */
export function CopyButton({ label, text, value }: Props) {
  // The text belongs to it: a value that changed since is not the one in the clipboard.
  const id = `${useId()}${text}`;
  const done = useSyncExternalStore(subscribe, () => copied) === id;
  const [failed, setFailed] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setFailed(false);
      say(id);
    } catch {
      setFailed(true);
      say(null);
    }
  }
  return (
    <>
      <Button variant="quiet" className={value ? 'copy copy--value' : 'copy'} data-copied={done || undefined} aria-label={value ? `${label}: ${value} ${(done ? t.form.copied : t.form.copy).toLowerCase()}` : t.form.copyLabel(label)} onClick={() => void copy()}>
        {value && <strong>{value}</strong>}{' '}
        <span className="copy-state">
          <Icon name={done ? 'check' : 'copy'} />
          <span className="copy-word">{done ? t.form.copied : t.form.copy}</span>
        </span>
      </Button>
      <span aria-live="polite" className={failed ? 'ui-field-error' : 'sr-only'}>
        {done ? t.form.copied : failed ? t.form.copyFailed : ''}
      </span>
    </>
  );
}
