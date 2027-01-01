// Crypto in four steps: files, what they leave open, the result, and when the rest becomes tax-free. The server
// holds the state; the address only says which step is on screen.

import { Waiting } from '../flow/Waiting';
import { Failed } from '../components/Failed';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { stepPath } from '../flow/names';
import { t } from '../texts';
import { useCase, type LoadedCase } from '../useCase';
import type { CryptoView } from './api';
import './crypto.css';
import { cryptoKey, useCrypto } from './CryptoEntry';
import { Files } from './Files';
import { FreeFrom } from './FreeFrom';
import { openKind, Questions } from './Questions';
import { Result } from './Result';

export type Page = 'dateien' | 'fragen' | 'ergebnis' | 'frei';

export interface PageProps {
  id: number;
  person: string;
  /** The name of the person, if the return is about two. */
  about: string | null;
  year: number;
  view: CryptoView;
  /** Shows what the server answered. */
  onView: (view: CryptoView) => void;
  go: (page: Page) => void;
  /** Address of the question about private sales. */
  home: string;
}

export function CryptoPage() {
  const params = useParams();
  const id = Number(params.id);
  const person = params.person ?? '';
  const { loaded, failed, missing } = useCase(id);
  const crypto = useCrypto(id, person);
  if (failed || crypto.isError) return <Failed missing={missing} />;
  if (!loaded || !crypto.data) return <Waiting />;
  return <Steps id={id} person={person} loaded={loaded} view={crypto.data} />;
}

function Steps({ id, person, loaded, view }: { id: number; person: string; loaded: LoadedCase; view: CryptoView }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const root = useRef<HTMLDivElement>(null);
  const { assessment } = loaded.case;
  const sales = loaded.steps.find((s) => s.kind === 'fields' && s.screen === 'private_sales' && s.owner === person);
  const asked = params.get('schritt');
  const open = openKind(view);
  // A page without anything to show gives way to the one before it.
  const page: Page = view.files.length === 0 ? 'dateien' : asked === 'frei' ? 'frei' : asked === 'fragen' || asked === 'ergebnis' ? (open ? 'fragen' : 'ergebnis') : 'dateien';
  const shown = page === 'fragen' ? open : page;

  useEffect(() => {
    root.current?.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true });
    window.scrollTo?.(0, 0);
  }, [shown]);

  const props: PageProps = {
    id,
    person,
    about: assessment.filing === 'joint' ? (assessment.entities.find((e) => e.id === person)?.label ?? null) : null,
    year: assessment.year,
    view,
    onView: (next) => client.setQueryData(cryptoKey(id, person), next),
    go: (to) => void navigate(`/fall/${id}/krypto/${person}?schritt=${to}`),
    home: sales ? stepPath(id, sales) : '/uebersicht',
  };
  const Current = { dateien: Files, fragen: Questions, ergebnis: Result, frei: FreeFrom }[page];
  return (
    <div className="flow crypto" ref={root}>
      <Current key={shown} {...props} />
    </div>
  );
}
