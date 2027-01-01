// The first step of a new case, one question per screen: who files, how, with how many children. Every answer appears on
// the card beside it. Creates the case with exactly what was answered and hands over to the flow.

import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { api } from '../api';
import { Failed } from '../components/Failed';
import { ActionBar, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { AnsweredLine } from '../flow/AnsweredLine';
import { isTapped, NONE, QuestionField, toggled } from '../flow/QuestionField';
import { Button, ChoiceGroup, Icon, Points } from '../ui';
import { Waiting } from '../flow/Waiting';
import { isBlank, parseDraft, type Drafts } from '../flow/drafts';
import { f } from '../filing/texts';
import { useCases } from '../dashboard/useCases';
import { dueText } from '../people/due';
import { OtherYear } from '../people/OtherYear';
import { formatDate } from '../dashboard/model';
import { useCatalogue, useEarlierYears, useStore, useYears } from '../hooks';
import { Card } from '../start/Card';
import { ChildrenPicture, FilingPicture, YearLeaf } from '../start/Pictures';
import { FromFile, TakeOver, useTakeOver } from '../start/TakeOver';
import { st } from '../start/texts';
import '../start/start.css';
import { t } from '../texts';
import { yearLink } from '../year/YearPage';
import type { Filing, Question } from '../types';
import { SpeakButton, useVoiceMode, VoicePage } from '../voice/mode';
import { StartTalk } from '../voice/StartTalk';

const CHILDREN = ['0', '1', '2', '3', '4'];
const FILINGS = ['single', 'joint', 'separate'] as const;
/** The tapped answer is seen for this long before the next question comes. */
const SEEN_MS = 380;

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
  if (from && cases.isPending) return <Waiting />;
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
  /** The same for the spoken questions, by their short names. */
  const [told, setTold] = useState<string[]>([]);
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
  const earlier = useEarlierYears();
  /** The years before that can still be filed and are not here yet. */
  const missing = (earlier.data?.years ?? []).filter((y) => !y.voluntary_over && y.year !== year && y.case === null && y.filed === null);
  const takeOver = useTakeOver(year ?? 0);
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
    ...(missing.length > 0 ? [asked('filed', 'checks', [...missing.map((y) => ({ value: String(y.year), label: String(y.year) })), { value: NONE, label: st.filed.none }])] : []),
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
    window.scrollTo?.({ top: 0 });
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

  /** What was said about earlier years; nothing if the question was left open. */
  function filedYears() {
    if (isBlank(drafts.filed)) return {};
    const done = String(drafts.filed).split(',');
    return { filed_years: Object.fromEntries(missing.map((y) => [String(y.year), done.includes(String(y.year))])) };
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
        interview: { children: Number(drafts.children), seen: ['f:about:p1'], ...filedYears() },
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

  if (years.isError || catalogue.isError) return <Failed />;
  if (year === undefined || !catalogue.data) return <Waiting />;
  if (talk?.on) {
    const short = Object.fromEntries(Object.entries(PERSONAL).map(([name, key]) => [name, shown[key]]));
    return (
      <div className="flow flow--start">
        <StartTalk
          year={year}
          years={years.data?.years ?? []}
          drafts={{ ...shown, ...short }}
          done={told}
          onAnswered={setTold}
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
  const index = current ? questions.indexOf(current) : questions.length;
  const previous = questions[index - 1];
  const open = missing.filter((y) => !isBlank(drafts.filed) && !String(drafts.filed).split(',').includes(String(y.year))).map((y) => y.year);

  function answer(question: Question, value: Drafts[string]) {
    const given = { ...shown, [question.key]: value };
    setDrafts({ ...drafts, [question.key]: value });
    spoken.current.delete(question.key);
    setError(undefined);
    if (value === undefined || !isTapped(question)) return;
    setTapped(question.key);
    clearTimeout(pause.current);
    pause.current = setTimeout(() => goOn(question, given), SEEN_MS);
  }

  /** The questions whose answers are pictures. */
  function pictures(question: Question) {
    const name = question.text?.question;
    const common = { label: name, variant: 'tiles' as const, disabled: busy, autoFocusFirst: true };
    const chosen = shown[question.key];
    const one = { ...common, selected: isBlank(chosen) ? [] : [String(chosen)], onToggle: (value: string) => answer(question, value) };
    if (question.key === 'year')
      return (
        <ChoiceGroup<string>
          {...one}
          className="st-tiles st-tiles--years"
          options={question.options.map(({ value }) => {
            const deadline = years.data?.deadlines[value];
            const hint = !deadline ? undefined : deadline.running ? st.year.running : deadline.voluntary_over ? st.year.over : st.year.until(formatDate(deadline.voluntary));
            return { value, label: value, hint, icon: <YearLeaf year={Number(value)} /> };
          })}
        />
      );
    if (question.key === 'filing') return <ChoiceGroup<string> {...one} className="st-tiles" options={FILINGS.map((value) => ({ value, ...t.who.filingChoices[value], icon: <FilingPicture filing={value} /> }))} />;
    if (question.key === 'children')
      return <ChoiceGroup<string> {...one} className="st-tiles st-tiles--children" options={CHILDREN.map((value) => ({ value, label: value, hint: st.children(Number(value)), icon: <ChildrenPicture n={Number(value)} /> }))} />;
    if (question.key === 'filed') {
      const done = isBlank(chosen) ? [] : String(chosen).split(',');
      return (
        <ChoiceGroup<string>
          {...common}
          className="st-tiles st-tiles--years"
          selected={done}
          options={missing.map((y) => ({ value: String(y.year), label: String(y.year), hint: st.filed.until(formatDate(y.voluntary)), icon: <YearLeaf year={y.year} done={done.includes(String(y.year))} /> }))}
          onToggle={(value) => answer(question, toggled(question.options, chosen, value))}
        />
      );
    }
    return undefined;
  }

  const title = current ? (current.text?.question ?? current.text?.label ?? '') : st.ready.title(year);
  const why = !current ? st.ready.text : current.key === 'year' ? dueText(year, years.data?.deadlines[year]) : st.why[current.key.split('.').at(-1) as string];
  return (
    <div className="flow flow--start" data-tab="about">
      <form
        ref={form}
        className="step"
        onSubmit={(event) => {
          // None of the years ticked is an answer as well.
          if (current?.key === 'filed' && blank) {
            event.preventDefault();
            setDrafts({ ...drafts, filed: NONE });
            setPassed((old) => [...new Set([...old, 'filed'])]);
            return setAgain(undefined);
          }
          submit(event);
        }}
        noValidate
      >
        <div className="step-side">
          <header className="step-head step-head--opening">
            <h1 className="question" tabIndex={-1}>
              {title}
            </h1>
            <div className="st-count">
              <p>{current ? st.count(index + 1, questions.length) : t.who.title(year)}</p>
              <div aria-hidden="true">
                {questions.map((q, n) => (
                  <span key={q.key} className={n < index ? 'st-dot st-dot--done' : n === index ? 'st-dot st-dot--now' : 'st-dot'} />
                ))}
              </div>
            </div>
            {why && <p className="step-intro">{why}</p>}
            <SpeakButton />
            <Card
              year={year}
              filing={drafts.filing as string | undefined}
              name={drafts.name as string | undefined}
              partner={drafts.partner as string | undefined}
              birth={passed.includes('tp.p1.birth_date') ? (drafts['tp.p1.birth_date'] as string | undefined) : undefined}
              children={isBlank(drafts.children) ? undefined : Number(drafts.children)}
            />
          </header>
        </div>
        {current?.key === 'year' && takeOver.length > 0 && (
          <>
            <TakeOver items={takeOver} />
            <h2 className="st-fresh">{st.take.fresh}</h2>
          </>
        )}
        {current ? (
          <div className="st-ask">
            <QuestionField key={current.key} question={current} single large value={shown[current.key]} error={error} disabled={busy} control={pictures(current)} onChange={(value) => answer(current, value)} />
          </div>
        ) : (
          <>
            <section className="ledger ledger--talk" aria-label={st.ready.answers}>
              {questions.map((q) => (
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
              ))}
            </section>
            <Points large items={[['check', st.ready.free], ...(open.length > 0 ? [['time', st.ready.earlier(open)] as const] : []), ['form', f.hint.start]]} />
          </>
        )}
        {current?.key === 'year' && takeOver.length === 0 && <FromFile year={year} />}
        <ActionBar>
          {failed && (
            <p role="alert" className="ui-field-error">
              {t.saveFailed}
            </p>
          )}
          <div className="action-row">
            {previous && (
              <Button
                variant="quiet"
                className="back"
                disabled={busy}
                onClick={() => {
                  clearTimeout(pause.current);
                  setError(undefined);
                  setTapped(undefined);
                  setAgain(previous.key);
                }}
              >
                <Icon name="back" />
                <span className="back-word">{st.back}</span>
              </Button>
            )}
            {current && (current.screen !== 'start' || current.key === 'filed') && blank && (
              <Button variant="quiet" onClick={() => (setPassed((old) => [...new Set([...old, current.key])]), setAgain(undefined))}>
                {t.step.later}
              </Button>
            )}
            {!(current && isTapped(current) && (blank || tapped === current.key)) && <SubmitButton busy={busy}>{!current ? t.who.begin : current.key === 'filed' && blank ? st.filed.none : t.step.next}</SubmitButton>}
          </div>
        </ActionBar>
      </form>
    </div>
  );
}
