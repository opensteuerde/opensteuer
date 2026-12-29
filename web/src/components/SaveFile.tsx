/** A file that the API makes: a plain link with a server, otherwise fetched first and then handed over as a download. */
import { useState, type ReactNode } from 'react';
import { useEdition } from '../edition';
import { request } from '../transport';
import { t } from '../texts';

/** Hands over a file; false if the person decided against it. */
type Saving = (content: Blob, name: string) => Promise<boolean>;

/** Starts a download of what is already here. */
let saving: Saving = async (content, name) => {
  const url = URL.createObjectURL(content);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  // The browser starts the download asynchronously; release the object URL afterwards.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
  return true;
};

/** The app has a share sheet instead of downloads. */
export function setSaving(other: Saving) {
  saving = other;
}

export const download: Saving = (content, name) => saving(content, name);

export function SaveFile({ path, className, children }: { path: string; className: string; children: ReactNode }) {
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle');
  if (!useEdition()) {
    return (
      <a href={`/api${path}`} download className={className}>
        {children}
      </a>
    );
  }
  async function save() {
    setState('busy');
    try {
      const answer = await request(path);
      if (!answer.ok) throw new Error(String(answer.status));
      const name = /filename="([^"]+)"/.exec(answer.headers.get('Content-Disposition') ?? '')?.[1];
      await download(await answer.blob(), name ?? 'opensteuer');
      setState('idle');
    } catch {
      setState('failed');
    }
  }
  return (
    <>
      <button type="button" className={className} aria-busy={state === 'busy' || undefined} disabled={state === 'busy'} onClick={() => void save()}>
        {children}
        {state === 'busy' && <span className="ui-spinner" aria-hidden="true" />}
      </button>
      {state !== 'idle' && (
        <p role="status" className={state === 'failed' ? 'ui-field-error' : 'meta'}>
          {state === 'failed' ? t.file.failed : t.file.preparing}
        </p>
      )}
    </>
  );
}
