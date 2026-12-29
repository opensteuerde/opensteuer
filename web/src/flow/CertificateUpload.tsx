// Fills in an employer from the wage tax certificate. The person sees every value before it is stored.

import { useEffect, useRef, useState } from 'react';
import { api, ApiError } from '../api';
import { useEdition, type Photos } from '../edition';
import { formatMoney } from '../money';
import { t } from '../texts';
import type { Question, WageCertificate } from '../types';
import { Button, buttonClass, Field, Icon, Points, TextInput } from '../ui';
import { phrases } from '../voice/phrases';

const TYPES = ['application/pdf', 'image/jpeg', 'image/png'];
const MAX_BYTES = 10 * 1024 * 1024;

interface Props {
  year: number;
  /** Name typed in so far; undefined if the employer exists already. */
  name: string | undefined;
  disabled: boolean;
  /** Amounts of the first part; a box that is empty for certain means that nothing was withheld. */
  questions: Question[];
  /** Addresses the case has already; they are not offered again. */
  known: { home: boolean; work: boolean };
  /** Stores the values; false if that failed. */
  onAccept: (found: WageCertificate, name: string | undefined) => Promise<boolean>;
  /** In the conversation the photo is the main thing on the page. */
  large?: boolean;
  /** What was read, as a sentence; null when it was put away. */
  onRead?: (sentence: string | null) => void;
}

/** An empty box is confirmed as 0 like every other value, but only if the whole certificate was legible. */
function withEmptyBoxes(found: WageCertificate, questions: Question[]): WageCertificate {
  if (found.unread.length > 0 || found.unseen.length > 0) return found;
  const empty = questions
    .filter((q) => q.type === 'amount' && q.default === '0')
    .map((q) => ({ suffix: q.key.split('.').pop() as string, line: '', label: q.text?.label ?? q.key, value: '0.00' }))
    .filter((v) => !found.values.some((given) => given.suffix === v.suffix));
  return { ...found, values: [...found.values, ...empty] };
}

const shown = (value: boolean | string) => (typeof value === 'boolean' ? t.yes : /^-?\d+\.\d{2}$/.test(value) ? formatMoney(value) : value);

export function CertificateUpload({ year, name, disabled, questions, known, onAccept, large, onRead }: Props) {
  const [reading, setReading] = useState(false);
  const edition = useEdition();
  const photos = edition?.photos;
  const types = [...TYPES, ...(photos?.types ?? [])];
  const [error, setError] = useState<string | null>(null);
  const [found, setFound] = useState<WageCertificate | null>(null);
  const input = useRef<HTMLInputElement>(null);

  async function read(file: File | null | undefined, scanned = false) {
    // The same file can be chosen again.
    if (input.current) input.current.value = '';
    if (!file) return;
    setError(null);
    // What the camera hands over has a type of its own.
    if (!scanned && !types.includes(file.type)) return setError(t.certificate.errors.unsupported_type as string);
    if (file.size > MAX_BYTES) return setError(t.certificate.errors.too_large as string);
    setReading(true);
    try {
      const answer = await api.readCertificate(file, year);
      if (answer.year !== null && answer.year !== year) setError(t.certificate.wrongYear(answer.year, year));
      else {
        const addresses = { employer_address: known.work ? null : answer.employer_address, employee_address: known.home ? null : answer.employee_address };
        setFound(withEmptyBoxes({ ...answer, ...addresses }, questions));
        const [first] = answer.values;
        if (first) onRead?.(phrases.read(answer.values.length, `${first.label} ${shown(first.value)}`));
      }
    } catch (e) {
      setError((e instanceof ApiError && t.certificate.errors[e.message]) || t.certificate.failed);
    } finally {
      setReading(false);
    }
  }

  async function photograph(scan: NonNullable<Photos['scan']>) {
    setError(null);
    setReading(true);
    try {
      await read(await scan(), true);
    } catch (e) {
      setError((e instanceof Error && t.certificate.errors[e.message]) || t.certificate.failed);
    } finally {
      setReading(false);
    }
  }

  return (
    <section className="card upload" aria-labelledby="upload-title">
      <Icon name="upload" size={20} />
      <div>
        <h2 id="upload-title">{t.certificate.title}</h2>
        <p>{edition && !photos ? t.certificate.textPdf : t.certificate.text}</p>
      </div>
      <div className="upload-buttons">
        {photos?.scan && (
          <Button variant="primary" className={large ? 'upload-button--large' : undefined} disabled={reading || disabled} onClick={() => void photograph(photos.scan!)}>
            <Icon name="camera" />
            {t.certificate.photograph}
          </Button>
        )}
        <label className={buttonClass(large && !photos?.scan ? 'primary' : 'secondary', `upload-button${large ? ' upload-button--large' : ''}`)} aria-disabled={reading || disabled}>
          <span role="status">{reading ? t.certificate.reading : large && !photos?.scan && (!edition || photos) ? t.certificate.photo : t.certificate.choose}</span>
          <input ref={input} type="file" className="sr-only" aria-label={t.certificate.title} accept={edition && !photos ? 'application/pdf' : types.join(',')} disabled={reading || disabled} onChange={(e) => void read(e.target.files?.[0])} />
        </label>
      </div>
      {photos?.status}
      <div className="upload-note">
        <Points items={t.certificate.notes} />
      </div>
      {error && (
        <p role="alert" className="ui-field-error">
          {error}
        </p>
      )}
      {found && <Proposal found={found} year={year} name={name} onAccept={onAccept} onClose={(taken) => (setFound(null), !taken && onRead?.(null))} />}
    </section>
  );
}

