/** Import and export of a case file, styled with the shared buttons. */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { ApiError, api } from '../api';
import { handOver, isBackup } from '../browser/handover';
import { download } from '../components/SaveFile';
import { DEVICE_PATH, useEdition } from '../edition';
import { feel } from '../haptics';
import { t } from '../texts';
import type { Assessment } from '../types';
import { Button, buttonClass, Icon, type ButtonVariant } from '../ui';
import { caseLink } from './links';
import { d } from './texts';

const MAX_FILE_BYTES = 5_000_000;
const SAVED_MS = 2400;

/** User-facing reason for a failed import; never contains anything from the file. */
function importError(error: unknown): string {
  if (error instanceof ApiError && error.status === 422) {
    return /^Not an opensteuer case file/.test(error.message) ? t.exchange.notACase : t.exchange.invalidCase;
  }
  return t.exchange.failed;
}

/** `leadTo`: where to go on with the loaded case, by default its overview. */
export function ImportCase({ variant = 'quiet', leadTo = (a) => caseLink(a.id) }: { variant?: ButtonVariant; leadTo?: (loaded: Assessment) => string }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const edition = useEdition();
  const [error, setError] = useState<string | null>(null);
  async function load(file: File | undefined) {
    setError(null);
    if (!file) return;
    try {
      if (await isBackup(file)) {
        if (!edition) return setError(t.exchange.browserBackup);
        handOver(file);
        return navigate(DEVICE_PATH);
      }
      if (file.size > MAX_FILE_BYTES) return setError(t.exchange.tooLarge);
      const text = await file.text();
      try {
        JSON.parse(text);
      } catch {
        return setError(t.exchange.notAFile);
      }
      const imported = await api.importCase(text, t.exchange.defaultHousehold);
      await client.invalidateQueries({ queryKey: ['cases'] });
      navigate(leadTo(imported));
    } catch (e) {
      setError(importError(e));
    }
  }
  return (
    <div className="db-import">
      <label className={buttonClass(variant, 'db-file')}>
        <Icon name="upload" />
        {d.importCase}
        <input type="file" className="sr-only" accept={edition ? undefined : 'application/json,.json'} onChange={(e) => void load(e.target.files?.[0])} />
      </label>
      {error && (
        <p className="db-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

/** `name` stands in the name of the file; `describedAs` names the button where several of them are listed. */
export function ExportCase({ id, name = `fall-${id}`, describedAs }: { id: number; name?: string; describedAs?: string }) {
  const [state, setState] = useState<'idle' | 'busy' | 'saved' | 'failed'>('idle');
  // The button says that it worked and then offers the next copy.
  useEffect(() => {
    if (state !== 'saved') return;
    const timer = setTimeout(() => setState('idle'), SAVED_MS);
    return () => clearTimeout(timer);
  }, [state]);
  async function save() {
    setState('busy');
    try {
      const kept = await download(new Blob([await api.exportText(id)], { type: 'application/json' }), `opensteuer-${name.toLowerCase().replaceAll(/[^\p{L}\d]+/gu, '-')}.json`);
      setState(kept ? 'saved' : 'idle');
      if (kept) feel('done');
    } catch {
      setState('failed');
    }
  }
  return (
    <>
      <Button variant="quiet" aria-label={describedAs} busy={state === 'busy'} onClick={() => void save()}>
        <Icon name={state === 'saved' ? 'check' : 'download'} />
        <span className="db-swap">
          <span data-off={state === 'saved' || undefined}>{d.export}</span>
          <span data-off={state !== 'saved' || undefined} aria-hidden="true">
            {d.exported}
          </span>
        </span>
      </Button>
      <span role="status" className="sr-only">
        {state === 'saved' && d.exported}
      </span>
      {state === 'failed' && (
        <p className="db-error" role="alert">
          {d.exportFailed}
        </p>
      )}
    </>
  );
}
