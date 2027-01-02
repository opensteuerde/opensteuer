// The assistant's own calls. A question names the case; what a model may see of it is decided by the server.
import { request as toApi } from '../transport';
import type { Block } from './blocks/types';

export type ProviderName = 'off' | 'device' | 'local' | 'openai' | 'anthropic' | 'ionos' | 'compatible' | 'included';
/** Another page may lead straight to setting up one of these (`/assistent?mit=`). */
export const LINKED: readonly ProviderName[] = ['local', 'ionos', 'openai'];

/** The model in effect and what it may see. The key itself never leaves the server. */
export interface Status {
  configured: boolean;
  /** Who chose the model: the operator of the server or somebody in the app. */
  source: 'environment' | 'user';
  editable: boolean;
  consent_editable: boolean;
  provider: ProviderName;
  model: string;
  url: string;
  host: string | null;
  region: string | null;
  has_key: boolean;
  /** Runs on this computer or in the own network: nothing leaves it. */
  local: boolean;
  case_data: boolean;
  sensitive: boolean;
  reason: string | null;
  /** The language model built into the device, whatever is chosen; null where there is none to offer. */
  device: { available: boolean; reason: string | null } | null;
  /** The model the host of the browser edition includes, whatever is chosen; `new` until somebody chose anything. */
  included?: { name: string; operator: string; new: boolean } | null;
}

export interface Source {
  kind: 'question' | 'section' | 'node' | 'form' | 'parameter' | 'refusal' | 'tip' | 'term' | 'guide' | 'law';
  id: string;
  title: string;
  citation: string | null;
  url: string | null;
  checked: boolean;
  /** The question in this case, if there is one. */
  key: string | null;
}

export interface Passage extends Source {
  body: string;
}

export interface StepLink {
  key: string;
  label: string;
}

export interface Proposal {
  key: string;
  value: string | boolean;
  question: string;
  shown: string;
}

/** What arrives while an answer is written, one JSON object per line. */
export type AnswerEvent =
  /** `short` stands above the blocks in place of the text, which the history and the voice still need. */
  | { type: 'text'; text: string; short?: string }
  | { type: 'notice'; text: string }
  | { type: 'block'; block: Block }
  | { type: 'restart' }
  | { type: 'passages'; items: Passage[] }
  | { type: 'sources'; items: Source[] }
  | ({ type: 'step' } & StepLink)
  | ({ type: 'proposal' } & Proposal)
  | { type: 'done'; origin: 'catalogue' | 'model'; turn: AnswerTurn | null };

/** An answer as it may go back into the history. The server signs it and checks the access itself. */
export interface AnswerTurn {
  content: string;
  /** What its writer saw of the case. */
  case_data: boolean;
  sensitive: boolean;
  masked: boolean;
  mark: string;
}

export interface Turn {
  role: 'user' | 'assistant';
  content: string;
  mark?: string;
}

export interface Question {
  year: number;
  assessment_id?: number;
  question_key?: string;
  node?: string;
  message: string;
  history: Turn[];
}

export interface Model {
  id: string;
  name: string;
}

export interface Draft {
  provider: ProviderName;
  url: string;
  key?: string;
}

export const MAX_MESSAGE_CHARS = 500;
const MAX_HISTORY_TURNS = 6;

export class AssistantError extends Error {
  constructor(
    readonly status: number,
    readonly code: string | null = null,
  ) {
    super(`assistant request failed with status ${status}`);
  }
}

async function request(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<Response> {
  const response = await toApi(`/assistant${path}`, {
    method,
    signal,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.ok) return response;
  const detail: unknown = await response.json().then(
    (data: { detail?: unknown }) => data.detail,
    () => null,
  );
  throw new AssistantError(response.status, typeof detail === 'string' ? detail : null);
}

const call = async <T>(path: string, method?: string, body?: unknown) => (await (await request(path, method, body)).json()) as T;

export const fetchStatus = () => call<Status>('/status');
export const choose = (body: Draft & { model: string }) => call<Status>('/settings', 'PUT', body);
export const agreeTo = (case_data: boolean, sensitive: boolean) => call<Status>('/consent', 'PUT', { case_data, sensitive });
export const fetchModels = (body: Draft) => call<{ models: Model[]; error: string | null }>('/models', 'POST', body);
export const detect = () => call<{ found: boolean; url: string; models: Model[] }>('/detect', 'POST');
export const check = () => call<{ ok: boolean; error: string | null; tools: boolean }>('/check', 'POST');

/** Asks and hands over every part of the answer as it arrives. An aborted signal ends the request to the model too. */
export async function ask(question: Question, onEvent: (event: AnswerEvent) => void, signal?: AbortSignal): Promise<void> {
  const history = question.history.slice(-MAX_HISTORY_TURNS);
  const response = await request('/stream', 'POST', { ...question, history }, signal);
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let rest = '';
  let finished = false;
  for (;;) {
    const { done, value } = await reader.read();
    rest += decoder.decode(value, { stream: !done });
    const lines = rest.split('\n');
    rest = lines.pop() ?? '';
    for (const line of lines.filter(Boolean)) {
      const event = JSON.parse(line) as AnswerEvent;
      finished ||= event.type === 'done';
      onEvent(event);
    }
    if (done) break;
  }
  if (!finished) throw new AssistantError(0);
}
