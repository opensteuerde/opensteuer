// Fills in the step about interest and dividends from the tax certificates of the banks. Every amount is shown with the
// printed lines it comes from before anything is stored. Spec: docs/app/e6a-bank-certificate.md.

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type DragEvent } from 'react';
import { ApiError } from '../api';
import type { Case } from '../plan';
import type { FactView } from '../types';
import { Button, buttonClass, Icon, Points, Thing } from '../ui';
import { bankApi, type BankCertificate, type ReadCertificate, type Taken } from './api';
import { Proposal, Task } from './Proposal';
import { bt } from './texts';
import './bank.css';

const MAX_BYTES = 10 * 1024 * 1024;

interface Props {
  case: Case;
  id: number;
  /** The person this step is about. */
  person: string;
  disabled: boolean;
  /** Stores what is typed in the form, so that it is not lost; false if something has to be corrected first. */
  before: () => Promise<boolean>;
  /** The answers after a certificate was added or removed. */
  onFacts: (facts: FactView[]) => void;
}

const nameOf = (c: BankCertificate) => c.issuer || bt.nameless;

function refusal(found: ReadCertificate, year: number): string {
  if (found.blocked === 'other_year' && found.year !== null) return bt.otherYear(found.year, year);
  if (found.blocked === 'unread' && found.unread.length > 0) return bt.unread(found.unread.map((line) => `„${line.name}“`));
  return bt.blocked[found.blocked ?? ''] ?? (bt.blocked.incomplete as string);
}

export function BankCertificates({ case: c, id, person, disabled, before, onFacts }: Props) {
  const client = useQueryClient();
  const key = ['bank-certificates', id];
  const all = useQuery({ queryKey: key, queryFn: () => bankApi.list(id) }).data ?? [];
  const taken = all.filter((one) => Object.keys(one.shares).some((name) => name.startsWith(`tp.${person}.`)));
  const [busy, setBusy] = useState<'reading' | 'removing' | null>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState('');
  const [found, setFound] = useState<ReadCertificate | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const off = disabled || busy !== null;

  function stored({ certificates, facts }: Taken) {
    client.setQueryData(key, certificates);
    client.setQueryData(['facts', id], facts);
    void client.invalidateQueries({ queryKey: ['result', id] }).then(() => client.invalidateQueries({ queryKey: ['why', id] }));
    onFacts(facts);
  }

  async function run(what: 'reading' | 'removing', work: () => Promise<void>) {
    setError(null);
    setDone('');
    setBusy(what);
    try {
      if (await before()) await work();
    } catch (e) {
      setError((e instanceof ApiError && bt.errors[e.message]) || bt.failed);
    } finally {
      setBusy(null);
    }
  }

  function read(file: File | undefined) {
    // The same file can be chosen again.
    if (input.current) input.current.value = '';
    if (!file || off) return;
    if (file.size > MAX_BYTES) return setError(bt.errors.too_large as string);
    void run('reading', async () => {
      const answer = await bankApi.read(id, person, file);
      if (answer.blocked) setError(refusal(answer, c.assessment.year));
      else setFound(answer);
    });
  }

  const remove = (one: BankCertificate) =>
    run('removing', async () => {
      const answer = await bankApi.remove(id, one.id);
      stored(answer);
      if (answer.kept.length > 0) setError(bt.kept(answer.kept));
      else setDone(bt.removed(nameOf(one)));
    });

  const drag = (on: boolean) => (e: DragEvent) => {
    e.preventDefault();
    setOver(on);
  };

  return (
    <section
      className="card upload bank"
      aria-labelledby="bank-title"
      data-over={over || undefined}
      onDragOver={drag(true)}
      onDragLeave={drag(false)}
      onDrop={(e) => {
        drag(false)(e);
        read(e.dataTransfer.files[0]);
      }}
    >
      <Thing name="bankcard" />
      <div>
        <h2 id="bank-title">{bt.title}</h2>
        <p>{taken.length > 0 ? bt.another : bt.text}</p>
      </div>
      <label className={buttonClass('secondary', 'upload-button')} aria-disabled={off}>
        <span role="status">{busy === 'reading' ? bt.reading : bt.choose}</span>
        <input ref={input} type="file" className="sr-only" aria-label={bt.title} accept="application/pdf,.pdf" disabled={off} onChange={(e) => read(e.target.files?.[0])} />
      </label>
      {taken.length > 0 ? (
        <ul className="bank-list" aria-label={bt.list}>
          {taken.map((one) => (
            <li key={one.id}>
              <Icon name="check" />
              <span>
                <strong>{nameOf(one)}</strong>
                {[one.part && bt.part(one.part), one.period, one.owner === null && bt.shared].filter(Boolean).map((detail) => (
                  <span key={detail as string}> · {detail}</span>
                ))}
              </span>
              <Button variant="quiet" className="icon-button" aria-label={bt.remove(nameOf(one))} disabled={off} onClick={() => void remove(one)}>
                <Icon name="remove" />
              </Button>
              {one.attention.map((line) => (
                <p key={line.name} className="proposal-note">
                  <Task line={line} />
                </p>
              ))}
            </li>
          ))}
        </ul>
      ) : (
        <div className="upload-note">
          <Points items={bt.points} />
        </div>
      )}
      <p role="status" className={done ? 'upload-note' : 'sr-only'}>
        {done}
      </p>
      {error && (
        <p role="alert" className="ui-field-error">
          {error}
        </p>
      )}
      {found && (
        <Proposal
          found={found}
          case={c}
          onAccept={async (owner, existing) => {
            stored(await bankApi.take(id, found.certificate, owner, existing));
            setDone(bt.taken);
          }}
          onClose={() => setFound(null)}
        />
      )}
    </section>
  );
}
