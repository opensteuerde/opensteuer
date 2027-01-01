// Whether the questions are spoken or typed. The mode belongs to the app, so that the conversation goes on from the first
// questions into the case; a page says what it is about (VoicePage). The steps stay the same and only show the stage.

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { fetchStatus } from '../assistant/api';
import { Mascot } from '../components/Mascot';
import type { Term } from '../explain/api';
import { useExplanations } from '../explain/api';
import type { Question } from '../types';
import { Button, Icon } from '../ui';
import { findVoice, type Ready } from './choice';
import { ModelOffer } from './ModelOffer';
import type { Voice } from './provider';
import { Script } from './script';
import { fetchPrivate } from './server';
import { Setup } from './Setup';
import { v } from './texts';
import './voice.css';

interface Talk {
  talking: Ready | null;
  script: Script;
  start: (year: number) => void;
  stop: () => void;
  choose: () => void;
}

interface Page {
  year: number;
  id: number | null;
  /** Names and addresses; no service outside may get them. */
  names: string[];
  /** Something of the case was answered before. */
  begun: boolean;
}

export interface Mode {
  on: boolean;
  voice: Voice | null;
  script: Script;
  /** Nothing of the answers leaves the device: names may be said. */
  hears: boolean;
  /** Nothing of what is read aloud leaves it. */
  speaks: boolean;
  start: () => void;
  stop: () => void;
  /** Opens the choice of who listens. */
  choose: () => void;
  mayAsk: (question: Question) => boolean;
  mayOffer: (topics: string[]) => boolean;
  page: Page;
  terms: Term[];
  /** A model of the assistant may read the answers of this case: people can tell several things at once. */
  thinks: boolean;
}

const TalkContext = createContext<Talk | null>(null);
const ModeContext = createContext<Mode | null>(null);
/** Null on pages without questions. */
export const useVoiceMode = () => useContext(ModeContext);

const privateQuery = (year: number) => ({ queryKey: ['voice', 'private', year], queryFn: () => fetchPrivate(year), staleTime: Infinity });

const modelQuery = { queryKey: ['assistant'], queryFn: fetchStatus };

export function VoiceMode({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [talking, setTalking] = useState<Ready | null>(null);
  /** The year the choice was opened for, null while it is closed. */
  const [choosing, setChoosing] = useState<number | null>(null);
  const year = useRef(0);
  const [script] = useState(() => new Script());

  const value = useMemo<Talk>(() => {
    const start = async () => {
      const found = await findVoice().catch(() => null);
      found?.voice.speaker?.prime?.();
      // Without the list of private questions nothing can be told apart, so nothing is said.
      const known = found && (found.allAllowed || (await client.fetchQuery(privateQuery(year.current)).catch(() => null)));
      if (!known) return setChoosing(year.current);
      // Known before the first question, because a step may begin with an invitation instead.
      await client.fetchQuery(modelQuery).catch(() => null);
      setChoosing(null);
      setTalking(found);
    };
    return {
      talking,
      script,
      start(of) {
        year.current = of;
        // Some browsers only speak later if they did it once within the tap itself.
        if (globalThis.speechSynthesis) speechSynthesis.speak(new SpeechSynthesisUtterance(''));
        void start();
      },
      stop() {
        script.pause();
        setTalking(null);
      },
      choose: () => setChoosing(year.current),
    };
  }, [talking, client, script]);

  return (
    <TalkContext value={value}>
      {children}
      {choosing !== null && <SetupDialog onReady={() => value.start(choosing)} onClose={() => setChoosing(null)} onRevoked={value.stop} />}
    </TalkContext>
  );
}

/** Lets the questions of this page be spoken. */
export function VoicePage({ year, id, names, begun, children }: Page & { children: ReactNode }) {
  const talk = useContext(TalkContext);
  const { talking } = talk ?? {};
  const hidden = useQuery({ ...privateQuery(year), enabled: talking != null && !talking.allAllowed });
  const terms = useExplanations(talking ? year : undefined).data?.terms;
  const model = useQuery({ ...modelQuery, enabled: talking != null }).data;
  const thinks = id !== null && model?.configured === true && (model.local || model.case_data);
  const known = names.filter((name) => name.trim().length > 1).join('\n');
  const mode = useMemo<Mode | null>(() => {
    if (!talk) return null;
    const { voice, allAllowed } = talking ?? {};
    const local = voice?.speaker?.receiver.local ?? true;
    const page = { year, id, names: known ? known.split('\n') : [], begun };
    return {
      on: talking != null,
      voice: voice ? (local ? voice : { ...voice, speaker: withoutNames(voice, page.names) }) : null,
      script: talk.script,
      hears: voice?.listener.receiver.local ?? true,
      speaks: local,
      start: () => talk.start(year),
      stop: talk.stop,
      choose: talk.choose,
      mayAsk: (q) => allAllowed === true || (hidden.data !== undefined && !hidden.data.questions.includes(q.pattern ?? q.key)),
      mayOffer: (topics) => allAllowed === true || (hidden.data !== undefined && !topics.some((topic) => hidden.data.topics.includes(topic))),
      page,
      terms: terms ?? [],
      thinks,
    };
  }, [talk, talking, hidden.data, terms, year, id, known, begun, thinks]);
  return <ModeContext value={mode}>{children}</ModeContext>;
}

/** The last guard before a sentence goes to a service: the scripts leave names out already. */
function withoutNames(voice: Voice, names: string[]): Voice['speaker'] {
  const { speaker } = voice;
  if (!speaker) return null;
  return {
    ...speaker,
    speak: (text, signal) => speaker.speak(names.reduce((clean, name) => clean.replaceAll(name, v.nameless), text), signal),
  };
}

const { example } = v.setup;

/** What it is like comes before who gets what. */
function SetupDialog({ onReady, onClose, onRevoked }: { onReady: () => void; onClose: () => void; onRevoked: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);
  return (
    <dialog ref={dialog} className="voice-choose" aria-labelledby="voice-choose-title" onClose={onClose}>
      <header className="voice-choose-head">
        <div>
          <h2 id="voice-choose-title">{v.setup.title}</h2>
          <p>{v.setup.intro}</p>
        </div>
        <button type="button" className="voice-choose-close" aria-label={v.setup.close} onClick={onClose}>
          <Icon name="close" size={20} />
        </button>
        <div className="voice-example" role="img" aria-label={example.label}>
          <span className="voice-example-ask">
            <Mascot size={24} />
            {example.question}
          </span>
          <span className="voice-example-say">
            <span className="voice-example-wave">
              {[0, 1, 2, 3, 4].map((n) => (
                <i key={n} />
              ))}
            </span>
            {example.answer}
          </span>
          <span className="voice-example-value">
            <Icon name="check" size={20} />
            {example.value}
          </span>
        </div>
      </header>
      <ModelOffer onLeave={onClose} />
      <Setup onReady={onReady} onCancel={onClose} onRevoked={onRevoked} />
    </dialog>
  );
}

/** Beside a typed question: the way to the spoken one. */
export function SpeakButton() {
  const mode = useVoiceMode();
  if (!mode || mode.on) return null;
  return (
    <div className="voice-start">
      <Button onClick={mode.start}>
        <Icon name="speak" size={20} />
        {v.start}
      </Button>
    </div>
  );
}
