// One question at a time: say it, listen, take the answer. It never listens while it speaks. An answer that was heard well counts at
// once; the next question begins with it, so a wrong one is noticed, and "falsch" leads back to it. Only a doubtful one is asked about. No React here; the stage (Stage.tsx) shows its state.

import { VoiceError, type Voice, type VoiceProblem } from './provider';
import { isQuestion, readDoubt, type Doubt } from './explainer';
import { phrases } from './phrases';
import { Script } from './script';
import { say } from './texts';
import type { Thought } from './thinking';
import { afterNo, afterYes, readPlace, readYesNo, type Command, type Reading } from './understand';

export type Activity = 'speaking' | 'listening' | 'thinking' | 'waiting';

export interface Offer<A> {
  answer: A;
  /** Read back in front of "Stimmt das?". */
  aloud: string;
}

/** A question as the conversation needs it. */
export interface Turn<A> {
  question: string;
  hint?: string | null;
  /** For "erklär mir das". */
  help?: string | null;
  /** Answers a question of the person; without it only the help is there. */
  explain?: (doubt: Doubt, text: string) => Promise<string>;
  /** A yes or no is asked for: it is not repeated, and "ja" to a read-back is only that. */
  yesNo?: boolean;
  /** `offered` waits for a yes: a bare number after "nein" is about that. */
  understand: (text: string, offered?: A) => Reading<A>;
  /** Reads what the fixed rules did not read completely; null leaves the sentence to them. `doubted`: badly heard. */
  think?: (text: string, reading: Reading<A>, doubted: boolean, signal: AbortSignal) => Promise<Thought<A> | null>;
  /** Heard well, and still it may be about somebody else or another year. */
  doubtful?: (text: string) => boolean;
  /** Whether this question has its answer with these; without it every answer is one to the question. */
  fulfils?: (answer: A) => boolean;
  /** Takes answers to other questions while this one stays. */
  keep?: (answer: A) => void;
  /** Goes on: this question has its answer already, or was only an invitation. */
  goOn?: () => void;
  /** Changes the answer before this question and returns it as it is read back; null if the words are no answer to it. */
  correct?: (text: string) => string | null;
  aloud: (answer: A) => string;
  /** Several values in one answer. */
  many?: (answer: A) => boolean;
  /** The rest of an answer without the part these words call wrong; null if they name none of it. */
  without?: (answer: A, words: string[]) => A | null;
  /** The way to the earlier answer these words name. */
  goTo?: (words: string[]) => (() => void) | null;
  onAnswer: (answer: A) => void;
  /** The wishes that lead away from the question. */
  onCommand: (command: 'unknown' | 'skip' | 'back' | 'type') => void;
}

export interface State<A> {
  activity: Activity;
  heard: string;
  /** What it says beside the question. */
  line: string;
  offer: Offer<A> | null;
  /** Said or shown beside the question. */
  note: string | null;
  problem: VoiceProblem | null;
  /** The credit of the service is used up; the stage shows where to add some. */
  spent: boolean;
  /** Stopped by the person. */
  paused: boolean;
}

const START = { activity: 'waiting', heard: '', line: '', offer: null, note: null, problem: null, spent: false, paused: false } as const;
/** After this many answers nobody understood it stops asking by itself. */
const PATIENCE = 3;
/** In a longer answer the value may be one of several things that were told. */
const MANY_WORDS = 16;
/** The last word fades before the microphone opens. */
const ECHO_MS = 180;

export class Conversation<A> {
  state: State<A> = START;
  private run = new AbortController();
  /** Ends only what is being said or heard now. */
  private step = new AbortController();
  private turn: Turn<A> | null = null;
  /** The recogniser was not sure of the last answer. */
  private doubted = false;
  /** What is offered is about other questions; the one asked has its answer. */
  private answered = false;

  constructor(
    private readonly voice: Voice,
    private readonly onState: (state: State<A>) => void,
    private readonly onLevel: (level: number) => void = () => undefined,
    private readonly script = new Script(),
  ) {}

  /** Asks a question; what was going on before is over. */
  ask(turn: Turn<A>, withHint: boolean, before: string | null = null): void {
    this.turn = turn;
    this.answered = false;
    void this.go([before, turn.question, withHint ? turn.hint : null].filter(Boolean).join(' '), { ...START, line: before ?? '' });
  }

  /** Says something and does not listen: the hands have their turn. */
  tell(line: string, shown = line): void {
    this.stop();
    this.run = new AbortController();
    const run = this.run.signal;
    this.show({ ...START, line: shown });
    void this.speak(line, run).then(() => !run.aborted && this.show({ activity: 'waiting' }));
  }

  /** The turn with fresh callbacks; the conversation goes on. */
  update(turn: Turn<A>): void {
    this.turn = turn;
  }

  stop(): void {
    this.run.abort();
    this.step.abort();
  }

  pause(): void {
    this.stop();
    this.show({ activity: 'waiting', paused: true });
  }

