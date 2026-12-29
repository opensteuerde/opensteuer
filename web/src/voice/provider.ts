// What the voice interview needs from whoever listens and speaks. The interview does not know which one it is.

/** Where sound and texts go: nowhere, or to somebody with a name, which needs a yes first (ADR-0007). `account`: where a person adds credit. */
export type Receiver = { local: true } | { local: false; name: string; account?: string };

export interface ListenOptions {
  /** Ends it without an answer. */
  signal: AbortSignal;
  /** The person says they are done; what was heard so far is the answer. */
  done: AbortSignal;
  onPartial: (text: string) => void;
  /** Loudness from 0 to 1, for the moving bars; not every listener knows it. */
  onLevel: (level: number) => void;
  /** Called before the answer when the recogniser is not sure of it; not every listener knows. */
  onDoubt?: () => void;
}

export interface Listener {
  receiver: Receiver;
  /** Listens to one answer. An empty text means that nothing was said. */
  listen(options: ListenOptions): Promise<string>;
}

export interface Speaker {
  receiver: Receiver;
  /** Resolves when the last word was said or the signal ended it. */
  speak(text: string, signal: AbortSignal): Promise<void>;
  /** Called within a tap: some browsers only speak later if they did it once then. */
  prime?(): void;
}

/** Why a service does not answer, where the person has to know: no credit, or a refusal of what the host includes (assist/included.py). */
export const REFUSALS = ['no_credit', 'logged_out', 'daily_limit', 'unavailable'] as const;
export type Refusal = (typeof REFUSALS)[number];

/** `moved`: somebody else listens from now on, and the answer has to be given again. */
export type VoiceProblem = 'denied' | 'no_microphone' | 'no_language' | 'network' | 'failed' | 'moved' | Refusal;

/** Listening or speaking is not possible; the text is a stable code. */
export class VoiceError extends Error {
  /** `reason`: why it was `moved`. */
  constructor(readonly code: VoiceProblem, readonly reason?: VoiceProblem) {
    super(code);
  }
}

export interface Voice {
  listener: Listener;
  /** Null: the questions are only shown. */
  speaker: Speaker | null;
}

export const HERE: Receiver = { local: true };

export type Role = 'listen' | 'speak';
/** `download`: once a language pack; `setup`: a key or an address is missing; `none`: not here. */
export type State = 'ready' | 'download' | 'setup' | 'none';

interface Entry {
  label: string;
  hint: string;
}

/** What the program knows about the services it can ask (assist/speech.py). Never a key. */
export interface SpeechStatus {
  offered: boolean;
  providers: Partial<Record<string, { host: string | null; local: boolean; listens: boolean; speaks: boolean; has_key: boolean; url: string; voice: string; operator?: string }>>;
}

/** One way to listen and to speak. It describes itself; the conversation, the choice and the settings know no other thing. */
export interface Adapter {
  id: string;
  name: string;
  hint: Record<Role, string | (() => string)>;
  /** `host`: only where the host of the page includes it, and then nothing is entered. */
  needs: 'nothing' | 'key' | 'address' | 'host';
  can: {
    listen: boolean;
    speak: boolean;
    /** Words arrive while somebody speaks, and speech while it is made. */
    streaming: boolean;
    german: boolean;
    onDevice: boolean;
    /** Without a program at home: a service has to answer calls from a page. Others are not offered there. */
    browserEdition: boolean;
  };
  /** What a person enters. */
  fields?: { key?: Entry; address?: Entry; voice?: Entry & { offered?: { value: string; label: string; hint: string }[] } };
  /** Who gets sound and texts; counts for a server of one's own (its address) and for what the host includes (its operator). */
  receiver: (known?: string) => Receiver;
  /** What to know before the yes; null if nothing ever leaves the device. */
  consent: { note: string } | null;
  /** With the page that says so and the day it was read. */
  price: ({ source: string; read: string } & Record<Role, string>) | null;
  state: (status: SpeechStatus | null) => Promise<Record<Role, State>>;
  /** After `download`. */
  prepare?: () => Promise<boolean>;
  listener: (status: SpeechStatus | null) => Promise<Listener | null>;
  speaker: (status: SpeechStatus | null) => Promise<Speaker | null>;
}
