/** `/geraet`: back up all data, load a backup, delete everything. */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { download } from '../components/SaveFile';
import { Button, buttonClass, Field, Fold, Icon, TextInput, Thing } from '../ui';
import { BackupError, MAX_FILE_BYTES, seal, unseal } from './backup';
import { useCases } from '../dashboard/useCases';
import { backedUp, eraseDevice, restoreBackup, takeBackup, useDevice } from './client';
import { takeOver } from './handover';
import { hostOf, signInFrom, type Host } from './host';
import { inApp } from './native';
import { dayOf } from './Reminder';
import { b } from './texts';

const d = b.device;

type Bytes = Uint8Array<ArrayBuffer>;

const whenOf = (iso: string) => `${dayOf(iso)}, ${new Date(iso).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr`;

/** A question that has to be answered before anything is lost. */
function Ask({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);
  return (
    <dialog ref={dialog} className="device-ask" aria-labelledby="ask-title" onClose={onClose}>
      <h2 id="ask-title">{title}</h2>
      {children}
    </dialog>
  );
}

function Save() {
  const [secret, setSecret] = useState(false);
  const [password, setPassword] = useState('');
  const [missing, setMissing] = useState(false);
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'failed'>('idle');
  const { revision } = useDevice();
  async function save(event: FormEvent) {
    event.preventDefault();
    setMissing(secret && !password);
    if (secret && !password) return;
    setState('busy');
    try {
      const file = await seal(await takeBackup(), secret ? password : '');
      if (!(await download(file, `opensteuer-${new Date().toLocaleDateString('sv-SE')}.opensteuer`))) return setState('idle');
      await backedUp();
      setState('done');
    } catch {
      setState('failed');
    }
  }
  if (revision === null) return <p className="muted">{d.nothing}</p>;
  return (
    <form className="device-form" onSubmit={(event) => void save(event)}>
      <div>
        <label className="device-protect">
          <input type="checkbox" checked={secret} onChange={(e) => setSecret(e.target.checked)} />
          {d.protect}
        </label>
        {!secret && <p className="meta">{d.unprotected}</p>}
      </div>
      {secret && (
        <Field htmlFor="backup-password" label={d.password} hint={d.passwordHint} error={missing ? d.passwordMissing : undefined}>
          {/* Shown while typing: a typing error here would lock the person out for good. */}
          <TextInput id="backup-password" autoFocus autoComplete="off" autoCapitalize="none" spellCheck={false} value={password} aria-invalid={missing ? true : undefined} onChange={(e) => setPassword(e.target.value)} />
        </Field>
      )}
      <div className="device-action">
        <Button type="submit" variant="primary" busy={state === 'busy'} busyText={d.saving}>
          <Icon name="download" />
          {d.saveAction}
        </Button>
        {state === 'done' && (
          <p role="status" className="device-done">
            <Icon name="check" />
            {d.saved}
          </p>
        )}
        {state === 'failed' && (
          <p role="alert" className="ui-field-error">
            {d.failed}
          </p>
        )}
      </div>
    </form>
  );
}

function Load() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const { data: cases } = useCases();
  /** What was chosen and how far it is: the file, then its content. */
  const [file, setFile] = useState<Bytes | null>(null);
  const [content, setContent] = useState<Bytes | null>(null);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setFile(null);
    setContent(null);
    setPassword('');
  };
  const failWith = (code: string) => setError(d.errors[code] ?? d.failed);

  async function put(packed: Bytes) {
    setBusy(true);
    const refused = await restoreBackup(packed);
    setBusy(false);
    reset();
    if (refused) return failWith(refused);
    client.removeQueries();
    navigate('/uebersicht');
  }

  async function open(bytes: Bytes, secret: string | null) {
    setError(null);
    setBusy(true);
    try {
      const packed = await unseal(bytes, secret);
      setFile(null);
      if (cases?.length === 0) await put(packed);
      else setContent(packed);
    } catch (problem) {
      const code = problem instanceof BackupError ? problem.problem : '';
      if (code === 'password_needed') setFile(bytes);
      else failWith(code);
    } finally {
      setBusy(false);
    }
  }

  async function choose(chosen: File | undefined) {
    if (!chosen) return;
    if (chosen.size > MAX_FILE_BYTES) return failWith('too_large');
    await open(new Uint8Array(await chosen.arrayBuffer()), null);
  }

  // A backup that was chosen on the overview.
  useEffect(() => {
    void choose(takeOver() ?? undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="device-action">
      <label className={buttonClass('secondary', 'db-file')} aria-disabled={busy}>
        <Icon name="upload" />
        {busy && !file && !content ? d.loading : d.loadAction}
        <input
          type="file"
          className="sr-only"
          aria-label={d.load}
          disabled={busy}
          onChange={(event) => {
            const chosen = event.target.files?.[0];
            event.target.value = '';
            void choose(chosen);
          }}
        />
      </label>
      {error && !file && (
        <p role="alert" className="ui-field-error">
          {error}
        </p>
      )}
      {file && (
        <Ask title={d.unlock} onClose={reset}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void open(file, password);
            }}
          >
            <Field htmlFor="open-password" label={d.password} hint={d.unlockText} error={error ?? undefined}>
              <TextInput id="open-password" type="password" autoComplete="off" value={password} aria-invalid={error ? true : undefined} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <div className="device-buttons">
              <Button type="submit" variant="primary" busy={busy} busyText={d.loading}>
                {d.unlockAction}
              </Button>
              <Button variant="quiet" onClick={reset}>
                {d.cancel}
              </Button>
            </div>
          </form>
        </Ask>
      )}
      {content && (
        <Ask title={d.replace} onClose={reset}>
          <p>{d.replaceText}</p>
          <div className="device-buttons">
            <Button variant="primary" busy={busy} busyText={d.loading} onClick={() => void put(content)}>
              {d.replaceAction}
            </Button>
            <Button variant="quiet" onClick={reset}>
              {d.cancel}
            </Button>
          </div>
        </Ask>
      )}
    </div>
  );
}

