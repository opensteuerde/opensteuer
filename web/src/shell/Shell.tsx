// The frame of the app: one bar at the top. While answering it only says where one is, how far it is and
// what comes out so far; everything else is out of the way. Phones get the pages as a bar at the bottom.

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useParams } from 'react-router';
import { AssistantPanel } from '../assistant/AssistantPanel';
import { forgetConversation } from '../assistant/conversation';
import { useCases } from '../dashboard/useCases';
import { selectedCase } from '../dashboard/model';
import { INTRO_PATH } from '../intro/seen';
import { PRIVACY_PATH } from '../privacy/path';
import { Brand } from '../components/Brand';
import { Explainer } from '../explain/Explainer';
import { Mascot } from '../components/Mascot';
import { ResultBar } from '../components/ResultBar';
import { CONNECT_PATH, DEVICE_PATH, useEdition } from '../edition';
import { stepPath } from '../flow/names';
import { progressOf } from '../flow/progress';
import { useYears } from '../hooks';
import { isOpen, sectionsOf, type FieldsStep, type Section } from '../plan';
import { labelOf } from '../questions';
import { savingsLink } from '../savings/Teaser';
import { s as savings } from '../savings/texts';
import { t } from '../texts';
import { Button, buttonClass, Icon, type IconName } from '../ui';
import { useCase, type LoadedCase } from '../useCase';
import { HelpContext, type About } from './help';
import { placeOf, Stations, stationsOf } from './Stations';

let lastShown: number | null = null;

export function Shell() {
  const params = useParams();
  const id = params.id === undefined ? null : Number(params.id);
  return id === null ? <Frame id={null} loaded={null} /> : <CaseFrame id={id} />;
}

function CaseFrame({ id }: { id: number }) {
  const { loaded, failed } = useCase(id);
  return <Frame id={id} loaded={loaded} failed={failed} />;
}

/** `also`: another page that belongs to the same entry. */
function Item({ to, icon, label, also }: { to: string; icon: IconName; label: string; also?: string }) {
  const { pathname } = useLocation();
  return (
    <NavLink to={to} className={({ isActive }) => `nav-item${isActive || pathname === also ? ' active' : ''}`}>
      <Icon name={icon} />
      <span>{label}</span>
    </NavLink>
  );
}

const SETTINGS = ['/assistent', CONNECT_PATH, '/aktualisieren', DEVICE_PATH];

function Pages({ id }: { id: number | null }) {
  const edition = useEdition();
  const settings = SETTINGS.includes(useLocation().pathname);
  // One entry alone says nothing: the name of the program leads there as well.
  if (id === null && !settings) return null;
  return (
    <nav aria-label={t.nav.label} className="pages">
      <Item to="/uebersicht" icon="overview" label={t.nav.overview} />
      {settings && edition && <Item to={DEVICE_PATH} icon="device" label={t.nav.device} />}
      {settings && <Item to="/assistent" icon="help" label={t.nav.helper} also={CONNECT_PATH} />}
      {settings && !edition && <Item to="/aktualisieren" icon="refresh" label={t.nav.rules} />}
      {id !== null && !settings && (
        <>
          <Item to={`/fall/${id}/los`} icon="entries" label={t.nav.entries} />
          <Item to={savingsLink(id)} icon="save" label={savings.nav} />
          <Item to={`/fall/${id}/abgeben`} icon="form" label={t.nav.form} also={`/fall/${id}/formular`} />
        </>
      )}
    </nav>
  );
}