  /** The big button: be quiet and listen, take what was said, or go on. */
  tap(): void {
    if (this.state.activity === 'speaking' || this.state.activity === 'listening') this.step.abort();
    else if (this.state.activity === 'waiting') void this.go(null, { ...START, offer: this.state.offer });
  }

  repeat(): void {
    const { turn } = this;
    if (turn) void this.go([turn.question, turn.hint].filter(Boolean).join(' '), START);
  }

  confirm(): void {
    const { offer } = this.state;
    if (!offer || !this.turn) return;
    this.stop();
    this.goOnWith(this.accept(offer.answer, this.turn));
  }

  reject(): void {
    if (this.turn) this.goOnWith(this.refuse(this.turn));
  }

  private goOnWith(next: { say: string } | null) {
    if (next) void this.go(next.say, { ...START, line: next.say });
  }

  private show(change: Partial<State<A>>) {
    this.state = { ...this.state, ...change };
    this.onState(this.state);
  }

  private async speak(text: string, run: AbortSignal): Promise<void> {
    if (!this.voice.speaker || run.aborted) return;
    this.step = new AbortController();
    this.show({ activity: 'speaking' });
    try {
      // Labels carry marks for breaking a word on the screen.
      await this.voice.speaker.speak(text.replaceAll('\u00ad', ''), AbortSignal.any([run, this.step.signal]));
      if (!run.aborted) await new Promise((resolve) => setTimeout(resolve, ECHO_MS));
    } catch (error) {
      // Everything it says is on the screen as well.
      const spent = error instanceof VoiceError && error.code === 'no_credit';
      if (!run.aborted) this.show(spent ? { note: say.silentWithoutCredit, spent } : { note: say.silent });
    }
  }

  private async listen(run: AbortSignal): Promise<string> {
    this.step = new AbortController();
    this.show({ activity: 'listening', heard: '' });
    this.doubted = false;
    const heard = await this.voice.listener.listen({
      signal: run,
      done: this.step.signal,
      onPartial: (text) => !run.aborted && this.show({ heard: text }),
      onLevel: (level) => !run.aborted && this.onLevel(level),
      onDoubt: () => (this.doubted = true),
    });
    if (!run.aborted) this.show({ heard, activity: 'thinking' });
    return heard;
  }

  private async go(opening: string | null, state: State<A>): Promise<void> {
    this.stop();
    this.run = new AbortController();
    const run = this.run.signal;
    this.show(state);
    try {
      let next = opening;
      let missed = 0;
      let silent = 0;
      while (!run.aborted) {
        if (next) await this.speak(next, run);
        next = null;
        if (run.aborted) return;
        const text = await this.listen(run).catch((error: unknown) => {
          if (error instanceof VoiceError && error.code === 'moved') return error;
          throw error;
        });
        if (run.aborted) return;
        if (text instanceof VoiceError) {
          const spent = text.reason === 'no_credit';
          this.show({ note: (next = spent ? say.movedWithoutCredit : say.moved), spent });
          continue;
        }
        if (!text) {
          // Recognisers give up after a few seconds; one pause to think is normal.
          silent += 1;
          if (silent > 1) return this.show({ activity: 'waiting', note: say.nothingHeard });
          continue;
        }
        silent = 0;
        const answer = await this.reply(text);
        if (run.aborted) return;
        if (answer === null) return;
        if (answer.unclear && ++missed >= PATIENCE) return this.show({ activity: 'waiting', note: say.tooOften });
        next = answer.say;
      }
    } catch (error) {
      const problem = error instanceof VoiceError ? error.code : 'failed';
      if (!run.aborted) this.show({ activity: 'waiting', problem, spent: problem === 'no_credit' });
    }
  }

  /** What to say to a sentence; null when the question is over. */
  private async reply(text: string): Promise<{ say: string; unclear?: boolean } | null> {
    const turn = this.turn as Turn<A>;
    const { offer } = this.state;
    const place = readPlace(text);
    if (place) {
      const rest = offer && turn.many?.(offer.answer) ? turn.without?.(offer.answer, place) : null;
      if (rest) return this.propose(rest, turn);
      const way = turn.goTo?.(place);
      if (way) {
        this.stop();
        way();
        return null;
      }
      if (offer) return this.refuse(turn);
    }
    const doubt = readDoubt(text);
    if (doubt && turn.explain) return this.answerDoubt(turn, doubt, text);
    const corrected = offer || !this.script.repeated ? null : turn.correct?.(afterNo(text) ?? '');
    if (corrected) {
      const taken = this.script.taken(corrected);
      this.show({ line: taken, note: null });
      return { say: `${taken} ${turn.question}` };
    }
    const right = offer ? readYesNo(text) : null;
    if (offer && right !== null) {
      // "Ja, 20 Kilometer" to an 18 is a correction, and so is "nein, 20 Kilometer".
      const rest = right ? (turn.yesNo ? null : afterYes(text)) : afterNo(text);
      const other = rest ? turn.understand(rest, offer.answer) : null;
      if (other?.kind === 'answer' && turn.aloud(other.answer) !== offer.aloud) return this.settle(other.answer, text, turn);
      return right ? this.accept(offer.answer, turn) : this.refuse(turn);
    }
    const reading = turn.understand(text, offer?.answer);
    if (reading.kind === 'command' && reading.command === 'repeat' && offer) return { say: this.check(offer, turn) };
    if (reading.kind === 'command') return this.obey(reading.command, turn);
    if (!offer && turn.think && !isQuestion(text)) {
      const run = this.run.signal;
      const thought = await turn.think(text, reading, this.doubted, run);
      if (run.aborted) return null;
      if (thought) return this.consider(thought, turn);
    }
    if (reading.kind === 'answer') return this.settle(reading.answer, text, turn);
    // Something else than yes or no to "Stimmt das?": the value stays on screen and is asked about again.
    if (turn.explain && isQuestion(text)) return this.answerDoubt(turn, 'other', text);
    if (offer) return { say: this.check(offer, turn), unclear: true };
    // "Nein" to a question that began with the last answer means that answer.
    if (!turn.yesNo && this.script.repeated && readYesNo(text) === false) return this.obey('back', turn);
    this.show({ note: reading.say });
    return { say: reading.say, unclear: true };
  }