function Proposal({ found, year, name, onAccept, onClose }: { found: WageCertificate; year: number; name: string | undefined; onAccept: Props['onAccept']; onClose: (taken: boolean) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [employer, setEmployer] = useState(name?.trim() || found.employer || '');
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => dialog.current?.showModal(), []);

  async function accept() {
    if (name !== undefined && !employer.trim()) return setMissing(true);
    setBusy(true);
    setFailed(false);
    if (await onAccept(found, name === undefined ? undefined : employer.trim())) return onClose(true);
    setBusy(false);
    setFailed(true);
  }

  return (
    <dialog ref={dialog} className="proposal" aria-labelledby="proposal-title" onClose={() => onClose(false)}>
      <h2 id="proposal-title">{t.certificate.found}</h2>
      <div className="proposal-body" tabIndex={0} role="group" aria-labelledby="proposal-title">
        {found.year === null && <p className="proposal-note">{t.certificate.yearUnclear(year)}</p>}
        {name !== undefined && (
          <Field htmlFor="proposal-name" label={t.group.sourceName.employment as string} error={missing ? (t.errors.sourceName.employment as string) : undefined}>
            <TextInput
              id="proposal-name"
              autoComplete="off"
              value={employer}
              aria-invalid={missing || undefined}
              aria-describedby={missing ? 'proposal-name-err' : undefined}
              onChange={(e) => (setEmployer(e.target.value), setMissing(false))}
            />
          </Field>
        )}
        <dl className="proposal-values">
          {found.values.map((v) => (
            <div key={v.suffix}>
              <dt>{v.label}</dt>
              <dd>{shown(v.value)}</dd>
            </div>
          ))}
          {(
            [
              [t.certificate.workAddress, found.employer_address],
              [t.certificate.homeAddress, found.employee_address],
            ] as const
          ).map(
            ([label, address]) =>
              address && (
                <div key={label} className="proposal-address">
                  <dt>{label}</dt>
                  <dd>{address}</dd>
                </div>
              ),
          )}
        </dl>
        {found.unread.length > 0 && (
          <div className="proposal-note">
            <h3>{t.certificate.unread}</h3>
            <ul>
              {found.unread.map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>
          </div>
        )}
        {found.unseen.length > 0 && (
          <details className="more">
            <summary>
              <span>{t.certificate.unseen(found.unseen.length)}</span>
              <Icon name="chevron" />
            </summary>
            <p>{t.certificate.unseenHint}</p>
            <p>{t.certificate.unseenLines(found.unseen)}</p>
          </details>
        )}
        {found.not_covered.length > 0 && (
          <div className="proposal-note">
            <h3>{t.certificate.notCovered}</h3>
            <ul>
              {found.not_covered.map((item) => (
                <li key={`${item.line}/${item.text}`}>
                  {item.line && <strong>{t.certificate.line(item.line)} </strong>}
                  {item.text}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      {failed && (
        <p role="alert" className="ui-field-error">
          {t.saveFailed}
        </p>
      )}
      <div className="proposal-actions">
        <Button variant="quiet" onClick={() => onClose(false)}>
          {t.certificate.cancel}
        </Button>
        <Button variant="primary" disabled={busy || found.values.length === 0} onClick={() => void accept()}>
          {t.certificate.accept}
        </Button>
      </div>
    </dialog>
  );
}
