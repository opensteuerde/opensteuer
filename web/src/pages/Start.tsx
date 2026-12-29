// The first step of a new case: who files, how, with how many children. Creates the case with exactly
// what was answered and hands over to the flow.

import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { api } from '../api';
import { ActionBar, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { AnsweredLine } from '../flow/AnsweredLine';
import { isTapped, QuestionField } from '../flow/QuestionField';
import { Button } from '../ui';
import { isBlank, parseDraft, type Drafts } from '../flow/drafts';
import { f } from '../filing/texts';
import { useCases } from '../dashboard/useCases';
import { dueText } from '../people/due';
import { OtherYear } from '../people/OtherYear';
import { useCatalogue, useStore, useYears } from '../hooks';
import { t } from '../texts';
import { yearLink } from '../year/YearPage';
import type { Filing, Question } from '../types';
import { useVoiceMode, VoicePage } from '../voice/mode';
import { StartTalk } from '../voice/StartTalk';

const CHILDREN = ['0', '1', '2', '3', '4'];
const FILINGS = ['single', 'joint', 'separate'] as const;
/** The tapped answer is seen for this long before the next question comes. */
const SEEN_MS = 200;

/** A question of this page that no catalogue has, in the form the other steps use. */
const asked = (key: keyof typeof t.who.ask, type: Question['type'], options: Question['options'] = []): Question => ({
  key, pattern: key, type, options, section: 'about', entity: 'household', required: true, default: null, whole: false, min: null, max: null, screen: 'start', topic: null, problem: null,
  text: { ...t.who.ask[key], help: '', where_to_find: '', form: '' },
});

/** `/start`: a new person, or with `von` and `jahr` another year of the people of that case. */
export function Start() {
  const [params] = useSearchParams();
  const from = params.get('von');
  const cases = useCases();
  const source = cases.data?.find((a) => String(a.id) === from && a.entities.length > 0);
  const year = Number(params.get('jahr'));
  if (from && cases.isPending) return <p className="page muted">{t.loading}</p>;
  return source && year ? <OtherYear source={source} year={year} /> : <NewCase />;
}

function NewCase() {
  const [params] = useSearchParams();
  const usual = useYears().data?.usual;
  const year = Number(params.get('jahr')) || usual;
  return year ? (
    <VoicePage year={year} id={null} names={[]} begun={false}>
      <FirstQuestions />
    </VoicePage>
  ) : (
    <FirstQuestions />
  );
}

/** The spoken first questions name the answers of the first person without the person. */
const PERSONAL: Record<string, string> = { birth: 'tp.p1.birth_date', church: 'tp.p1.church_member', state: 'tp.p1.state' };

function FirstQuestions() {
  const talk = useVoiceMode();
  /** What was said aloud, for the origin of the facts. */
  const spoken = useRef(new Set<string>());
  const navigate = useNavigate();
  const client = useQueryClient();
  const store = useStore();
  const [params] = useSearchParams();
  const years = useYears();
  const wanted = years.data?.years.find((y) => y === Number(params.get('jahr')));
  const [drafts, setDrafts] = useState<Drafts>({});
  const [passed, setPassed] = useState<string[]>([]);
  // An answered question that was opened again.
  const [again, setAgain] = useState<string>();
  // Tapped and about to go on: no button may appear that is gone a moment later.
  const [tapped, setTapped] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [finished, setFinished] = useState(false);
  const saving = useRef(false);
  const pause = useRef<ReturnType<typeof setTimeout>>(undefined);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => () => clearTimeout(pause.current), []);

  const year = drafts.year === undefined ? (wanted ?? years.data?.usual) : Number(drafts.year);
  const catalogue = useCatalogue(year);
  const known = (suffix: string): Question[] => {
    const found = catalogue.data?.questions.find((q) => q.pattern === `tp.{taxpayer}.${suffix}`);
    return found ? [{ ...found, key: `tp.p1.${suffix}` }] : [];
  };
  const questions: Question[] = [
    ...(wanted ? [] : [asked('year', 'choice', (years.data?.years ?? []).map((y) => ({ value: String(y), label: String(y) })))]),
    asked('filing', 'choice', FILINGS.map((value) => ({ value, ...t.who.filingChoices[value] }))),
    asked('name', 'text'),
    ...(drafts.filing === 'joint' ? [asked('partner', 'text')] : []),
    ...known('birth_date'),
    asked('children', 'choice', CHILDREN.map((value) => ({ value, label: value }))),
    ...known('church_member'),
    ...(drafts['tp.p1.church_member'] === true ? known('state') : []),
  ];
  const shown: Drafts = { year: year === undefined ? undefined : String(year), ...drafts };
  const current = questions.find((q) => q.key === again) ?? questions.find((q) => !passed.includes(q.key));

  // The next question gets the cursor, on a touch screen without calling up the keyboard.
  const currentKey = current?.key;
  const before = useRef(currentKey);
  useEffect(() => {
    if (before.current === currentKey) return;
    const first = before.current === undefined;
    before.current = currentKey;
    if (first) return;
    const row = form.current?.querySelector<HTMLElement>('.row--large');
    if (!row) {
      form.current?.querySelector<HTMLElement>('button[type="submit"]')?.focus({ preventScroll: true });
      return;
    }
    row.tabIndex = -1;
    const touch = typeof window.matchMedia !== 'function' || window.matchMedia('(pointer: coarse)').matches;
    ((touch ? null : row.querySelector<HTMLElement>('[data-autofocus]')) ?? row).focus({ preventScroll: true });
    row.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }, [currentKey]);

  /** Takes the answer to this question, or says what is wrong with it. */
  function goOn(question: Question, given: Drafts) {
    const own = question.screen === 'start';
    const parsed = parseDraft(question, given[question.key]);
    const wrong = 'error' in parsed ? parsed.error : own && isBlank(given[question.key]) ? t.errors.nameRequired : undefined;
    if (wrong) {
      setError(wrong);
      focusInvalid(form.current);
      return;
    }
    setPassed((old) => [...new Set([...old, question.key])]);
    setAgain(undefined);
    setTapped(undefined);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (current) goOn(current, shown);
    else void create();
  }

  async function create() {
    if (saving.current || year === undefined) return;
    saving.current = true;
    setBusy(true);
    setFailed(false);
    try {
      const filing = drafts.filing as Filing;
      const people = [drafts.name, ...(filing === 'joint' ? [drafts.partner] : [])].map((one) => String(one).trim());
      const { id } = await api.createCase(people.join(' und '), filing, year);
      const facts = questions
        .filter((q) => q.screen !== 'start')
        .flatMap((q) => {
          const parsed = parseDraft(q, drafts[q.key]);
          return 'value' in parsed && parsed.value !== null ? [[q.key, parsed.value] as const] : [];
        });
      await store(id, {
        add: people.map((label, i) => ({ kind: 'taxpayer' as const, id: `p${i + 1}`, label })),
        facts: Object.fromEntries(facts),
        spoken: facts.map(([key]) => key).filter((key) => spoken.current.has(key)),
        interview: { children: Number(drafts.children), seen: ['f:about:p1'] },
      });
      await client.invalidateQueries({ queryKey: ['cases'] });
      navigate(yearLink(id));
    } catch {
      setFailed(true);
      saving.current = false;
      setBusy(false);
    }
  }

  // The last spoken answer is in place now.
  useEffect(() => {
    if (!finished) return;
    setFinished(false);
    void create();
  });

  if (year === undefined || !catalogue.data) return <p className="page muted">{years.isError || catalogue.isError ? t.loadFailed : t.loading}</p>;
  if (talk?.on) {
    const short = Object.fromEntries(Object.entries(PERSONAL).map(([name, key]) => [name, shown[key]]));
    return (
      <div className="flow flow--start">
        <StartTalk
          year={year}
          years={years.data?.years ?? []}
          drafts={{ ...shown, ...short }}
          birth={known('birth_date')[0]}
          church={known('church_member')[0]}
          state={known('state')[0]}
          busy={busy}
          failure={failed ? t.saveFailed : null}
          onChange={(name, value, said) => {
            const key = PERSONAL[name] ?? name;
            setDrafts((old) => ({ ...old, [key]: value }));
            setPassed((old) => [...new Set([...old, key])]);
            spoken.current[said ? 'add' : 'delete'](key);
          }}
          onDone={() => setFinished(true)}
          onBack={() => navigate('/uebersicht')}
        />
      </div>
    );
  }
  const blank = current && isBlank(shown[current.key]);
  return (
    <div className="flow flow--start">
      <form ref={form} className="step" onSubmit={submit} noValidate>
        <Heading title={t.who.title(year)} intro={dueText(year, years.data?.deadlines[year]) ?? t.who.intro} group="about" opening={passed.length === 0} />
        <div className="ledger ledger--talk">
          {questions.map((q) =>
            q === current ? (
              <QuestionField
                key={q.key}
                question={q}
                single={false}
                large
                value={shown[q.key]}
                error={error}
                disabled={busy}
                onChange={(value) => {
                  const given = { ...shown, [q.key]: value };
                  setDrafts({ ...drafts, [q.key]: value });
                  spoken.current.delete(q.key);
                  setError(undefined);
                  if (value === undefined || !isTapped(q)) return;
                  setTapped(q.key);
                  clearTimeout(pause.current);
                  pause.current = setTimeout(() => goOn(q, given), SEEN_MS);
                }}
              />
            ) : (
              passed.includes(q.key) && (
                <AnsweredLine
                  key={q.key}
                  question={q}
                  draft={shown[q.key]}
                  disabled={busy}
                  onOpen={() => {
                    clearTimeout(pause.current);
                    setError(undefined);
                    setTapped(undefined);
                    setAgain(q.key);
                  }}
                />
              )
            ),
          )}
        </div>
        {!current && <p className="meta">{f.hint.start}</p>}
        <ActionBar>
          {failed && (
            <p role="alert" className="ui-field-error">
              {t.saveFailed}
            </p>
          )}
          <div className="action-row">
            {current && current.screen !== 'start' && blank && (
              <Button variant="quiet" onClick={() => goOn(current, shown)}>
                {t.step.later}
              </Button>
            )}
            {!(current && isTapped(current) && (blank || tapped === current.key)) && <SubmitButton busy={busy}>{current ? t.step.next : t.who.begin}</SubmitButton>}
          </div>
        </ActionBar>
      </form>
    </div>
  );
}
