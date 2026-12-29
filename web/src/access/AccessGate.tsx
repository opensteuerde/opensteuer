// The door of a program that others in the network can reach: choose a password once, enter it later. On the own
// computer nothing of this appears.

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { ApiError, call, LOGIN_REQUIRED } from '../api';
import { Brand } from '../components/Brand';
import { Button, Field, Icon, TextInput, Thing } from '../ui';
import { a } from './texts';
import './access.css';

type State = 'open' | 'setup' | 'login' | 'in';
const KEY = ['access'];
const MIN_LENGTH = 10;

function Form({ setup }: { setup: boolean }) {
  const client = useQueryClient();
  const [password, setPassword] = useState('');
  const [shown, setShown] = useState(setup);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    document.title = `${setup ? a.setupTitle : a.loginTitle} | opensteuer`;
    input.current?.focus();
  }, [setup]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (setup && password.length < MIN_LENGTH) {
      setError(a.tooShort(MIN_LENGTH));
      return input.current?.focus();
    }
    setBusy(true);
    setError(undefined);
    try {
      await call(setup ? '/access/setup' : '/access/login', { method: 'POST', body: JSON.stringify({ password }) });
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== KEY[0] });
      client.setQueryData(KEY, { state: 'in' });
    } catch (e) {
      const code = e instanceof ApiError ? e.message : '';
      if (code === 'already_set') await client.invalidateQueries({ queryKey: KEY });
      setError(a.errors[code] ?? a.failed);
      setBusy(false);
      input.current?.select();
    }
  }

  return (
    <main className="door" data-tab="about">
      <div className="door-side">
        <Brand />
        <h1 className="question">{setup ? a.setupTitle : a.loginTitle}</h1>
        <p>{setup ? a.setupText : a.loginText}</p>
        <Thing name="keys" />
      </div>
      <form className="door-form" onSubmit={(e) => void submit(e)} noValidate>
        <Field htmlFor="password" label={a.password} hint={setup ? a.hint(MIN_LENGTH) : undefined} error={error}>
          <TextInput
            ref={input}
            id="password"
            type={shown ? 'text' : 'password'}
            autoComplete={setup ? 'new-password' : 'current-password'}
            autoCapitalize="none"
            spellCheck={false}
            value={password}
            aria-invalid={error ? true : undefined}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <label className="door-show">
          <input type="checkbox" checked={shown} onChange={(e) => setShown(e.target.checked)} />
          {a.show}
        </label>
        <Button type="submit" variant="primary" disabled={busy}>
          {setup ? a.setup : a.login}
        </Button>
        {!setup && (
          <details className="door-forgotten">
            <summary>
              {a.forgotten}
              <Icon name="chevron" />
            </summary>
            <p>{a.forgottenText}</p>
          </details>
        )}
      </form>
    </main>
  );
}

export function AccessGate({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const access = useQuery({ queryKey: KEY, queryFn: () => call<{ state: State }>('/access'), staleTime: Infinity, retry: 1 });
  useEffect(() => {
    // A session that ended in the middle of the work leads back here; what is stored stays.
    const ended = () => void client.invalidateQueries({ queryKey: KEY });
    window.addEventListener(LOGIN_REQUIRED, ended);
    return () => window.removeEventListener(LOGIN_REQUIRED, ended);
  }, [client]);
  const state = access.data?.state;
  if (state === 'setup' || state === 'login') return <Form key={state} setup={state === 'setup'} />;
  // While the answer is on its way nothing shows, so that no page flashes up before the door.
  return access.isPending ? null : children;
}
