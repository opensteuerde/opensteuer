/** Shows the app as soon as it can answer. Until then a new visitor reads the landing page or the disclaimer, which need no program. */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { Brand } from '../components/Brand';
import { Button, Thing } from '../ui';
import { FIRST_BYTES, RUNTIME } from './build';
import { useDevice } from './client';
import { b } from './texts';
import './browser.css';

/** Share of the bar for the download; from the device it is only the smaller part of the wait. */
const LOAD_SHARE = { first: 0.9, again: 0.5 };
/** After this time the screen says that it goes on. */
const SLOW_MS = 20_000;
const megabytes = (bytes: number) => Math.round(bytes / 1e6);

function useSlow(): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  return slow;
}

export function BootGate({ children }: { children: ReactNode }) {
  const { ready, problem, empty, revision, early } = useDevice();
  const { pathname } = useLocation();
  const client = useQueryClient();
  // Known without the program: no cases, and on a new device a disclaimer nobody has confirmed.
  if (!ready && revision === null && client.getQueryData(['cases']) === undefined) client.setQueryData(['cases'], []);
  if (!ready && empty && client.getQueryData(['disclaimer']) === undefined) client.setQueryData(['disclaimer'], RUNTIME.disclaimer);
  const reading = pathname === '/info' || (pathname === '/' && revision === null) || (empty && !problem);
  // `early`: the disclaimer was confirmed before the program was there to store it.
  if (!early && (ready || reading)) return children;
  return <Waiting />;
}

function Waiting() {
  const { problem, progress, empty, revision } = useDevice();
  const slow = useSlow();
  useEffect(() => {
    document.title = `${b.loading.again} | opensteuer`;
  }, []);

  if (problem) {
    const [title, text] = b.problem[problem] as [string, string];
    return (
      <main className="boot" role="alert">
        <Brand />
        <div>
          <h1 className="question">{title}</h1>
          <p>{text}</p>
          <Button variant="primary" onClick={() => location.reload()}>
            {b.problem.again}
          </Button>
        </div>
      </main>
    );
  }
  const first = progress.first ?? empty;
  const loading = progress.step === 'load';
  const share = first ? LOAD_SHARE.first : LOAD_SHARE.again;
  const percent = Math.round(100 * (loading ? share * progress.part : share + (1 - share) * progress.part));
  return (
    <main className="boot" data-tab="about">
      <Brand />
      <div className={first ? undefined : 'boot-soon'}>
        <Thing name="laptop" />
        <h1 className="question">{first ? b.loading.first : b.loading.again}</h1>
        {(first || revision !== null) && <p>{first ? b.loading.firstText : b.loading.againText}</p>}
        <div className="boot-bar" role="progressbar" aria-label={b.loading.progress} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
          <span style={{ width: `${percent}%` }} />
        </div>
        {first && <p className="meta">{loading ? b.loading.megabytes(megabytes(progress.part * FIRST_BYTES), megabytes(FIRST_BYTES)) : b.loading.starting}</p>}
        {slow && <p role="status">{b.loading.slow}</p>}
      </div>
    </main>
  );
}