/** `failed`: there is nothing to answer, only a page that says so. */
function Frame({ id, loaded, failed = false }: { id: number | null; loaded: LoadedCase | null; failed?: boolean }) {
  const { pathname, search } = useLocation();
  const edition = useEdition();
  const menu = useRef<HTMLDialogElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [about, setAbout] = useState<About>({});
  const openHelp = useCallback(() => {
    setMenuOpen(false);
    setHelpOpen(true);
  }, []);
  const help = useMemo(() => ({ open: openHelp, setAbout }), [openHelp]);

  useEffect(() => setMenuOpen(false), [pathname, search]);
  useEffect(() => {
    if (menuOpen) menu.current?.showModal();
  }, [menuOpen]);

  // On the overview the case stands in the address of the page, not in the path.
  const { data: cases = [], isPending } = useCases();
  const known = useRef<number[]>([]);
  useEffect(() => {
    const ids = cases.map((a) => a.id);
    known.current.filter((old) => !ids.includes(old)).forEach(forgetConversation);
    known.current = ids;
  }, [cases]);
  const selected = id === null && pathname === '/uebersicht' ? selectedCase(cases, new URLSearchParams(search).get('fall')) : undefined;
  const shownId = id ?? selected?.id ?? null;
  const usual = useYears().data?.usual;
  const year = loaded?.case.assessment.year ?? selected?.year ?? usual;
  const current = new URLSearchParams(search).get('s');
  // The pages of a case stay at hand where no case is on screen: those of the only one, or of the one looked at last.
  if (shownId !== null) lastShown = shownId;
  const listed = pathname === '/personen' || pathname === '/uebersicht';
  const pagesOf = shownId ?? (cases.length === 1 ? cases[0]!.id : listed ? null : (cases.find((a) => a.id === lastShown)?.id ?? null));
  // A return that was sent is closed: its questionnaire is a page like any other.
  const sent = loaded?.case.assessment.submission;
  const answering = !failed && id !== null && pathname.endsWith('/los') && !(sent && !sent.reopened);
  const crypto = !failed && id !== null && pathname.includes('/krypto/');
  // Before the questions there is no place in them yet.
  const starting = pathname === '/start' || (!failed && id !== null && pathname.endsWith('/jahr'));
  const progress = answering && loaded ? progressOf(loaded, current) : null;
  const stations = progress && loaded ? stationsOf(loaded, current) : [];
  const place = progress && loaded ? placeOf(loaded, current) : null;
  const section = loaded?.steps.find((s) => s.id === current);
  // Until the case is there the first area gives its colour, so that nothing turns grey in between.
  const tab = starting || (answering && !loaded) ? 'about' : answering && section && 'group' in section ? section.group : crypto ? 'money' : undefined;
  return (
    <HelpContext value={help}>
      <div className={`shell${answering || starting || crypto ? ' shell--focus' : ''}`} data-tab={tab}>
        <a href="#main" className="skip">
          {t.nav.skip}
        </a>
        <header className="topbar">
          <Link to="/uebersicht" className="brand" aria-label={`${t.appName}, ${t.nav.overview}`}>
            <Brand />
          </Link>
          {answering && !loaded ? null : answering ? (
            <button type="button" className="where" aria-haspopup="dialog" onClick={() => setMenuOpen(true)}>
              <span>{!section ? '' : 'group' in section ? (t.stationNames[section.group] ?? t.groupNames[section.group]) : section.kind === 'check' ? t.nav.check : t.summary.ready}</span>
              {place && <span className="where-place">{t.step.within(place.at, place.of)}</span>}
              <span className="sr-only">, {t.nav.menu}</span>
              <Icon name="chevron" />
            </button>
          ) : (
            !starting && !crypto && <Pages id={pagesOf} />
          )}
          <div className="topbar-end">
            {answering && loaded && current !== 'summary' && <ResultBar id={id} result={loaded.result} error={loaded.resultError} {...loaded.status} />}
            <Button variant="quiet" className="ask" onClick={openHelp}>
              <Mascot size={24} />
              <span>{t.step.ask}</span>
            </Button>
            {!answering && !starting && (
              <Link to={edition ? DEVICE_PATH : '/assistent'} className={buttonClass('quiet', 'icon-button')} aria-label={edition ? t.nav.device : t.nav.settings}>
                <Icon name="settings" size={20} />
              </Link>
            )}
          </div>
          {progress && (
            <div className="progress" role="progressbar" aria-label={t.step.progressLabel} aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress.percent}>
              {stations.map((s) => (
                <span key={s.key} className="progress-part">
                  <span style={{ width: `${s.filled}%` }} />
                </span>
              ))}
            </div>
          )}
          {progress && id !== null && <Stations id={id} stations={stations} />}
        </header>
        {menuOpen && id !== null && loaded && (
          <dialog ref={menu} className="menu" aria-label={t.nav.entries} onClose={() => setMenuOpen(false)} onClick={(e) => e.target === e.currentTarget && setMenuOpen(false)}>
            <div className="menu-body">
              <div className="menu-head">
                <strong>{t.nav.entries}</strong>
                <Button variant="quiet" className="icon-button" aria-label={t.nav.close} onClick={() => setMenuOpen(false)}>
                  <Icon name="close" size={20} />
                </Button>
              </div>
              <Sections id={id} loaded={loaded} current={current} />
              <Link to={stepPath(id, 'summary')} className={buttonClass('secondary')}>
                {t.step.toResult}
              </Link>
            </div>
          </dialog>
        )}
        <main id="main" className="content" tabIndex={-1}>
          <Explainer year={year}>
            <Outlet />
          </Explainer>
        </main>
        {!answering && !starting && !crypto && (
          <footer className="foot">
            <Link to="/begriffe">{t.nav.terms}</Link>
            <Link to={INTRO_PATH}>{t.nav.intro}</Link>
            <Link to="/info">{t.nav.info}</Link>
            <Link to={PRIVACY_PATH}>{t.nav.privacy}</Link>
            <Link to="/ueber">{t.nav.about}</Link>
            <span>{t.nav.note}</span>
          </footer>
        )}
        {/* Not before the case is known: a chat belongs to its case. */}
        {year !== undefined && !(isPending && id === null) && <AssistantPanel year={year} caseId={shownId} questionKey={about.questionKey} node={about.node} control={{ open: helpOpen, close: () => setHelpOpen(false) }} />}
      </div>
    </HelpContext>
  );
}

