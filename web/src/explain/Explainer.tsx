// "Einfach erklärt": one sheet for the whole app, from below on a phone and from the side on wide screens.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router';
import { Button, Icon } from '../ui';
import { useExplanations, type Explanations } from './api';
import { ExplainContext } from './context';
import { Explanation } from './Explanation';
import { e } from './texts';

export function Explainer({ year, children }: { year: number | undefined; children: ReactNode }) {
  const { data } = useExplanations(year);
  /** The entries on the way here; a word inside an explanation opens the next one. */
  const [way, setWay] = useState<string[]>([]);
  const { pathname, search } = useLocation();
  useEffect(() => setWay([]), [pathname, search]);
  const open = useCallback((id: string) => setWay((before) => [...before, id]), []);
  const value = useMemo(() => ({ terms: data?.terms ?? [], open }), [data, open]);
  return (
    <ExplainContext value={value}>
      {children}
      {data && way.length > 0 && <Sheet data={data} way={way} setWay={setWay} />}
    </ExplainContext>
  );
}

function Sheet({ data, way, setWay }: { data: Explanations; way: string[]; setWay: (way: string[]) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const term = data.terms.find((entry) => entry.id === way.at(-1));
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    dialog.current?.showModal();
    return () => before?.focus();
  }, []);
  useEffect(() => {
    dialog.current?.scrollTo?.({ top: 0 });
    heading.current?.focus({ preventScroll: true });
  }, [way]);
  if (!term) return null;
  return (
    <dialog ref={dialog} className="ex-sheet" aria-labelledby="ex-title" onClose={() => setWay([])} onClick={(event) => event.target === event.currentTarget && setWay([])}>
      <div className="ex-sheet-body">
        <div className="ex-sheet-head">
          {way.length > 1 ? (
            <Button variant="quiet" onClick={() => setWay(way.slice(0, -1))}>
              <Icon name="back" />
              {e.back}
            </Button>
          ) : (
            <span className="ex-kicker">{e.open}</span>
          )}
          <Button variant="quiet" className="icon-button" aria-label={e.close} onClick={() => setWay([])}>
            <Icon name="close" size={20} />
          </Button>
        </div>
        <Explanation key={term.id} term={term} figures={data.figures} titleId="ex-title" heading={heading} />
        <p className="ex-all">
          <Link to="/begriffe">{e.all}</Link>
        </p>
      </div>
    </dialog>
  );
}
