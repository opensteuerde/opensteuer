import { useState } from 'react';
import { t } from '../texts';
import { Button, Icon } from '../ui';

/** Copies the text of one line; `label` names the line for screen readers. */
export function CopyButton({ label, text }: { label: string; text: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState('copied');
    } catch {
      setState('failed');
    }
  }
  return (
    <>
      <Button variant="quiet" className="copy" aria-label={t.form.copyLabel(label)} onClick={() => void copy()}>
        <Icon name={state === 'copied' ? 'check' : 'copy'} />
        <span className="copy-word">{state === 'copied' ? t.form.copied : t.form.copy}</span>
      </Button>
      <span aria-live="polite" className={state === 'failed' ? 'ui-field-error' : 'sr-only'}>
        {state === 'copied' ? t.form.copied : state === 'failed' ? t.form.copyFailed : ''}
      </span>
    </>
  );
}