  /** What is sure counts at once and is named; the rest is asked about once, all together. */
  private consider({ sure, unsure }: Thought<A>, turn: Turn<A>): { say: string } | null {
    if (!sure && !unsure) {
      this.script.announce(phrases.oneByOne);
      turn.goOn?.();
      return null;
    }
    if (!unsure) return this.take(sure as A, turn);
    if (!sure) return this.propose(unsure, turn);
    this.answered = turn.fulfils?.(sure) ?? true;
    turn.keep?.(sure);
    return { say: `${this.script.taken(turn.aloud(sure))} ${this.propose(unsure, turn).say}` };
  }

  /** An answer that counts without being asked about; the next sentence begins with it. */
  private take(answer: A, turn: Turn<A>): { say: string } | null {
    if (!this.answered && turn.fulfils?.(answer) === false) {
      turn.keep?.(answer);
      const taken = this.script.taken(turn.aloud(answer));
      this.show({ offer: null, note: null, line: taken });
      return { say: `${taken} ${turn.question}` };
    }
    if (!turn.yesNo) this.script.took(turn.aloud(answer));
    turn.onAnswer(answer);
    return null;
  }

  /** An answer the person said yes to. */
  private accept(answer: A, turn: Turn<A>): { say: string } | null {
    if (!this.answered && turn.fulfils?.(answer) === false) {
      turn.keep?.(answer);
      this.show({ offer: null, note: null, line: '' });
      return { say: turn.question };
    }
    turn.onAnswer(answer);
    return null;
  }

  /** Takes an answer that was heard well, asks about any other. */
  private settle(answer: A, text: string, turn: Turn<A>): { say: string } | null {
    if (this.doubted || text.trim().split(/\s+/).length > MANY_WORDS || turn.doubtful?.(text)) return this.propose(answer, turn);
    return this.take(answer, turn);
  }

  private propose(answer: A, turn: Turn<A>): { say: string } {
    const offer = { answer, aloud: turn.aloud(answer) };
    this.show({ offer, note: null, line: '' });
    return { say: this.check(offer, turn) };
  }

  private check(offer: Offer<A>, turn: Turn<A>): string {
    return this.script.check(offer.aloud, turn.many?.(offer.answer) ?? false);
  }

  private refuse(turn: Turn<A>): { say: string } | null {
    const { offer } = this.state;
    if (this.answered) {
      turn.goOn?.();
      return null;
    }
    // It was about other questions: the one that is open was not answered yet.
    if (offer && turn.fulfils?.(offer.answer) === false) {
      this.show({ offer: null, note: null, line: '' });
      return { say: turn.question };
    }
    this.show({ offer: null, note: null, line: say.again });
    return { say: say.again };
  }

  /** Says what it knows and returns to what was open: the value that waits, or the question. */
  private async answerDoubt(turn: Turn<A>, doubt: Doubt, text: string): Promise<{ say: string }> {
    const run = this.run.signal;
    const words = await (turn.explain as NonNullable<Turn<A>['explain']>)(doubt, text).catch(() => say.noHelp);
    if (run.aborted) return { say: '' };
    const { offer } = this.state;
    this.show({ note: words });
    return { say: `${words} ${offer ? this.check(offer, turn) : `${this.script.pick('back', phrases.back)} ${turn.question}`}` };
  }

  private obey(command: Command, turn: Turn<A>): { say: string } | null {
    if (command === 'repeat') return { say: turn.question };
    if (command === 'explain') {
      const help = turn.help || turn.hint || say.noHelp;
      this.show({ note: help, offer: null });
      return { say: `${help} ${this.script.pick('back', phrases.back)} ${turn.question}` };
    }
    if (command === 'pause') this.pause();
    else {
      this.stop();
      turn.onCommand(command);
    }
    return null;
  }
}
