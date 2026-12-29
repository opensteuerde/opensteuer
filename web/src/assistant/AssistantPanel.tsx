import { useQuery } from '@tanstack/react-query';
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { fetchStatus, MAX_MESSAGE_CHARS } from './api';
import './assistant.css';
import { Mascot } from '../components/Mascot';
import { Button, Icon, type IconName } from '../ui';
import { Answer } from './Answer';
import { aboutOf, agree, cancelPending, stopAnswer, submit, useConversation } from './conversation';
import { IncludedOffer, offersModel } from './Included';
import { texts } from './texts';

interface Props {
  year: number;
  /** The case the questions are about, if one is open. */
  caseId: number | null;
  /** Key of the question the person is looking at, if any. */
  questionKey?: string;
  /** Engine node of a "Why?" page, if any. */
  node?: string;
  /** The app opens the panel from several places; without it the panel brings its own button. */
  control?: { open: boolean; close: () => void };
}

/** The pictures of the three examples, in their order. */
const STARTER_ICONS: Record<keyof typeof texts.starters, IconName[]> = {
  question: ['help', 'find', 'form'],
  node: ['help', 'why', 'entries'],
  case: ['entries', 'save', 'time'],
  general: ['help', 'time', 'device'],
};

/** On a touch screen the keyboard would cover the examples, so the field waits for a tap. */
const touch = () => window.matchMedia?.('(pointer: coarse)').matches ?? false;

const FOCUSABLE = 'button:not(:disabled), textarea, a[href], summary, input:not(:disabled)';

