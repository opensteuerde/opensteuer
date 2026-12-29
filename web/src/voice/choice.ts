// Who listens and who speaks: what the person chose, kept in this browser. The device itself needs no choice and no yes.

import { HERE, VoiceError, type Adapter, type Listener, type Role, type Speaker, type SpeechStatus, type State, type Voice } from './provider';
import { ADAPTERS, DEVICE } from './providers';
import { fetchSpeech } from './server';

export interface Choice {
  /** Ids of adapters. */
  listen: string;
  speak: string;
  /** By adapter, the receiver the yes was given for; another one needs a new yes (ADR-0007). */
  agreed: Partial<Record<string, string>>;
  /** Also answers about religion, health, trade union and party. */
  sensitive: boolean;
}

const NAME = 'opensteuer.voice';
export const HOME: Choice = { listen: DEVICE.id, speak: DEVICE.id, agreed: {}, sensitive: false };

/** Null until the person chose something in this browser. */
function keptChoice(): Choice | null {
  try {
    const kept = localStorage.getItem(NAME);
    return kept ? { ...HOME, ...(JSON.parse(kept) as Partial<Choice>) } : null;
  } catch {
    return null;
  }
}

export const readChoice = (): Choice => keptChoice() ?? HOME;

export function keepChoice(choice: Choice | null): void {
  try {
    if (choice) localStorage.setItem(NAME, JSON.stringify(choice));
    else localStorage.removeItem(NAME);
  } catch {
    // Without storage it is asked again next time.
  }
}

export const adapterOf = (id: string): Adapter | undefined => ADAPTERS.find((adapter) => adapter.id === id);

export interface Ways {
  status: SpeechStatus | null;
  states: Record<string, Record<Role, State>>;
}

export async function findWays(): Promise<Ways> {
  const status = await fetchSpeech().catch(() => null);
  const states = await Promise.all(ADAPTERS.map(async (adapter) => [adapter.id, await adapter.state(status)] as const));
  return { status, states: Object.fromEntries(states) };
}

/** Id of the voice the host includes for invited people. */
export const INCLUDED = 'included';

/** The page knows a server of one's own by its address and what the host includes by its operator. */
export const receiverIn = (status: SpeechStatus | null, adapter: Adapter) => adapter.receiver(status?.providers[adapter.id]?.operator ?? status?.providers[adapter.id]?.url);

/** Whether to offer the voice of the host: it is not on, and nobody decided for something else. */
export function mayInclude(status: SpeechStatus | null): boolean {
  const known = status?.providers[INCLUDED];
  const kept = keptChoice();
  return known !== undefined && !known.listens && !known.speaks && (!kept || [kept.listen, kept.speak].includes(INCLUDED));
}

/** After the yes to `operator` for both. */
export const includeVoice = (operator: string) => keepChoice({ ...HOME, listen: INCLUDED, speak: INCLUDED, agreed: { [INCLUDED]: operator } });

/** The voice of the host was chosen, and the host does not offer it now. */
export const isGone = ({ status }: Ways) => status !== null && !status.providers[INCLUDED] && [readChoice().listen, readChoice().speak].includes(INCLUDED);

/**
 * The way to suggest: what was chosen before, else a service that has a key and a yes, else the device, else the browser.
 * A server of one's own only if the person chose it. An empty `listen` means that nobody can.
 */
export function suggestWay({ status, states }: Ways): Choice {
  const kept = keptChoice();
  const can = (id: string | undefined, role: Role) => (id && ['ready', 'download'].includes(states[id]?.[role] ?? 'none') ? id : undefined);
  // The program at home stores a service for a role only together with the yes for it.
  const keyed = (role: Role) => ADAPTERS.find((adapter) => (adapter.needs === 'key' || adapter.needs === 'host') && can(adapter.id, role));
  const others = (role: Role) => ADAPTERS.find((adapter) => adapter.needs === 'nothing' && can(adapter.id, role))?.id;
  const listen = can(kept?.listen, 'listen') ?? keyed('listen')?.id ?? others('listen') ?? '';
  // A device without a voice only shows the questions; nobody else gets them for that alone.
  const speak = can(kept?.speak, 'speak') ?? keyed('speak')?.id ?? can(DEVICE.id, 'speak') ?? can(listen, 'speak') ?? DEVICE.id;
  const agreed = { ...kept?.agreed };
  for (const adapter of [keyed('listen'), keyed('speak')]) {
    const receiver = adapter && receiverIn(status, adapter);
    if (adapter && !kept && receiver && !receiver.local) agreed[adapter.id] = receiver.name;
  }
  return { listen, speak, agreed, sensitive: kept?.sensitive ?? false };
}

export interface Ready {
  voice: Voice;
  /** Everything stays on the device or in the own network, or the person agreed to the special answers as well. */
  allAllowed: boolean;
}

/** Who may listen now, null when somebody has to choose first. */
export async function findVoice(): Promise<Ready | null> {
  const kept = keptChoice();
  const ways = kept ? null : await findWays();
  // The voice of the host is the first choice, but it needs a yes.
  if (ways && mayInclude(ways.status)) return null;
  const choice = kept ?? suggestWay(ways!);
  const chosen = { listen: adapterOf(choice.listen) ?? DEVICE, speak: adapterOf(choice.speak) ?? DEVICE };
  const status = [chosen.listen, chosen.speak].some((adapter) => adapter.needs !== 'nothing') ? await fetchSpeech().catch(() => null) : null;
  const allowed = async (adapter: Adapter, role: Role) => {
    const receiver = receiverIn(status, adapter);
    return (receiver.local || choice.agreed[adapter.id] === receiver.name) && (await adapter.state(status))[role] === 'ready';
  };
  if (!(await allowed(chosen.listen, 'listen'))) return null;
  const listener = await chosen.listen.listener(status);
  if (!listener) return null;
  const speaker = (await allowed(chosen.speak, 'speak')) ? await chosen.speak.speaker(status) : null;
  const spare = { listener: await DEVICE.listener(null), speaker: await DEVICE.speaker(null) };
  const voice: Voice = {
    listener: spare.listener && chosen.listen !== DEVICE ? withSpareListener(listener, spare.listener) : listener,
    speaker: speaker && spare.speaker && chosen.speak !== DEVICE ? withSpareSpeaker(speaker, spare.speaker) : (speaker ?? spare.speaker),
  };
  return { voice, allAllowed: choice.sensitive || (listener.receiver.local && (speaker?.receiver ?? HERE).local) };
}

/** When a service fails in the middle, the device goes on. Its refusal of the microphone holds for everybody. */
export function withSpareListener(first: Listener, spare: Listener): Listener {
  let now = first;
  return {
    receiver: first.receiver,
    async listen(options) {
      try {
        return await now.listen(options);
      } catch (error) {
        const lost = !(error instanceof VoiceError) || !['denied', 'no_microphone', 'moved'].includes(error.code);
        if (now === spare || !lost) throw error;
        now = spare;
        throw new VoiceError('moved', error instanceof VoiceError ? error.code : undefined);
      }
    },
  };
}

export function withSpareSpeaker(first: Speaker, spare: Speaker): Speaker {
  let now = first;
  return {
    receiver: first.receiver,
    prime() {
      first.prime?.();
      spare.prime?.();
    },
    async speak(text, signal) {
      try {
        await now.speak(text, signal);
      } catch (error) {
        if (now === spare) throw error;
        now = spare;
        await spare.speak(text, signal);
      }
    },
  };
}
