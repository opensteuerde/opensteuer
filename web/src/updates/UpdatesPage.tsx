// `/aktualisieren`: load new rules, see what they change for the own returns, then switch them on or go back.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { ApiError } from '../api';
import { absMoney, formatMoney } from '../money';
import { Button, buttonClass, Icon, Thing } from '../ui';
import { updates, versionDate, type ChangedCase, type Note, type Updates } from './api';
import { u } from './texts';
import './updates.css';

const KEY = ['updates'];

const dateOf = (iso: string) => new Date(iso).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });

function amountText(amount: string | null): string {
  if (amount === null) return u.noResult;
  if (/^-?0(\.0*)?$/.test(amount)) return u.even;
  const text = formatMoney(absMoney(amount));
  return amount.startsWith('-') ? u.refund(text) : u.payment(text);
}

function Notes({ notes }: { notes: Note[] }) {
  const years = [...new Set(notes.map((n) => n.year))].sort((a, b) => (b ?? 0) - (a ?? 0));
  return (
    <section aria-labelledby="new-rules">
      <h2 id="new-rules">{u.whatChanged}</h2>
      <dl className="card up-notes">
        {years.map((year) => (
          <div key={year ?? 'all'}>
            <dt>{year ?? u.allYears}</dt>
            {notes.filter((n) => n.year === year).map((n) => (
              <dd key={n.text}>{n.text}</dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  );
}

function Yours({ changed }: { changed: ChangedCase[] }) {
  return (
    <section aria-labelledby="own-returns">
      <h2 id="own-returns">{u.yours}</h2>
      {changed.length === 0 ? (
        <p className="up-calm">
          <Icon name="check" size={20} />
          {u.nothingForYou}
        </p>
      ) : (
        <ul className="card up-cases">
          {changed.map((c) => (
            <li key={c.id}>
              <strong>
                {c.people.join(' und ')} {c.year}
              </strong>
              <span className="up-before">
                <span className="sr-only">{u.before}: </span>
                <s>{amountText(c.before)}</s>
              </span>
              <span className="up-after">
                <span className="sr-only">{u.after}: </span>
                {amountText(c.after)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function UpdatesPage() {
  const client = useQueryClient();
  const state = useQuery({ queryKey: KEY, queryFn: updates.state, retry: false });
  const [done, setDone] = useState<'checked' | 'applied' | null>(null);
  useEffect(() => {
    document.title = `${u.title} | opensteuer`;
  }, []);

  const run = useMutation({
    mutationFn: ({ action }: { action: () => Promise<Updates>; then: 'checked' | 'applied' }) => action(),
    onMutate: () => setDone(null),
    onSuccess: (next, { then }) => {
      setDone(then);
      // Other rules mean other questions, texts and results: nothing loaded before may stay.
      if (then === 'applied') client.removeQueries({ predicate: (q) => q.queryKey[0] !== KEY[0] });
      client.setQueryData(KEY, next);
      window.scrollTo({ top: 0 });
    },
  });
  const busy = run.isPending;
  const error = run.error ?? state.error;
  const s = state.data;

  if (!s && !error) return <div className="up" role="status" aria-label={u.checking} />;
  const file = (
    <label className={buttonClass(s?.server ? 'quiet' : 'primary', 'db-file')} aria-disabled={busy}>
      <Icon name="upload" />
      {u.file}
      <input
        type="file"
        className="sr-only"
        accept=".zip,application/zip"
        disabled={busy}
        onChange={(e) => {
          const chosen = e.target.files?.[0];
          e.target.value = '';
          if (chosen) run.mutate({ action: () => updates.file(chosen), then: 'checked' });
        }}
      />
    </label>
  );
  const fresh = done === 'checked' && s && !s.offer && !s.program_too_old;
  return (
    <div className="up">
      <div className="up-head" data-tab="about">
        <div>
          <h1 className="question" aria-live="polite">
            {done === 'applied' ? u.applied : s?.offer ? u.offer : fresh ? u.latest : u.heading}
          </h1>
          {s && (
            <p className="up-version">
              {u.current(versionDate((s.offer ?? s).version))}
              {!s.offer && <span>{u.years(s.years[0]!, s.years.at(-1)!)}</span>}
            </p>
          )}
          {!s?.offer && !done && <p className="db-lead">{u.intro}</p>}
        </div>
        <span className={`up-picture${busy ? ' up-picture--busy' : ''}`}>
          <Thing name="calendar" />
        </span>
      </div>

      {error && (
        <p className="up-error" role="alert">
          {(error instanceof ApiError && u.errors[error.message]) || u.failed}
        </p>
      )}
      {s?.program_too_old && <p className="up-error">{u.programTooOld}</p>}

      {s?.offer ? (
        <>
          <Yours changed={s.offer.changed} />
          <div className="db-buttons">
            <Button variant="primary" disabled={busy} onClick={() => run.mutate({ action: () => updates.switch(s.offer!.version), then: 'applied' })}>
              {busy ? u.checking : u.apply}
            </Button>
          </div>
          {s.offer.notes.length > 0 && <Notes notes={s.offer.notes} />}
        </>
      ) : (
        s && (
          <>
            {done === 'applied' && s.notes.length > 0 && <Notes notes={s.notes} />}
            <div className="up-actions">
              <div className="db-buttons">
                {s.server && done !== 'applied' && (
                  <Button variant="primary" disabled={busy} onClick={() => run.mutate({ action: updates.check, then: 'checked' })}>
                    {busy ? u.checking : u.check}
                  </Button>
                )}
                {file}
                {s.previous && (
                  <Button variant="quiet" disabled={busy} onClick={() => run.mutate({ action: () => updates.switch(s.previous!), then: 'applied' })}>
                    {u.back(versionDate(s.previous))}
                  </Button>
                )}
              </div>
              <p className="db-soft">{s.server ? u.private : u.noServer}</p>
              {s.checked_at && <p className="db-soft">{u.checkedOn(dateOf(s.checked_at))}</p>}
            </div>
          </>
        )
      )}
    </div>
  );
}
