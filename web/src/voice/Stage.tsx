// One question of the conversation: the question large, below it what Batzi says, what was heard, and the value that needs a
// yes. What is easier typed gets its field right here.

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Mascot } from '../components/Mascot';
import { parseDraft } from '../flow/drafts';
import { Heading } from '../flow/Heading';
import { ActionBar, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { QuestionField, type Draft } from '../flow/QuestionField';
import { Tip } from '../flow/Tip';
import { t } from '../texts';
import type { Question } from '../types';
import { Button, buttonClass, Icon, type ThingName } from '../ui';
import { Conversation, type State, type Turn } from './conversation';
import { explain } from './explainer';
import { useVoiceMode, type Mode } from './mode';
import { phrases } from './phrases';
import type { Voice } from './provider';
import type { Shown } from './readback';
import { v } from './texts';

export interface Ask<A> extends Turn<A> {
  /** Another id is another question. */
  id: string;
  show: (answer: A) => Shown[];
  /** The answers to choose from; a tap is an answer and its yes in one. */
  options?: { label: string; hint?: string; answer: A; chosen?: boolean }[];
  /** Several points of a list: taps collect them, a button takes them. */
  several?: { options: { value: string; label: string; hint?: string }[]; chosen: string[]; take: (values: string[]) => A };
  /** For names and private answers: the field in place of the microphone. */
  typed?: { question: Question; take: (draft: Draft) => void };
  /** What the answer is about, for its explanation. */
  about?: Question;
  /** What is stored so far. */
  before?: string | null;
}

interface Props<A> {
  ask: Ask<A>;
  /** Name of the employer, child or person the step is about. */
  about?: string | null;
  /** Name of the step. */
  name: string;
  tip?: string | null;
  group?: string;
  thing?: ThingName;
  busy: boolean;
  failure: string | null;
  children?: ReactNode;
}

const IDLE: State<never> = { activity: 'waiting', heard: '', line: '', offer: null, note: null, problem: null, spent: false, paused: false };

/** The conversation belongs to the voice and survives every render. */
function useConversation<A>(mode: Mode, ask: Ask<A>, lead: () => string, failure: string | null, onLevel: (level: number) => void) {
  const voice = mode.voice as Voice;
  const { script } = mode;
  // Together with its question: what was offered for the one before must not show under the next.
  const [shown, setShown] = useState<{ id: string; state: State<A> }>({ id: ask.id, state: IDLE });
  const talk = useRef<Conversation<A> | null>(null);
  const latest = useRef(ask);
  /** The sentence before a question is made once, however often it is asked. */
  const said = useRef<{ id: string; line: string } | null>(null);
  const makeLead = useRef(lead);
  useEffect(() => {
    const made = new Conversation<A>(voice, (state) => setShown({ id: latest.current.id, state }), onLevel, script);
    talk.current = made;
    return () => made.stop();
  }, [voice, onLevel, script]);
  useEffect(() => {
    latest.current = ask;
    makeLead.current = lead;
    talk.current?.update(ask);
  });
  useEffect(() => {
    const now = latest.current;
    if (said.current?.id !== now.id) said.current = { id: now.id, line: makeLead.current() };
    const { line } = said.current;
    if (!now.typed) return talk.current?.ask(now, false, line);
    const hint = script.pick('typeIt', phrases.typeIt);
    talk.current?.tell([line, now.question, hint].filter(Boolean).join(' '), `${line} ${hint}`.trim());
    // Only another question starts again.
  }, [ask.id, voice, script]);
  useEffect(() => {
    if (failure && !latest.current.typed) talk.current?.ask(latest.current, false, failure);
  }, [failure]);
  return { state: shown.id === ask.id ? shown.state : IDLE, talk };
}

const BARS = [0, 1, 2, 3, 4];

export function Stage<A>({ ask: given, about, name, tip, group, thing, busy, failure, children }: Props<A>) {
  const mode = useVoiceMode() as Mode;
  const { script, page, terms } = mode;
  const ask: Ask<A> = {
    ...given,
    explain: (doubt, text) => explain(doubt, text, given.about ?? null, { ...page, terms }),
    onAnswer(answer) {
      script.stored();
      given.onAnswer(answer);
    },
  };
  // A name is only said where it stays.
  const lead = () => script.before({ begun: page.begun, group, name, about: mode.speaks ? about : null, tip });
  const orb = useRef<HTMLButtonElement>(null);
  const decide = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<{ id: string; values: string[] } | null>(null);
  const chosen = picked?.id === ask.id ? picked.values : (ask.several?.chosen ?? []);
  const [onLevel] = useState(() => (level: number) => orb.current?.style.setProperty('--level', level.toFixed(2)));
  const { state, talk } = useConversation(mode, ask, lead, failure, onLevel);
  const { offer, problem } = state;
  const activity = busy ? 'thinking' : state.activity;

  // Everything works with the space bar: the focus is on the button that matters now.
  const offered = offer !== null;
  const hands = ask.typed !== undefined;
  useEffect(() => {
    if (hands) return;
    const timer = setTimeout(() => (offered ? decide.current?.querySelector('button') : orb.current)?.focus({ preventScroll: true }));
    return () => clearTimeout(timer);
  }, [offered, ask.id, hands]);

  const press = (work: () => void) => () => {
    talk.current?.stop();
    work();
  };
  // Without credit or a share for today, and without another ear, nothing more is heard here.
  const deaf = problem === 'no_credit' || problem === 'daily_limit';
  const account = [mode.voice?.listener.receiver, mode.voice?.speaker?.receiver].flatMap((r) => (r && !r.local && r.account ? [r.account] : []))[0];
  const note = failure ?? (problem ? v.problems[problem] : state.note);
  return (
    <div className="step voice">
      <Heading title={ask.question} about={about} intro={ask.hint} group={group} thing={thing} tip={tip && !state.line.includes(tip) && <Tip tip={{ text: tip, citation: '' }} />} />
      <div className="voice-stage" data-activity={activity}>
        <div className="voice-top">
          <span className="voice-face">
            <Mascot size={28} />
          </span>
          <p className="voice-line">{state.line || ask.question}</p>
          <span className="voice-tools">
            {!ask.typed && (
              <button type="button" aria-label={v.repeat} title={v.repeat} disabled={busy} onClick={() => talk.current?.repeat()}>
                <Icon name="refresh" size={20} />
              </button>
            )}
            <button type="button" aria-label={v.who} title={v.who} onClick={press(mode.choose)}>
              <Icon name="settings" size={20} />
            </button>
          </span>
        </div>
        {ask.typed && <ByHand key={ask.id} {...ask.typed} busy={busy} onTaken={() => (talk.current?.stop(), script.stored())} />}
        {offer ? (
          <div className="voice-offer">
            <p>{v.understood}</p>
            <dl>
              {ask.show(offer.answer).map(({ label, text }) => (
                <div key={label}>
                  <dt className={label === ask.question ? 'sr-only' : undefined}>{label}</dt>
                  <dd className={text.length > 14 ? 'voice-long' : undefined}>
                    <mark>{text}</mark>
                  </dd>
                </div>
              ))}
            </dl>
            <div className="voice-decide" ref={decide}>
              <Button variant="primary" busy={busy} busyText={v.saving} onClick={() => talk.current?.confirm()}>
                <Icon name="check" size={20} />
                {v.right}
              </Button>
              <Button disabled={busy} onClick={() => talk.current?.reject()}>
                <Icon name="again" size={20} />
                {v.again}
              </Button>
            </div>
          </div>
        ) : null}
        {!ask.typed && !deaf && <div className={`voice-ear${offer ? ' voice-ear--small' : ''}`}>
          <button ref={orb} type="button" className="voice-orb" aria-label={v.press[activity]} disabled={activity === 'thinking'} onClick={() => talk.current?.tap()}>
            {activity === 'waiting' ? <Icon name="speak" size={20} /> : BARS.map((n) => <span key={n} className="voice-bar" />)}
          </button>
          <p className="voice-state" role="status">
            {state.paused ? v.activity.paused : v.activity[activity]}
          </p>
        </div>}
        <p className="voice-heard" aria-live="polite">
          {!offer && state.heard && `„${state.heard}“`}
        </p>
        {note && (
          <p className={failure || problem ? 'ui-field-error' : 'voice-note'} role={failure || problem ? 'alert' : undefined}>
            {note}
          </p>
        )}
        {state.spent && account && (
          <a className={buttonClass()} href={account} target="_blank" rel="noreferrer">
            {v.addCredit}
          </a>
        )}
        {deaf && !ask.typed && (
          <Button variant="primary" onClick={press(mode.stop)}>
            <Icon name="type" size={20} />
            {v.type}
          </Button>
        )}
        {!offer && ask.options && (
          <ul className={`voice-options${ask.options.length === 2 ? ' voice-options--two' : ''}`}>
            {ask.options.map((o) => (
              <Choice key={o.label} {...o} chosen={o.chosen ?? false} disabled={busy} onPress={press(() => ask.onAnswer(o.answer))} />
            ))}
          </ul>
        )}
        {!offer && ask.several && (
          <>
            <ul className="voice-options">
              {ask.several.options.map(({ value, ...o }) => (
                <Choice
                  key={value}
                  {...o}
                  chosen={chosen.includes(value)}
                  disabled={busy}
                  onPress={() => {
                    talk.current?.pause();
                    setPicked({ id: ask.id, values: chosen.includes(value) ? chosen.filter((x) => x !== value) : [...chosen, value] });
                  }}
                />
              ))}
            </ul>
            {picked?.id === ask.id && (
              <Button variant="primary" busy={busy} busyText={v.saving} onClick={press(() => ask.several && ask.onAnswer(ask.several.take(chosen)))}>
                {chosen.length > 0 ? t.step.next : v.none}
              </Button>
            )}
          </>
        )}
        {!offer && ask.before && <p className="muted">{v.before(ask.before)}</p>}
        {!mode.voice?.speaker && <p className="muted">{v.onlyShown}</p>}
        {children}
        {!offer && (
          <div className="voice-wishes">
            <Button disabled={busy} onClick={press(() => ask.onCommand('unknown'))}>
              {v.unknown}
            </Button>
            <Button disabled={busy} onClick={press(() => ask.onCommand('skip'))}>
              {v.skip}
            </Button>
          </div>
        )}
      </div>
      <ActionBar>
        <div className="action-row">
          <Button variant="quiet" className="back" disabled={busy} onClick={press(() => ask.onCommand('back'))}>
            <Icon name="back" />
            <span className="back-word">{t.step.back}</span>
          </Button>
          {!ask.typed && !deaf && (
            <Button disabled={busy || state.paused} onClick={() => talk.current?.pause()}>
              <Icon name="pause" size={20} />
              {v.pause}
            </Button>
          )}
          {(ask.typed || !deaf) && (
            <Button className="primary" onClick={press(mode.stop)}>
              <Icon name="type" size={20} />
              {v.type}
            </Button>
          )}
        </div>
      </ActionBar>
    </div>
  );
}

function Choice({ label, hint, chosen, disabled, onPress }: { label: string; hint?: string; chosen: boolean; disabled: boolean; onPress: () => void }) {
  return (
    <li>
      <button type="button" aria-pressed={chosen} disabled={disabled} onClick={onPress}>
        <strong>{label}</strong>
        {hint && <span>{hint}</span>}
      </button>
    </li>
  );
}

/** The field of one question; an answer that can be read goes on by itself. */
function ByHand({ question, take, busy, onTaken }: { question: Question; take: (draft: Draft) => void; busy: boolean; onTaken: () => void }) {
  const [draft, setDraft] = useState<Draft>();
  const [error, setError] = useState<string>();
  const form = useRef<HTMLFormElement>(null);
  const accept = (value: Draft) => {
    const parsed = parseDraft(question, value);
    const wrong = 'error' in parsed ? parsed.error : parsed.value === null ? t.errors.required : null;
    if (wrong) {
      setError(wrong);
      return focusInvalid(form.current);
    }
    onTaken();
    take(value);
  };
  return (
    <form
      ref={form}
      className="voice-hand"
      noValidate
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        accept(draft);
      }}
    >
      <QuestionField
        question={question}
        single={false}
        large
        value={draft}
        error={error}
        disabled={busy}
        onChange={(value) => {
          setDraft(value);
          setError(undefined);
          if (question.type === 'yes_no') accept(value);
        }}
      />
      {question.type !== 'yes_no' && <SubmitButton busy={busy}>{t.step.next}</SubmitButton>}
    </form>
  );
}
