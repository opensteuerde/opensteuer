// The conversation of each case. It lives outside the components, so it stays while the pages change; a
// reload starts anew, nothing is stored.

import { useSyncExternalStore } from 'react';
import { ask, AssistantError, fetchStatus, type AnswerTurn, type Passage, type Proposal, type Question, type Source, type Status, type StepLink, type Turn } from './api';
import type { Block } from './blocks/types';
import { texts } from './texts';

export interface Exchange {
  question: string;
  /** What was on screen when it was asked. */
  about: string;
  notice: string | null;
  text: string;
  /** Shown in place of the text where there are blocks. */
  short: string | null;
  blocks: Block[];
  passages: Passage[];
  sources: Source[];
  steps: StepLink[];
  proposals: Proposal[];
  origin: 'catalogue' | 'model' | null;
  turn: AnswerTurn | null;
  /** The person ended it before it was complete. */
  stopped?: boolean;
  /** Who answered, for the label. */
  status: Status;
}

export interface Conversation {
  log: Exchange[];
  busy: boolean;
  /** Why the last question got no answer; it goes back into the field. */
  error: { text: string; question: string } | null;
  /** A question that waits until the person agrees to the recipient. */
  pending: { question: Question; status: Status } | null;
}

interface Entry {
  state: Conversation;
  /** Who may read the chat, and from which exchange on. */
  reader: { name: string; since: number } | null;
  /** Ends the answer that is being written. */
  stop: AbortController | null;
}

const EMPTY: Conversation = { log: [], busy: false, error: null, pending: null };
const entries = new Map<number | null, Entry>();
const listeners = new Set<() => void>();

const entryOf = (id: number | null): Entry => {
  let entry = entries.get(id);
  if (!entry) entries.set(id, (entry = { state: EMPTY, reader: null, stop: null }));
  return entry;
};

function change(id: number | null, part: Partial<Conversation>) {
  const entry = entryOf(id);
  entry.state = { ...entry.state, ...part };
  listeners.forEach((listener) => listener());
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export const useConversation = (id: number | null) => useSyncExternalStore(subscribe, () => entryOf(id).state);

/** The answer to a question that was just asked with `submit`, null if there is none. */
export function exchangeAfter(id: number | null, question: string): Exchange | null {
  const { log, error } = entryOf(id).state;
  const last = log.at(-1);
  return !error && last?.question === question && last.origin ? last : null;
}

export function forgetConversations() {
  entries.clear();
  listeners.forEach((listener) => listener());
}

/** A deleted case takes its chat along; its number may go to another case. */
export function forgetConversation(id: number) {
  if (entries.delete(id)) listeners.forEach((listener) => listener());
}

export const cancelPending = (id: number | null) => {
  if (entryOf(id).state.pending) change(id, { pending: null });
};

/** Ends the answer that is being written; what is there already stays. */
export const stopAnswer = (id: number | null) => entryOf(id).stop?.abort();

/** The recipient together with what it may see; anything else is a new reader. */
const readerOf = (status: Status) => [status.provider, status.host, status.local, status.model, status.case_data, status.sensitive].join('|');

const AGREED = 'opensteuer.assistant';

/** The receiver the person agreed to in this browser; another one, or one that may see more, is asked about anew. */
function agreedTo(): string | null {
  try {
    return localStorage.getItem(AGREED);
  } catch {
    return null;
  }
}

function keepAgreed(name: string) {
  try {
    localStorage.setItem(AGREED, name);
  } catch {
    // Without storage it is asked again after a reload.
  }
}

/** Before anything goes to somebody else, the person reads who gets what and agrees once. What the host includes has its own card (Included.tsx). */
const needsNotice = (status: Status) => status.configured && !status.local && status.provider !== 'included' && agreedTo() !== readerOf(status);

/** Whether the reader may see all the writer of an answer saw. The built-in help sends nothing away. */
const mayRead = (status: Status, turn: AnswerTurn) =>
  !status.configured || status.local || (turn.masked && (status.case_data || !turn.case_data) && (status.sensitive || !turn.sensitive));

/** Looks up the recipient before every message, so that a changed one never gets the old chat. */
export async function submit(id: number | null, question: Omit<Question, 'history'>) {
  const entry = entryOf(id);
  if (entry.state.busy || entry.state.pending) return;
  change(id, { busy: true, error: null });
  let status: Status;
  try {
    status = await fetchStatus();
  } catch {
    change(id, { busy: false, error: { text: texts.failed, question: question.message } });
    return;
  }
  const full = { ...question, history: [] };
  if (needsNotice(status) && entry.reader?.name !== readerOf(status)) {
    change(id, { busy: false, pending: { question: full, status } });
    return;
  }
  await send(id, full, status);
}

export async function agree(id: number | null) {
  const { pending } = entryOf(id).state;
  if (!pending) return;
  keepAgreed(readerOf(pending.status));
  change(id, { pending: null, busy: true });
  await send(id, pending.question, pending.status);
}

async function send(id: number | null, question: Question, status: Status) {
  const entry = entryOf(id);
  const name = readerOf(status);
  if (status.configured && entry.reader?.name !== name) {
    // The first reader may know the chat from the start, it came from the built-in help; a later one starts here.
    entry.reader = { name, since: entry.reader ? entry.state.log.length : 0 };
  }
  const history: Turn[] = entry.state.log.slice(entry.reader?.since ?? 0).flatMap((item) => {
    const { turn } = item;
    if (!turn || !mayRead(status, turn)) return [];
    return [{ role: 'user' as const, content: item.question }, { role: 'assistant' as const, content: turn.content, mark: turn.mark }];
  });
  const before = entry.state.log;
  let item: Exchange = {
    question: question.message, about: aboutOf(question.question_key, question.node), notice: null, text: '', short: null, blocks: [],
    passages: [], sources: [], steps: [], proposals: [], origin: null, turn: null, status,
  };
  const show = (part: Partial<Exchange>) => {
    item = { ...item, ...part };
    change(id, { log: [...before, item] });
  };
  show({});
  const stop = new AbortController();
  entry.stop = stop;
  try {
    await ask({ ...question, history }, (event) => {
      if (event.type === 'text') show({ text: item.text + event.text, short: event.short ?? item.short });
      else if (event.type === 'notice') show({ notice: event.text });
      else if (event.type === 'restart') show({ text: '', short: null });
      else if (event.type === 'block') show({ blocks: [...item.blocks.filter((b) => b.kind !== event.block.kind), event.block] });
      else if (event.type === 'passages') show({ passages: event.items });
      else if (event.type === 'sources') show({ sources: event.items });
      else if (event.type === 'step') show({ steps: [...item.steps.filter((s) => s.key !== event.key), { key: event.key, label: event.label }] });
      else if (event.type === 'proposal') {
        const { type: _, ...proposal } = event;
        show({ proposals: [...item.proposals.filter((p) => p.key !== event.key), proposal] });
      } else if (event.type === 'done') show({ origin: event.origin, turn: event.turn });
    }, stop.signal);
    change(id, { busy: false });
  } catch (failure) {
    if (stop.signal.aborted) {
      show({ stopped: true });
      change(id, { busy: false });
      return;
    }
    const text = failure instanceof AssistantError && failure.status === 429 ? texts.tooMany : texts.failed;
    change(id, { busy: false, log: before, error: { text, question: question.message } });
  }
}

export const aboutOf = (questionKey?: string, node?: string) => questionKey ?? node ?? '';