/** Sections in the order they are walked; the one on screen also lists its steps. */
function Sections({ id, loaded, current }: { id: number; loaded: LoadedCase; current: string | null }) {
  const { case: c, steps } = loaded;
  const sections = sectionsOf(c, steps, current);
  const entities = c.assessment.entities;
  const joint = c.assessment.filing === 'joint';
  const link = (section: Section) => {
    const target = section.steps.find((s) => s.id === current) ?? section.steps.find((s) => isOpen(c, s)) ?? section.steps[0]!;
    const inner = section.steps.filter((s): s is FieldsStep => s.kind === 'fields');
    return (
      <li key={section.key} data-tab={section.group}>
        <Link to={stepPath(id, target)} className={`section section--${section.state}`} aria-current={section.state === 'current' ? 'true' : undefined}>
          <SectionMark state={section.state} />
          {t.groupNames[section.group]}
          <span className="sr-only">, {t.nav.state[section.state]}</span>
        </Link>
        {section.state === 'current' && section.steps.length > 1 && inner.length > 0 && (
          <ul className="substeps">
            {inner.map((s) => (
              <li key={s.id}>
                <Link to={stepPath(id, s)} className="substep" aria-current={s.id === current ? 'step' : undefined}>
                  {s.short}
                  {inner.filter((x) => x.short === s.short).length > 1 && s.about ? `, ${s.about}` : ''}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </li>
    );
  };
  if (!joint) return <ul className="sections">{sections.map(link)}</ul>;
  // In a joint return each person is one line; only the one being worked on is unfolded.
  const owners = [...new Set(sections.map((s) => s.owner))];
  return (
    <ul className="sections">
      {owners.map((owner) => {
        const own = sections.filter((s) => s.owner === owner);
        const person = entities.find((e) => e.id === owner);
        const name = person ? labelOf(person, entities) : t.nav.shared;
        if (own.some((s) => s.state === 'current')) {
          return (
            <li key={owner}>
              <p className="sections-owner">{name}</p>
              <ul>{own.map(link)}</ul>
            </li>
          );
        }
        const state = own.some((s) => s.state === 'missing') ? 'missing' : own.every((s) => s.state === 'done') ? 'done' : 'todo';
        const steps = own.flatMap((s) => s.steps);
        return (
          <li key={owner}>
            <Link to={stepPath(id, steps.find((s) => isOpen(c, s)) ?? steps[0]!)} className={`section section--${state}`}>
              <SectionMark state={state} />
              {name}
              <span className="sr-only">, {t.nav.state[state]}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function SectionMark({ state }: { state: Section['state'] }) {
  return (
    <span className="section-mark">
      {state === 'done' && <Icon name="check" />}
      {state === 'missing' && <Icon name="alert" />}
    </span>
  );
}