/** "Frag Batzi": a button that opens the help chat as a bottom sheet or side panel. */
export function AssistantPanel({ year, caseId, questionKey, node, control }: Props) {
  const [opened, setOpened] = useState(false);
  const open = control?.open ?? opened;
  const [draft, setDraft] = useState('');
  const { log, busy, error, pending } = useConversation(caseId);
  const status = useQuery({ queryKey: ['assistant'], queryFn: fetchStatus, enabled: open });
  /** Whether a sentence about the open question becomes proposals. */
  const reads = caseId !== null && questionKey !== undefined && status.data?.configured === true && status.data.provider === 'device';
  const label = reads ? texts.tellLabel : texts.inputLabel;
  /** Where the focus was before the panel opened. */
  const before = useRef<HTMLElement | null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const inputId = useId();

  const close = () => {
    cancelPending(caseId);
    if (control) control.close();
    else setOpened(false);
  };
  const closeNow = useRef(close);
  closeNow.current = close;

  useEffect(() => {
    if (!open) return;
    before.current = document.activeElement as HTMLElement | null;
    (touch() ? dialog : input).current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      // An explanation that a field in the chat opened lies above and has its own keys.
      if (document.querySelector('dialog[open]')) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        closeNow.current();
        return;
      }
      if (event.key !== 'Tab' || !dialog.current) return;
      const items = [...dialog.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
      const first = items[0];
      const last = items[items.length - 1];
      const inside = dialog.current.contains(document.activeElement);
      if (event.shiftKey && (!inside || document.activeElement === first)) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && (!inside || document.activeElement === last)) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      before.current?.focus();
    };
  }, [open]);

  useEffect(() => {
    if (error) setDraft((typed) => typed || error.question);
  }, [error]);

  // The newest question moves to the top of the view; its answer then grows below without jumping.
  useLayoutEffect(() => {
    if (open) end.current?.lastElementChild?.scrollIntoView?.({ block: 'start' });
  }, [open, log.length]);

  const about = aboutOf(questionKey, node);
  const place = questionKey ? 'question' : node ? 'node' : caseId !== null ? 'case' : 'general';
  // Offered for each screen until something was asked there.
  const offered = !busy && !pending && log[log.length - 1]?.about !== about;

  function send(text: string) {
    const message = text.trim();
    if (!message || busy || pending) return;
    setDraft('');
    void submit(caseId, { year, assessment_id: caseId ?? undefined, question_key: questionKey, node, message });
  }

  const fresh = log.length === 0;
  const starters = (
    <ul className={fresh ? 'assistant-tiles' : 'assistant-chips'} aria-label={texts.starterLabel}>
      {texts.starters[place].map((starter, at) => (
        <li key={starter}>
          <button type="button" onClick={() => send(starter)}>
            <Icon name={STARTER_ICONS[place][at]!} size={fresh ? 20 : 16} />
            {starter}
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <div className="assistant">
      {!control && (
        <Button aria-haspopup="dialog" onClick={() => setOpened(true)}>
          {texts.open}
        </Button>
      )}
      {open && (
        <div className="assistant-backdrop" onMouseDown={(event) => event.target === event.currentTarget && close()}>
          <div ref={dialog} className="assistant-panel" role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}>
            <div className="assistant-head">
              <Link to="/assistent" className="assistant-round" aria-label={texts.settings} onClick={close}>
                <Icon name="settings" size={20} />
              </Link>
              <div>
                <h2 id={titleId}>{texts.title}</h2>
                {status.data && <p>{texts.answers(status.data)}</p>}
              </div>
              <button type="button" className="assistant-round" aria-label={texts.close} onClick={close}>
                <Icon name="close" size={20} />
              </button>
            </div>
            <div className="assistant-log">
              {fresh && (
                <div className="assistant-hello">
                  <span className="assistant-face">
                    <Mascot size={60} />
                  </span>
                  <p className="assistant-lead">{texts.hello[place]}</p>
                  <p>
                    {reads ? texts.tellIntro : texts.intro}{' '}
                    <Link to="/begriffe" onClick={close}>
                      {texts.terms}
                    </Link>
                  </p>
                  {offersModel(status.data) && <IncludedOffer first="model" onDone={() => input.current?.focus()} />}
                  {offered && starters}
                </div>
              )}
              <div ref={end}>
                {log.map((item, index) => (
                  <Answer key={index} item={item} caseId={caseId} busy={busy && index === log.length - 1} onLeave={close} onAsk={index === log.length - 1 && !busy && !pending && !offered ? send : undefined} />
                ))}
              </div>
            </div>
            {error && (
              <p className="assistant-error" role="alert">
                <Icon name="alert" size={20} />
                {error.text}
              </p>
            )}
            {pending && (
              <div className="assistant-notice" role="alert">
                <p>{texts.notice(pending.status)}</p>
                <Button
                  variant="primary"
                  onClick={() => {
                    input.current?.focus();
                    void agree(caseId);
                  }}
                >
                  {texts.consent}
                </Button>
                <Button
                  variant="quiet"
                  onClick={() => {
                    setDraft(pending.question.message);
                    cancelPending(caseId);
                    input.current?.focus();
                  }}
                >
                  {texts.cancel}
                </Button>
              </div>
            )}
            {offered && !fresh && starters}
            <form
              className="assistant-form"
              onSubmit={(event) => {
                event.preventDefault();
                send(draft);
              }}
            >
              <label htmlFor={inputId} className="sr-only">
                {label}
              </label>
              <textarea
                id={inputId}
                ref={input}
                rows={1}
                placeholder={label}
                maxLength={MAX_MESSAGE_CHARS}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    send(draft);
                  }
                }}
              />
              {/* The built-in help is there at once, only a model takes its time. */}
              {busy && log[log.length - 1]?.status.configured ? (
                <button
                  type="button"
                  className="assistant-send"
                  aria-label={texts.stop}
                  onClick={() => {
                    input.current?.focus();
                    stopAnswer(caseId);
                  }}
                >
                  <Icon name="stop" />
                </button>
              ) : (
                <button type="submit" className="assistant-send" aria-label={reads ? texts.sendAny : texts.send} disabled={!draft.trim() || busy || pending !== null}>
                  <Icon name="send" size={20} />
                </button>
              )}
            </form>
            <p className="assistant-limits">{texts.limits(status.data)}</p>
          </div>
        </div>
      )}
    </div>
  );
}