function Erase() {
  const { empty, revision, backup } = useDevice();
  const [asked, setAsked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (empty) return null;
  return (
    <div>
      <Button variant="quiet" className="device-erase" onClick={() => setAsked(true)}>
        <Icon name="remove" />
        {d.erase}
      </Button>
      {asked && (
        <Ask title={d.eraseTitle} onClose={() => setAsked(false)}>
          <p>{d.eraseText}</p>
          {revision !== null && backup?.revision !== revision && (
            <p>
              <strong>{d.eraseUnsaved}</strong>
            </p>
          )}
          {failed && (
            <p role="alert" className="ui-field-error">
              {d.failed}
            </p>
          )}
          <div className="device-buttons">
            <Button
              variant="primary"
              className="device-danger"
              busy={busy}
              onClick={() => {
                setBusy(true);
                eraseDevice().catch(() => {
                  setBusy(false);
                  setFailed(true);
                });
              }}
            >
              {d.eraseAction}
            </Button>
            <Button variant="quiet" onClick={() => setAsked(false)}>
              {d.cancel}
            </Button>
          </div>
        </Ask>
      )}
    </div>
  );
}

/** Only where the host has a login: signing in for invited people, and a passkey for who is signed in. */
function Membership() {
  const [host, setHost] = useState<Host>({});
  useEffect(() => {
    let here = true;
    void hostOf().then((found) => here && setHost(found));
    return () => {
      here = false;
    };
  }, []);
  const [name, text, action, address] = host.signIn
    ? [d.signIn, d.signInText, d.signInAction, signInFrom(host.signIn)]
    : [d.passkey, d.passkeyText, d.passkeyAction, host.passkey];
  if (!address) return null;
  return (
    <section aria-labelledby="membership">
      <div>
        <h2 id="membership">{name}</h2>
        <p className="muted">{text}</p>
      </div>
      <div className="device-action">
        <a href={address} className={buttonClass()}>
          {action}
        </a>
      </div>
    </section>
  );
}

export function DevicePage() {
  const { revision, backup, persistent } = useDevice();
  useEffect(() => {
    document.title = `${d.title} | opensteuer`;
  }, []);
  return (
    <div className="page device" data-tab="about">
      <header className="device-head">
        <div>
          <h1 className="question">{d.title}</h1>
          <p>{d.text}</p>
          {revision !== null && (
            <p className="device-state">
              {backup ? d.last(whenOf(backup.at)) : d.never}
              {backup && backup.revision !== revision && <span>{d.changed}</span>}
            </p>
          )}
        </div>
        <Thing name="safe" />
      </header>
      <section aria-labelledby="save">
        <div>
          <h2 id="save">{d.save}</h2>
          <p className="muted">{d.saveText}</p>
          {persistent === false && revision !== null && <p className="muted">{d.mayGo}</p>}
        </div>
        <Save />
      </section>
      <section aria-labelledby="load">
        <div>
          <h2 id="load">{d.load}</h2>
          <p className="muted">{d.loadText}</p>
        </div>
        <Load />
      </section>
      <Membership />
      <Fold label={d.limits}>
        <dl>
          {d.limitItems.map(([what, how]) => (
            <div key={what}>
              <dt>{what}</dt>
              <dd>{how}</dd>
            </div>
          ))}
        </dl>
      </Fold>
      <Erase />
      {inApp && (
        <nav className="device-website" aria-label="opensteuer.de">
          {b.website.map(([name, address]) => (
            <a key={name} href={address} target="_blank" rel="noreferrer">
              {name}
            </a>
          ))}
        </nav>
      )}
    </div>
  );
}
