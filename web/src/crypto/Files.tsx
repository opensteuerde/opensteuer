import { useRef, useState, type DragEvent } from 'react';
import { ApiError } from '../api';
import { ActionBar, BackLink } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { Button, buttonClass, Icon } from '../ui';
import { SaveFile } from '../components/SaveFile';
import { cryptoApi, TEMPLATE_PATH, type CryptoFile, type CryptoView } from './api';
import type { PageProps } from './CryptoPage';
import { openKind } from './Questions';
import { ct } from './texts';

const MAX_BYTES = 10 * 1024 * 1024;

/** Adds files one after the other; stops at the first one that cannot be read. */
export function useUpload({ id, person, onView }: Pick<PageProps, 'id' | 'person' | 'onView'>) {
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function upload(files: File[]) {
    if (reading || files.length === 0) return;
    setReading(true);
    setError(null);
    const of = (file: File, text: string) => (files.length > 1 ? `${file.name}: ${text}` : text);
    for (const file of files) {
      if (file.size > MAX_BYTES) {
        setError(of(file, ct.files.errors.too_large as string));
        break;
      }
      try {
        onView(await cryptoApi.addFile(id, person, file));
      } catch (e) {
        setError(of(file, (e instanceof ApiError && ct.files.errors[e.message]) || ct.failed));
        break;
      }
    }
    setReading(false);
  }
  return { reading, error, upload };
}

export function FileButton({ reading, label, onFiles }: { reading: boolean; label: string; onFiles: (files: File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <label className={buttonClass('secondary', 'upload-button')} aria-disabled={reading}>
      <span role="status">{reading ? ct.files.reading : ct.files.choose}</span>
      <input
        ref={input}
        type="file"
        multiple
        className="sr-only"
        aria-label={label}
        accept=".csv,text/csv"
        disabled={reading}
        onChange={(e) => {
          onFiles([...(e.target.files ?? [])]);
          // The same file can be chosen again.
          if (input.current) input.current.value = '';
        }}
      />
    </label>
  );
}

function described(file: CryptoFile): string {
  if (file.reader === 'prices') return ct.files.prices(file.coin ?? '', file.events);
  return [
    file.provider || ct.files.own,
    ct.files.movements(file.events),
    ...(file.known ? [ct.files.known(file.known)] : []),
    ...(file.rejected.length ? [ct.files.skipped(file.rejected.length)] : []),
  ].join(' · ');
}

export function Files(props: PageProps) {
  const { id, person, about, view, onView, go, home } = props;
  const { reading, error, upload } = useUpload(props);
  const [over, setOver] = useState(false);
  const [failed, setFailed] = useState(false);
  const [clearing, setClearing] = useState(false);

  async function change(work: () => Promise<CryptoView>) {
    setFailed(false);
    setClearing(false);
    try {
      onView(await work());
    } catch {
      setFailed(true);
    }
  }

  const drag = (on: boolean) => (e: DragEvent) => {
    e.preventDefault();
    setOver(on);
  };

  return (
    <div className="step">
      <Heading title={ct.files.title} about={about} intro={ct.files.intro} group="money" opening={view.files.length === 0} />
      <section
        className="card upload crypto-drop"
        data-over={over || undefined}
        aria-label={ct.files.dropPhone}
        onDragOver={drag(true)}
        onDragLeave={drag(false)}
        onDrop={(e) => {
          drag(false)(e);
          void upload([...e.dataTransfer.files]);
        }}
      >
        <Icon name="upload" size={20} />
        <div>
          <h2>
            <span className="crypto-wide">{ct.files.drop}</span>
            <span className="crypto-narrow">{ct.files.dropPhone}</span>
          </h2>
        </div>
        <FileButton reading={reading} label={ct.files.dropPhone} onFiles={(files) => void upload(files)} />
        <p className="upload-note">{ct.files.privacy}</p>
        {(error || failed) && (
          <p role="alert" className="ui-field-error">
            {error ?? ct.failed}
          </p>
        )}
      </section>
      {view.files.length > 0 && (
        <ul className="ledger crypto-list" aria-label={ct.files.list}>
          {view.files.map((file) => (
            <li key={file.id} className="row crypto-line">
              <div>
                <strong className="crypto-name">{file.name}</strong>
                <p className="crypto-soft">{described(file)}</p>
                {file.notes.includes('foreign_money') && <p className="crypto-soft">{ct.files.foreign}</p>}
              </div>
              <Button variant="quiet" className="icon-button" aria-label={ct.files.remove(file.name)} disabled={reading} onClick={() => void change(() => cryptoApi.removeFile(id, person, file.id))}>
                <Icon name="remove" />
              </Button>
            </li>
          ))}
          {view.answered > 0 && (
            <li className="row crypto-line">
              <div>
                <strong>{ct.files.answers}</strong>
                <p className="crypto-soft">{clearing ? ct.files.clearSure : ct.files.answered(view.answered)}</p>
              </div>
              <Button variant={clearing ? 'secondary' : 'quiet'} onClick={() => (clearing ? void change(() => cryptoApi.answer(id, person, { clear: true })) : setClearing(true))}>
                {clearing ? ct.files.clearYes : ct.files.clear}
              </Button>
            </li>
          )}
        </ul>
      )}
      <section aria-labelledby="crypto-where">
        <h2 id="crypto-where" className="crypto-heading">
          {ct.files.where}
        </h2>
        <div className="ledger crypto-where">
          {[...ct.files.services, ct.files.other].map((service) => (
            <details key={service.name} className="row" name="crypto-where">
              <summary>
                <span>{service.name}</span>
                <Icon name="chevron" />
              </summary>
              <ol>
                {service.steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              {service.note && <p className="crypto-soft">{service.note}</p>}
              {'template' in service && (
                <SaveFile path={TEMPLATE_PATH} className={buttonClass('secondary')}>
                  <Icon name="download" />
                  {ct.files.other.template}
                </SaveFile>
              )}
            </details>
          ))}
        </div>
      </section>
      <ActionBar>
        <div className="action-row">
          <BackLink to={home} />
          {view.files.length > 0 && (
            <Button variant="primary" className="primary" disabled={reading} onClick={() => go(openKind(view) ? 'fragen' : 'ergebnis')}>
              {ct.next}
            </Button>
          )}
        </div>
      </ActionBar>
    </div>
  );
}
