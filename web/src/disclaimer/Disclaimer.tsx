// The disclaimer: one text for the whole app, kept by the server (disclaimer.yaml).
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { call, send } from '../api';
import { Brand } from '../components/Brand';
import { INTRO_PATH } from '../intro/seen';
import { PRIVACY_PATH } from '../privacy/path';
import { Button, Points, Thing, type IconName } from '../ui';
import '../access/access.css';
import './disclaimer.css';
import { s } from './texts';

export interface Shown {
  version: number;
  text: string;
  points: Array<{ icon: IconName; text: string }>;
  confirmed: boolean;
}

const KEY = ['disclaimer'];
const useDisclaimer = () => useQuery({ queryKey: KEY, queryFn: () => call<Shown>('/disclaimer'), staleTime: Infinity, retry: 1 });

/** Stands wherever a result is shown or handed over. */
export function Disclaimer({ className = '' }: { className?: string }) {
  const { data } = useDisclaimer();
  return data ? <p className={`disclaimer${className ? ` ${className}` : ''}`}>{data.text}</p> : null;
}

/** Pages that anybody may read before the first start. */
const OPEN = ['/', '/info', INTRO_PATH, PRIVACY_PATH];

/** Asks once per installation, before the first page with own data. */
export function DisclaimerGate({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const { data, isPending } = useDisclaimer();
  if (OPEN.includes(pathname)) return children;
  if (isPending) return null;
  return data && !data.confirmed ? <Confirm shown={data} /> : children;
}

function Confirm({ shown }: { shown: Shown }) {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${s.title} | opensteuer`;
    heading.current?.focus();
  }, []);
  async function confirm() {
    setBusy(true);
    setFailed(false);
    try {
      client.setQueryData(KEY, await call<Shown>('/disclaimer', send('POST', { version: shown.version })));
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }
  return (
    <main className="door" data-tab="about">
      <div className="door-side">
        <Brand />
        <h1 className="question" ref={heading} tabIndex={-1}>
          {s.title}
        </h1>
        <Thing name="glasses" />
      </div>
      <div className="door-form disclaimer-form">
        <Points large items={shown.points.map((p) => [p.icon, p.text])} />
        <Button variant="primary" busy={busy} onClick={() => void confirm()}>
          {s.confirm}
        </Button>
        {failed && (
          <p className="ui-field-error" role="alert">
            {s.failed}
          </p>
        )}
      </div>
    </main>
  );
}
