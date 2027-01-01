/** `/einfuehrung`: five screens before the first question, to swipe, to walk with the arrow keys or to skip. */
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { Brand } from '../components/Brand';
import { isStill } from '../components/useCountUp';
import { useCases } from '../dashboard/useCases';
import { Kept } from '../privacy/Drawing';
import { useEditionName } from '../privacy/edition';
import { PRIVACY_PATH } from '../privacy/path';
import { Button, Icon, Thing } from '../ui';
import { Price, Questions, Returns } from './Drawings';
import { markIntroSeen } from './seen';
import { it as text } from './texts';
import './intro.css';

interface Screen {
  id: string;
  /** The register tab that gives the colour. */
  tab: string;
  title: string;
  words: ReactNode;
  picture: ReactNode;
}

/** Keeps the screen in the address, so that the way back from another page leads here. */
const AT = 's';

function useScreens(source: string): Screen[] {
  const edition = useEditionName();
  const { what, worth, free, data, ready } = text;
  return [
    {
      id: 'what',
      tab: 'about',
      title: what.title,
      words: (
        <>
          <p>{what.text}</p>
          <p>{what.result}</p>
        </>
      ),
      picture: <Questions />,
    },
    {
      id: 'worth',
      tab: 'home',
      title: worth.title,
      words: (
        <>
          <p className="in-figure">
            <strong>{worth.figure}</strong> {worth.figureLabel}
          </p>
          <p>{worth.text}</p>
          <p>{worth.promise}</p>
          <p className="in-source">{worth.source}</p>
        </>
      ),
      picture: (
        <span role="img" aria-label={worth.picture}>
          <Returns />
        </span>
      ),
    },
    {
      id: 'free',
      tab: 'job',
      title: free.title,
      words: (
        <>
          <p>{free.text}</p>
          {source && (
            <p>
              {free.open}{' '}
              <a href={source} target="_blank" rel="noreferrer">
                {source.replace('https://', '')}
              </a>
            </p>
          )}
        </>
      ),
      picture: <Price />,
    },
    {
      id: 'data',
      tab: 'provision',
      title: data.title[edition],
      words: (
        <>
          <p>{data.text[edition]}</p>
          <p>{data.backup}</p>
          <p>{data.account[edition]}</p>
          <Link to={PRIVACY_PATH} className="in-more">
            {data.more}
            <Icon name="next" size={20} />
          </Link>
        </>
      ),
      picture: <Kept edition={edition} />,
    },
    {
      id: 'ready',
      tab: 'health',
      title: ready.title,
      words: <p>{ready.missing}</p>,
      picture: (
        <ul className="in-things">
          {ready.items.map(([thing, name, hint], n) => (
            <li key={name} className="in-part" style={{ '--n': n * 2 } as CSSProperties}>
              <Thing name={thing} />
              <span>
                <strong>{name}</strong>
                <span>{hint}</span>
              </span>
            </li>
          ))}
        </ul>
      ),
    },
  ];
}

export function IntroPage({ source = __PROJECT__.source }: { source?: string }) {
  const screens = useScreens(source);
  const last = screens.length - 1;
  const navigate = useNavigate();
  const known = (useCases().data?.length ?? 0) > 0;
  const [params, setParams] = useSearchParams();
  const [at, setAt] = useState(() => Math.min(last, Math.max(0, Number(params.get(AT)) || 0)));
  // The first picture comes in as well: its parts need one frame in the place they come from.
  const [drawn, setDrawn] = useState(false);
  const track = useRef<HTMLDivElement>(null);
  /** The screen a button leads to: what scrolls past on the way there does not count. */
  const heading = useRef<number | null>(null);

  const show = useCallback((n: number, smooth: boolean) => {
    const box = track.current;
    box?.scrollTo?.({ left: n * box.clientWidth, behavior: smooth && !isStill() ? 'smooth' : 'instant' });
  }, []);
  const go = useCallback(
    (n: number) => {
      const next = Math.min(last, Math.max(0, n));
      heading.current = next;
      setAt(next);
      show(next, true);
    },
    [last, show],
  );

  useEffect(() => {
    document.title = `${text.label} | opensteuer`;
    const frame = requestAnimationFrame(() => setDrawn(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  // The place of the screen depends on the width, so it is set again when a tablet turns.
  const now = useRef(at);
  now.current = at;
  useEffect(() => {
    const keep = () => show(now.current, false);
    keep();
    window.addEventListener('resize', keep);
    return () => window.removeEventListener('resize', keep);
  }, [show]);
  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      const way = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (way === 0 || event.altKey || event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      go(now.current + way);
    };
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  }, [go]);

  function scrolled() {
    const box = track.current;
    if (!box || box.clientWidth === 0) return;
    const place = Math.round(box.scrollLeft / box.clientWidth);
    if (heading.current !== null && place !== heading.current) return;
    heading.current = null;
    if (place !== at) setAt(place);
  }

  function leave() {
    markIntroSeen();
    navigate(known ? '/uebersicht' : '/start');
  }

  return (
    <main className="intro" data-tab={screens[at]!.tab}>
      <header className="in-top">
        <Brand />
        <Button variant="quiet" onClick={leave}>
          {known ? text.close : text.skip}
        </Button>
      </header>
      <div
        ref={track}
        className="in-track"
        role="group"
        aria-label={text.label}
        tabIndex={0}
        onScroll={scrolled}
        onPointerDown={() => (heading.current = null)}
        onWheel={() => (heading.current = null)}
        // The address follows when somebody leaves for another page.
        onClickCapture={(event) => event.target instanceof Element && event.target.closest('a') && setParams({ [AT]: String(at) }, { replace: true })}
      >
        {screens.map((screen, n) => (
          <section key={screen.id} className={`in-screen${drawn && n === at ? ' in-screen--on' : ''}`} data-tab={screen.tab} aria-labelledby={`intro-${screen.id}`} inert={n !== at}>
            <div className="in-words">
              <h1 id={`intro-${screen.id}`}>{screen.title}</h1>
              {screen.words}
            </div>
            <div className="picture in-picture">{screen.picture}</div>
          </section>
        ))}
      </div>
      <footer className="in-foot">
        <p className="sr-only" aria-live="polite">
          {text.position(at + 1, screens.length, screens[at]!.title)}
        </p>
        <div className="in-dots">
          {screens.map((screen, n) => (
            <button key={screen.id} type="button" aria-label={text.goTo(screen.title)} aria-current={n === at ? 'step' : undefined} onClick={() => go(n)} />
          ))}
        </div>
        {at > 0 && (
          <Button variant="quiet" className="in-back" onClick={() => go(at - 1)}>
            <Icon name="back" size={20} />
            <span>{text.back}</span>
          </Button>
        )}
        <Button variant="primary" className="in-next" onClick={() => (at === last ? leave() : go(at + 1))}>
          {at < last ? text.next : known ? text.toOverview : text.begin}
        </Button>
      </footer>
    </main>
  );
}
