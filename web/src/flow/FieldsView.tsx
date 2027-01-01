import { Fragment, useEffect, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { ApiError } from '../api';
import { expectation } from '../answers';
import { useEdition } from '../edition';
import { BankCertificates } from '../bank/BankCertificates';
import { carAnswers, useCar } from '../car/api';
import { CarPanel } from '../car/CarPanel';
import { DayPicker } from '../car/DayPicker';
import { monthOf, valueOf } from '../car/days';
import { carMonths, carSays } from '../car/rules';
import { ct } from '../car/texts';
import { CryptoEntry } from '../crypto/CryptoEntry';
import { Button, Field, Fold, Icon, TextInput, TOPIC_THINGS } from '../ui';
import { useDistanceOffered, useStore } from '../hooks';
import { need } from '../conditions';
import { AnsweredLine } from './AnsweredLine';
import { ActionBar, BackLink, focusInvalid, SubmitButton } from './ActionBar';
import { CalendarHelper } from './CalendarHelper';
import { CertificateUpload } from './CertificateUpload';
import { DaysHelper, DistanceHelper, type Addresses } from './CommuteHelper';
import { Heading } from './Heading';
import { aboutLine } from './names';
import { PickLines, PickWall } from './PickWall';
import { entriesOf, lastPart, pickedFrom, sumOf, wallKey, wallOf, wallTargets, withPicks, yearly, type Picked } from './picks';
import { isTapped, NONE, QuestionField, type Draft } from './QuestionField';
import { childCount, freeId, isRequired, MAX_FIELDS, nextStep, planSteps, topicIdOf, type Case, type FieldsStep, type Step } from '../plan';
import { factChanges, sourceChanges, together, withSeen, withTopic } from '../save';
import { t } from '../texts';
import { TripsStep } from '../trips/TripsStep';
import { tt } from '../trips/texts';
import type { Changes, Entity, Question, WageCertificate } from '../types';
import { isPrinted, isWorthTelling, laterQuestions, readCorrection, valuesOf } from '../voice/area';
import { askInvitation, askName, askQuestion, askWhether, listQuestion, nameQuestion, type Telling } from '../voice/asks';
import { Hands } from '../voice/Hands';
import { useVoiceMode } from '../voice/mode';
import { phrases } from '../voice/phrases';
import { aloud, readBack } from '../voice/readback';
import { Stage } from '../voice/Stage';
import { say, v } from '../voice/texts';
import { think } from '../voice/thinking';
import { questionNamed } from '../voice/understand';
import { reminderOf } from './reminder';
import { arrange, collect, draftsOf, isBlank, mergedValues, parseDraft } from './drafts';

/** A tapped answer is seen before the next question takes its place; it also keeps a double tap from answering twice. */
const SEEN_MS = 200;

interface Props {
  case: Case;
  step: FieldsStep;
  id: number;
  /** Address of the step before. */
  back: string;
  /** The question the cursor is in, for the explanation beside the form. */
  onActive: (key: string | null) => void;
  /** Question of this step the result needs after all. */
  demanded?: string;
  /** Question the address leads to. */
  linked?: string | null;
  /** Called after saving; `to` is the step to show next, `complete` says that nothing was put off. */
  onDone: (to: Step | string, complete?: boolean) => void;
  tip?: ReactNode;
  /** The same as a sentence, for the conversation. */
  hint?: string;
}

/** The questions of a step. Business trips can also be told one by one, in a list of their own. */
export function FieldsView(props: Props) {
  const talking = useVoiceMode()?.on === true;
  const { step, case: c } = props;
  // Aloud only the yearly numbers are asked, unless there is a list of trips already.
  if (step.screen !== 'travel' || step.newSource || (talking && c.assessment.trips?.[step.unit] !== 'trips')) return <Questions {...props} />;
  return <TripsStep {...props} totals={(extra) => <Questions {...props} {...extra} />} />;
}

/** `toTrips` leads from the yearly numbers to the list of trips. */
function Questions({ case: c, step, id, back, demanded, linked, onActive, onDone, tip, hint, toTrips }: Props & { toTrips?: () => Promise<void> }) {
  const store = useStore();
  const navigate = useNavigate();
  const [removing, setRemoving] = useState(false);
  const talk = useVoiceMode();
  const talking = talk?.on === true;
  /** Answers that were told aloud on an earlier step. */
  const [early] = useState(() => {
    talk?.script.enter(id);
    return step.questions.flatMap((q) => (c.values[q.key] === undefined && talk?.script.early.has(q.key) ? [q.key] : []));
  });
  const [drafts, setDrafts] = useState(() => ({ ...draftsOf(step.questions, c.values), ...usualDrafts(), ...Object.fromEntries(early.map((key) => [key, talk?.script.early.get(key)])) }));
  const pictures = wallOf(step.screen, step.questions, step.lists);
  // Aloud the pictures are what they stand for: plain questions.
  const wall = talking ? [] : pictures;
  const wallName = wallKey(step.screen, step.unit || step.owner);
  const pickedNow = (values: Case['values']) => pickedFrom(pictures, step.questions, values, c.assessment.interview.picks?.[wallName], !talking && !c.assessment.interview.seen?.includes(step.id));
  const [picked, setPicked] = useState<Picked>(() => pickedNow(c.values));
  /** The wall comes first; who has been here sees the amounts and opens it again when something is missing. */
  const [tapping, setTapping] = useState(() => pictures.length > 0 && !c.assessment.interview.seen?.includes(step.id) && Object.keys(picked).every((p) => pictures.find((x) => x.id === p)?.usual));
  const [missingPicks, setMissingPicks] = useState<string[]>([]);
  const [childName, setChildName] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>(demanded ? { [demanded]: t.errors.demanded } : {});
  const [failure, setFailure] = useState<string | null>(null);
  const [sourceName, setSourceName] = useState('');
  /** Name of a further employer, pension or business; null while nobody asked to add one. */
  const [another, setAnother] = useState<string | null>(null);
  // Known before its page is reached, so that the block does not push the questions down later.
  const distanceOffered = useDistanceOffered();
  const employer = c.assessment.entities.find((e) => e.id === step.unit);
  const employee = employer?.taxpayer_id ?? step.newSource?.owner ?? '';
  const addressOf = (entity: string) => c.assessment.entities.find((e) => e.id === entity)?.address ?? '';
  /** Both people of a joint return usually live together. */
  const home = addressOf(employee) || (c.assessment.entities.find((e) => e.kind === 'taxpayer' && e.address)?.address ?? '');
  /** What the helpers of the commute found out; stored with the step. */
  const [addresses, setAddresses] = useState<Addresses | null>(null);
  const [workState, setWorkState] = useState<string | null>(null);
  const states = c.catalogue.questions.find((x) => x.key === 'tp.{taxpayer}.state')?.options ?? [];
  const state = workState ?? (c.values[`tp.${employee}.state`] as string | undefined) ?? '';
  const [homeDays, setHomeDays] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  // State lags behind a second tap; the ref does not.
  const saving = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  /** The question on screen when they come one by one; null once all are answered, undefined for the first open one. */
  const [at, setAt] = useState<string | null | undefined>(() => demanded ?? linked ?? (c.assessment.interview.seen?.includes(step.id) ? null : undefined));
  /** Seen before, or opened for one question: what was left out then is not asked once more. */
  const [again] = useState(() => demanded !== undefined || !!linked || !!c.assessment.interview.seen?.includes(step.id));
  /** Left without an answer on purpose. */
  const [passed, setPassed] = useState<string[]>([]);
  /** An earlier answer was opened again: afterwards the step stays. */
  const [revising, setRevising] = useState(false);
  const edition = useEdition();
  /** What was read from a certificate, as a sentence. */
  const [readOut, setReadOut] = useState<string | null>(null);
  /** Answers that were said aloud and not typed over since. */
  const spoken = useRef(new Set(early));
  /** The step begins with an open invitation, once and only if a model reads the answer. */
  const [invited, setInvited] = useState(() => talk?.script.invited.has(step.id) === true);
  /** Lists somebody said no to. */
  const [listsDone, setListsDone] = useState<string[]>([]);
  /** Every question was answered aloud; before the step is saved it asks for further entries of a list. */
  const [ending, setEnding] = useState<'strict' | 'later' | null>(null);
  const pause = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(pause.current), []);
  // Tapped and about to go on: no button may appear that is another one a moment later.
  const [tapped, setTapped] = useState<string | null>(null);
  // A new item adds questions to nothing here, but a new certificate line may appear after a save.
  useEffect(() => setDrafts((old) => ({ ...draftsOf(step.questions, c.values), ...old })), [step.questions, c.values]);

  const merged = mergedValues(step.questions, drafts, c.values);
  const targets = wallTargets(wall);
  /** What the pictures choose from the start is asked aloud, however few people need the question. */
  const usual = talking ? Object.fromEntries(step.questions.filter((q) => pictures.some((p) => p.usual && p.yes === lastPart(q.key))).map((q) => [q.key, true])) : {};
  const asked = (values: Case['values']) => arrange(step.questions.filter((q) => !targets.has(lastPart(q.key))), values, step.newSource ? MAX_FIELDS - 1 : MAX_FIELDS, { ...c.assessment.previous?.values, ...usual });
  const { open, more } = asked(merged);
  const only = open.length === 1 && more.length === 0 && step.lists.length === 0 && !step.newChild && !step.newSource && !step.addSource && !step.removable ? open[0] : undefined;
  const tapThrough = only?.type === 'yes_no';
  const single = only !== undefined;
  const unit = c.assessment.entities.find((e) => e.id === step.unit);
  const about = aboutLine(step.about, unit?.source_kind);
  // What the wage certificate says has no topic and keeps the picture of the area.
  const thing = step.screen.startsWith('company_car') ? 'car' : TOPIC_THINGS[step.questions[0]?.topic ?? ''];
  const title = only ? (only.text?.question ?? only.key) : step.title;

  // One question after the other. A printed form is copied line by line and stays whole.
  const oneByOne = !only && open.length > 0 && wall.length === 0 && !step.screen.startsWith('cert_');
  const isWaiting = (q: Question, values: Case['values'], given: typeof drafts, left: string[]) => !left.includes(q.key) && isBlank(given[q.key]) && (!again || isRequired(q, values));
  const waiting = open.filter((q) => isWaiting(q, merged, drafts, passed));
  const wrong = open.find((q) => errors[q.key]);
  const placed = open.find((q) => q.key === at);
  // Held from the start: the first letter typed must not make the question count as answered.
  if (oneByOne && at !== null && !placed) setAt(waiting[0]?.key ?? null);
  const current = !oneByOne ? undefined : (wrong ?? placed ?? (at === null ? undefined : waiting[0]));
  /** What belongs to the whole step appears with its last question. */
  const closing = !oneByOne || waiting.every((q) => q.key === current?.key) || more.some((q) => q.key === linked || errors[q.key]);
  const skipping = current !== undefined && isBlank(drafts[current.key]) && !isRequired(current, merged);

  /** Spoken is one question at a time; what is printed or picked from pictures stays with the hands. */
  const asking = current ?? only;
  const printed = isPrinted(step.screen);
  const byVoice = talking && !printed && !step.questions.some((q) => q.type === 'days');

  const anyRequired = open.some((q) => isRequired(q, merged));
  const missingAmounts = open.filter((q) => q.type === 'amount' && isRequired(q, merged) && !String(drafts[q.key] ?? '').trim()).length;
  const emptyNow = !step.newSource && !anyRequired && step.questions.every((q) => !String(drafts[q.key] ?? '') && c.values[q.key] === undefined) && step.lists.every((l) => l.count === 0);

  /** What the company car brings is said before the next step begins. */
  const car = carSays(step, merged);
  const benefit = useCar(id, step.unit, carAnswers(step.unit, merged, c.values), car === 'result');

  const gaps = !step.newChild && !tapThrough && open.some((q) => isRequired(q, merged) && !String(drafts[q.key] ?? '').trim());

  /** The step the button leads to, computed with what is in the form. */
  const aheadWith = (values: Case['values']) => {
    const interview = interviewAfter(true);
    const next: Case = { ...c, values: { ...values, ...(homeDays ? homeOffice() : {}) }, assessment: { ...c.assessment, interview } };
    const steps = planSteps(next);
    return nextStep(next, steps, step.id);
  };
  const ahead = aheadWith(merged);

  /** The state of the pages after this step; days at home choose their tile. */
  function interviewAfter(seen: boolean) {
    const known = wall.length > 0 ? withPicks(c.assessment.interview, wallName, picked) : c.assessment.interview;
    const interview = seen ? withSeen(known, step.id) : known;
    return homeDays ? withTopic(interview, employee, 'home_office') : interview;
  }

  /** The days at home from the helper; none only replaces an earlier answer. */
  function homeOffice(): Record<string, string> {
    const key = `src.${step.unit}.home_office_days`;
    return homeDays || (homeDays === 0 && c.values[key] !== undefined) ? { [key]: String(homeDays) } : {};
  }

  /** A route of its own may start or end elsewhere, so only the main way changes the addresses of the case. */
  function addressChanges(): Changes {
    if (!addresses || step.screen !== 'commute') return {};
    return { addresses: { [employee]: addresses.home.trim() || null, [step.unit]: addresses.work.trim() || null } };
  }

  function change(key: string, value: Draft) {
    spoken.current.delete(key);
    setDrafts((d) => ({ ...d, [key]: value }));
    setErrors(({ [key]: _, ...rest }) => rest);
    setFailure(null);
  }

  /** What nearly everybody may claim is chosen from the start, visible and one tap away from gone. */
  function usualDrafts(): Record<string, Draft> {
    // Aloud everything is asked, so nothing is chosen unseen.
    if (talking || c.assessment.interview.seen?.includes(step.id)) return {};
    const usual = wallOf(step.screen, step.questions, step.lists).flatMap((p) => (p.usual && p.yes ? [p.yes] : []));
    return Object.fromEntries(step.questions.filter((q) => usual.includes(lastPart(q.key)) && c.values[q.key] === undefined).map((q) => [q.key, true]));
  }

  /** The wall fills the same answers as the plain fields would. */
  function pick(next: Picked) {
    const filled: Record<string, Draft> = {};
    for (const p of wall) {
      const key = (suffix: string) => step.questions.find((q) => lastPart(q.key) === suffix)?.key as string;
      if (p.to) filled[key(p.to)] = sumOf(wall, next, p.to);
      // Not chosen is no answer at all: most people never have to say no.
      if (p.yes) filled[key(p.yes)] = next[p.id] ? true : undefined;
      if (!next[p.id]) for (const suffix of p.fields ?? []) if (step.questions.some((q) => lastPart(q.key) === suffix)) filled[key(suffix)] = '';
    }
    setPicked(next);
    setMissingPicks([]);
    setDrafts((d) => ({ ...d, ...filled }));
    setErrors({});
    setFailure(null);
  }

  /** Chosen, but without the amount that makes it count. */
  function openPicks(): string[] {
    return wall.flatMap((p) => (p.to ? entriesOf(wall, picked, p.to).filter(([id, entry]) => id === p.id && yearly(entry) === null).map(([id]) => id) : []));
  }

  /** The child or source this step is about, if it does not exist yet. */
  function created(): Changes {
    const links = c.assessment.entities.filter((e) => e.kind === 'taxpayer').map((p) => ({ taxpayer_id: p.id, relation: 'own' }));
    return together(
      step.newChild ? { add: [{ kind: 'child', id: step.newChild, label: childName.trim(), links }] } : {},
      step.newSource ? sourceChanges(c, step.newSource, sourceName) : {},
    );
  }

  /** Sends the changes. A failure is shown and the step stays; else the buttons wait for the next step. */
  async function send(changes: Changes): Promise<boolean> {
    if (saving.current) return false;
    saving.current = true;
    setBusy(true);
    setFailure(null);
    try {
      await store(id, changes);
      return true;
    } catch (e) {
      const bad = e instanceof ApiError && e.status === 422 && open[0] ? expectation(open[0]) : null;
      setFailure(e instanceof ApiError && e.status === 409 ? t.errors.conflict : (bad ?? t.saveFailed));
      saving.current = false;
      setBusy(false);
      return false;
    }
  }

  /** Saves the form, together with what the pressed button adds; returns false when something has to be corrected first. */
  async function save(mode: 'strict' | 'later' | 'zero', given = drafts, seen = true, extra: Changes = {}): Promise<boolean> {
    const collected = collect(step.questions, given, c.values, mode);
    if (step.newChild && !childName.trim()) collected.errors.childName = t.errors.nameRequired;
    // Who skips the step for later may also leave the name open; nothing is made up for it.
    if (step.newSource && mode !== 'later' && !sourceName.trim()) collected.errors.sourceName = t.errors.sourceName[step.newSource.kind] as string;
    setErrors(collected.errors);
    const unfinished = mode === 'strict' ? openPicks() : [];
    setMissingPicks(unfinished);
    if (Object.keys(collected.errors).length > 0 || unfinished.length > 0) {
      focusInvalid(form.current);
      return false;
    }
    // Going on without an entry is the answer "none"; without other questions it is the only one on the step.
    const none = mode === 'strict' ? step.lists.filter((l) => c.values[l.countKey] === undefined && (l.open || step.questions.length === 0)) : [];
    const facts = factChanges(c, { ...collected.changes, ...Object.fromEntries(none.map((l) => [l.countKey, '0'])), ...homeOffice() });
    return send(together(created(), facts, { spoken: [...spoken.current] }, addressChanges(), seen || homeDays || wall.length > 0 ? { interview: interviewAfter(seen) } : {}, extra));
  }

  async function advance(mode: 'strict' | 'later' | 'zero', given = drafts) {
    if (byVoice && mode !== 'zero' && ending === null && !again && (step.lists.length > 0 || step.removable?.count === Number(step.id.split(':')[3]))) return setEnding(mode);
    await finish(mode, given);
  }

  async function finish(mode: 'strict' | 'later' | 'zero', given = drafts) {
    if (!(await save(mode, given))) return;
    for (const key of early) talk?.script.early.delete(key);
    onDone(aheadWith(mergedValues(step.questions, given, c.values)), mode === 'strict');
  }

  /** From one question to the next; after the last one the step is saved. */
  function goOn(question: Question, given = drafts, left = false) {
    setTapped(null);
    const parsed = parseDraft(question, given[question.key]);
    if ('error' in parsed) return refuse(question, parsed.error);
    const values = mergedValues(step.questions, given, c.values);
    const blank = parsed.value === null;
    if (blank && !left && isRequired(question, values)) return refuse(question, t.errors.required);
    const skipped = blank ? [...passed, question.key] : passed.filter((k) => k !== question.key);
    setPassed(skipped);
    const now = asked(values).open;
    const rest = now.filter((q) => q.key !== question.key && isWaiting(q, values, given, skipped));
    const place = now.findIndex((q) => q.key === question.key);
    const next = rest.find((q) => now.indexOf(q) > place) ?? rest[0];
    if (next || revising || carSays(step, values)) {
      setAt(next?.key ?? null);
      if (!next) setRevising(false);
      return;
    }
    // Stays on screen while it is saved.
    setAt(question.key);
    void advance(now.some((q) => isRequired(q, values) && isBlank(given[q.key])) ? 'later' : 'strict', given);
  }

  function refuse(question: Question, message: string) {
    setErrors({ [question.key]: message });
    focusInvalid(form.current);
  }

  // The pictures show what was said meanwhile.
  const wasTalking = useRef(talking);
  useEffect(() => {
    if (wasTalking.current && !talking && pictures.length > 0) {
      setPicked(pickedNow(merged));
      setTapping(false);
    }
    wasTalking.current = talking;
  });

  // Everything here was told before: it was named then, and there is nothing left to ask.
  const [allTold] = useState(() => talking && !again && open.length > 0 && open.every((q) => early.includes(q.key)));
  const passing = useRef(false);
  useEffect(() => {
    if (!allTold || passing.current) return;
    passing.current = true;
    void advance('strict');
  });

  // The next question gets the cursor, on a touch screen without calling up the keyboard.
  const before = useRef(current?.key);
  useEffect(() => {
    if (before.current === current?.key) return;
    before.current = current?.key;
    if (!current) return;
    onActive(current.key);
    const row = form.current?.querySelector<HTMLElement>('.row--large');
    if (!row) return;
    row.tabIndex = -1;
    const touch = typeof window.matchMedia !== 'function' || window.matchMedia('(pointer: coarse)').matches;
    ((touch ? null : row.querySelector<HTMLElement>('[data-autofocus]')) ?? row).focus({ preventScroll: true });
    row.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }, [current, onActive]);

  /** Stores what was read from the certificate and goes on to what is not printed on it. */
  async function takeOver(found: WageCertificate, name: string | undefined): Promise<boolean> {
    const facts = Object.fromEntries(found.values.map((v) => [`src.${step.unit}.${v.suffix}`, v.value]));
    const values = { ...c.values, ...facts };
    const done = found.unread.length === 0 && found.unseen.length === 0 && step.questions.every((q) => !isRequired(q, values) || values[q.key] !== undefined);
    const source = step.newSource && name ? sourceChanges(c, step.newSource, name) : {};
    const printed = { ...(found.employer_address && { [step.unit]: found.employer_address }), ...(found.employee_address && { [employee]: found.employee_address }) };
    const printedValues = Object.fromEntries(Object.entries(facts).filter((fact): fact is [string, string] => typeof fact[1] === 'string'));
    const known = { ...c.assessment.interview, read: { ...c.assessment.interview.read, ...printedValues } };
    if (!(await send(together(source, { facts, addresses: printed }, { interview: done ? withSeen(known, step.id) : known })))) return false;
    if (done) {
      onDone(step.id.replace('cert_a', 'cert_b'));
    } else {
      setDrafts(draftsOf(step.questions, values));
      saving.current = false;
      setBusy(false);
    }
    return true;
  }

  /** Stores the counts from the calendar, also those other steps ask for, and shows them here. */
  async function takeCalendar(found: Record<string, boolean | string>): Promise<boolean> {
    // Trips that stand in the list one by one are not counted a second time.
    const counts = Object.fromEntries(Object.entries(found).filter(([name]) => !listed || !/^(business_travel$|travel_)/.test(name)));
    const facts = Object.fromEntries(Object.entries(counts).map(([name, value]) => [`src.${step.unit}.${name}`, value]));
    const answered = (name: string) => counts[name] !== undefined && counts[name] !== '0';
    const chosen = [...(answered('commuting_days') ? ['commute'] : []), ...(answered('home_office_days') ? ['home_office'] : []), ...(answered('business_travel') ? ['travel'] : [])];
    const interview = chosen.reduce((state, topic) => withTopic(state, employee, topicIdOf(c.catalogue.topics, { topic }, employer) ?? topic), c.assessment.interview);
    if (!(await send(together(factChanges(c, facts), { interview })))) return false;
    const values = { ...c.values, ...facts };
    setDrafts((old) => ({ ...old, ...draftsOf(step.questions.filter((q) => facts[q.key] !== undefined), values) }));
    setHomeDays(null);
    saving.current = false;
    setBusy(false);
    return true;
  }

  /** Stores the form as it is, so that a certificate of a bank adds to what was typed in. */
  async function keepTyped(): Promise<boolean> {
    if (!(await save('later', drafts, false))) return false;
    saving.current = false;
    setBusy(false);
    return true;
  }

  /** What was typed in is stored first: it comes back if the person changes their mind. */
  async function switchToTrips(leave: () => Promise<void>) {
    if (await keepTyped()) await leave();
  }

  async function showCarProof() {
    if (await keepTyped()) void navigate(`/fall/${id}/firmenwagen/${step.unit}`);
  }

  const listed = c.assessment.trips?.[step.unit] === 'trips';
  const calendar = (
    <CalendarHelper
      year={c.assessment.year}
      states={states}
      state={state}
      home={addresses?.home ?? home}
      work={addresses?.work ?? addressOf(step.unit)}
      business={employer?.source_kind !== 'employment'}
      distanceOffered={distanceOffered}
      disabled={busy}
      listed={listed}
      known={(name) => c.values[`src.${step.unit}.${name}`] !== undefined}
      onAccept={takeCalendar}
    />
  );
  /** Marks the days at the office instead of counting them; only in months with the car. */
  const carCalendar = (key: string) => (
    <CalendarHelper
      {...calendar.props}
      offer={ct.days.calendar}
      onDates={async (dates) => {
        const months = carMonths(step.unit, merged);
        change(key, valueOf(dates.filter((day) => months.includes(monthOf(day)))) || NONE);
        return true;
      }}
    />
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    // Only what needs an amount or a question leads to the second half of the step.
    if (tapping && (gaps || Object.keys(picked).some((p) => !wall.find((x) => x.id === p)?.yes))) {
      setTapping(false);
      window.scrollTo({ top: 0 });
      return;
    }
    if (current) return goOn(current);
    void advance(oneByOne && gaps ? 'later' : 'strict');
  }

  async function addAnother() {
    const add = step.addSource;
    if (!add || !another?.trim()) {
      setErrors((e) => ({ ...e, another: add ? (t.errors.sourceName[add.kind] as string) : '' }));
      return focusInvalid(form.current);
    }
    // The source of this very step may be new as well.
    const own: Entity[] = step.newSource ? [{ id: step.newSource.id, kind: 'source', label: sourceName, taxpayer_id: step.newSource.owner, source_kind: step.newSource.kind }] : [];
    const known: Case = { ...c, assessment: { ...c.assessment, entities: [...c.assessment.entities, ...own] } };
    const source = { id: freeId('s', known.assessment.entities), owner: add.owner, kind: add.kind };
    if (!(await save('later', drafts, true, sourceChanges(known, source, another)))) return;
    const entity = { id: source.id, kind: 'source' as const, taxpayer_id: add.owner, source_kind: add.kind, label: another.trim() };
    const next: Case = { ...known, assessment: { ...known.assessment, entities: [...known.assessment.entities, entity] } };
    onDone(planSteps(next).find((s) => s.kind === 'fields' && s.unit === source.id) ?? 'open');
  }

  const enterAdds = (e: KeyboardEvent) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    void addAnother();
  };

  async function addItem(countKey: string, screen: string, count: number, seen = false) {
    if (await save('later', drafts, seen, { facts: { [countKey]: String(count + 1) } })) onDone(`f:${screen}:${step.id.split(':')[2]}:${count + 1}`);
  }

  async function removeEntity() {
    const entity = step.removeEntity;
    if (!entity) return;
    const { interview } = c.assessment;
    const without = { ...interview, children: Math.max(0, childCount(c.assessment) - 1), seen: interview.seen?.filter((s) => !s.endsWith(`:${entity.id}`)) };
    if (await send({ remove: [entity.id], ...(entity.kind === 'child' ? { interview: without } : {}) })) onDone('open');
  }

  async function removeItem() {
    const item = step.removable;
    if (!item) return;
    const gone = Object.fromEntries(item.keys.map((k) => [k, null]));
    if (await send(factChanges(c, { ...gone, [item.countKey]: item.count > 1 ? String(item.count - 1) : null }))) {
      onDone(item.count > 1 ? `f:${step.screen}:${step.id.split(':')[2]}:${item.count - 1}` : 'back');
    }
  }

  const nameField = (fieldId: string, label: string, value: string, error: string | undefined, change: (v: string) => void, extra?: { onKeyDown: (e: KeyboardEvent) => void }) => (
    <div className="row" data-field={fieldId}>
      <Field htmlFor={fieldId} label={label} error={error}>
        <TextInput
          id={fieldId}
          autoComplete="off"
          data-autofocus=""
          value={value}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${fieldId}-err` : undefined}
          onChange={(e) => change(e.target.value)}
          {...extra}
        />
      </Field>
    </div>
  );

  const field = (q: (typeof open)[number]) => (
    <QuestionField
      key={q.key}
      question={q}
      single={single}
      large={oneByOne && q === current}
      value={drafts[q.key]}
      error={errors[q.key]}
      disabled={busy}
      optional={anyRequired && !isRequired(q, merged)}
      // Nothing is taken for zero without being said, but saying it takes one tap, where the gap is.
      reminder={errors[q.key] && q.type === 'amount' && isBlank(drafts[q.key]) && step.screen.startsWith('cert_') ? { text: t.step.emptyBox, draft: '0', action: t.step.emptyBoxAction } : reminderOf(c.assessment, q)}
      control={
        q.type === 'days' ? (
          <DayPicker
            year={c.assessment.year}
            months={carMonths(step.unit, merged)}
            holidays={benefit.view?.holidays ?? []}
            value={typeof drafts[q.key] === 'string' ? (drafts[q.key] as string) : ''}
            disabled={busy || !benefit.view}
            onChange={(value) => change(q.key, value)}
          />
        ) : undefined
      }
      onChange={(value) => {
        change(q.key, value);
        const given = { ...drafts, [q.key]: value };
        // One yes or no and nothing else: the tap is the answer, unless it leads to further questions here.
        if (tapThrough && typeof value === 'boolean') {
          if (asked(mergedValues(step.questions, given, c.values)).open.length === 1) void advance('strict', given);
        } else if (q === only && value === NONE) {
          void advance('strict', given);
        } else if (q === current && value !== undefined && (isTapped(q) || value === NONE)) {
          setTapped(q.key);
          clearTimeout(pause.current);
          pause.current = setTimeout(() => goOn(q, given), SEEN_MS);
        }
      }}
    />
  );

  if (talk && byVoice) {
    const stage = { about, group: step.group, thing, busy, name: step.short, tip: hint };
    const leave = (command: string) => {
      if (command === 'type') talk.stop();
      else if (command === 'back') navigate(back);
    };
    /** Back to an earlier answer, here or on another step. */
    const goTo = (words: string[]) => {
      const here = questionNamed(words, open.filter((q) => !isBlank(drafts[q.key])));
      if (here) return () => reopen(here);
      const all = planSteps(c).flatMap((s) => (s.kind === 'fields' ? s.questions : [])).filter((q) => c.values[q.key] !== undefined);
      const there = questionNamed(words, all);
      return there ? () => void navigate(`/fall/${id}/los?frage=${encodeURIComponent(there.key)}`) : null;
    };
    const reopen = (q: Question) => {
      setRevising(waiting.length === 0);
      setEnding(null);
      setAt(q.key);
    };
    const naming = (key: 'child-name' | 'source-name', kind: string, label: string, onAnswer: (name: string) => void, needed: string) => {
      const onCommand = (wish: string) => (wish === 'skip' || wish === 'unknown' ? setFailure(needed) : leave(wish));
      // First names are short; what a company is called nobody spells.
      const typed = key === 'source-name' || !talk.hears;
      const ask = askName(nameQuestion(key, v.names[kind] as string), label, '', { typed, speaks: talk.speaks }, { onAnswer, onCommand, goTo });
      return <Stage ask={ask} {...stage} failure={failure} />;
    };
    if (step.newChild && !childName) return naming('child-name', 'child', t.step.childName, setChildName, t.errors.nameRequired);
    if (step.newSource && !sourceName) {
      const { kind } = step.newSource;
      return naming('source-name', kind, t.group.sourceName[kind] as string, setSourceName, t.errors.sourceName[kind] as string);
    }
    const list = again || (asking && !ending) ? undefined : step.lists.find((l) => !listsDone.includes(l.countKey));
    // The entry on this step may not be the only one.
    const entry = ending && !step.lists.length ? step.removable : undefined;
    if (list || entry) {
      const { countKey, count } = (list ?? entry) as { countKey: string; count: number };
      const screen = list?.screen ?? step.screen;
      const onAnswer = (yes: boolean) => {
        if (yes) return void addItem(countKey, screen, count, !list);
        // The last one stays on screen while the step is saved.
        if (listsDone.length + 1 < step.lists.length) setListsDone([...listsDone, countKey]);
        else void finish(ending ?? 'strict');
      };
      const onCommand = (wish: string) => (wish === 'skip' || wish === 'unknown' ? onAnswer(false) : leave(wish));
      return <Stage ask={askWhether(countKey, listQuestion(screen, count), { onAnswer, onCommand, goTo })} {...stage} failure={failure} />;
    }
    if (allTold && !failure) return <Heading title={title} about={about} group={step.group} thing={thing} />;
    // The model may read what the person agreed to; what the service that listens must not hear is not offered.
    const missing = open.filter((q) => (q === asking || isBlank(drafts[q.key])) && talk.mayAsk(q));
    const area = talk.thinks ? laterQuestions(c, planSteps(c), step, talk.script.early, talk.mayAsk) : [];
    const telling = (question: Question | null): Telling | undefined =>
      talk.thinks ? { area, think: (text, reading, doubted, signal) => think({ id, question, screen: missing, area }, text, reading, doubted, signal) } : undefined;
    /** Takes what was said: here into the form, for a later step it waits until its turn. */
    const take = (answer: typeof drafts) => {
      const here = Object.fromEntries(Object.entries(answer).filter(([key]) => step.questions.some((q) => q.key === key)));
      for (const [key, draft] of Object.entries(answer)) {
        if (key in here) spoken.current.add(key);
        else talk.script.early.set(key, draft);
      }
      talk.script.recent = [...step.questions, ...area].filter((q) => q.key in answer);
      const given = { ...drafts, ...here };
      setDrafts((old) => ({ ...old, ...here }));
      return given;
    };
    /** Changes an answer given before, here, on a later step or on the one that was just stored. */
    const amend = (answer: typeof drafts) => {
      const stored = talk.script.recent.filter((q) => q.key in answer && !talk.script.early.has(q.key) && !step.questions.some((x) => x.key === q.key));
      const { recent } = talk.script;
      take(Object.fromEntries(Object.entries(answer).filter(([key]) => !stored.some((q) => q.key === key))));
      talk.script.recent = recent;
      if (stored.length === 0) return;
      const changes = together(factChanges(c, valuesOf(stored, answer)), { spoken: stored.map((q) => q.key) });
      store(id, changes).catch(() => setFailure(t.saveFailed));
    };
    const invitation = telling(null);
    // What is stored decides, or the invitation would end as soon as half of it is understood.
    const untold = open.filter((q) => c.values[q.key] === undefined && !early.includes(q.key) && talk.mayAsk(q));
    if (asking && !invited && invitation && !again && oneByOne && !ending && isWorthTelling(untold)) {
      const begin = (given: typeof drafts) => {
        talk.script.invited.add(step.id);
        const values = mergedValues(step.questions, given, c.values);
        const next = asked(values).open.find((q) => isWaiting(q, values, given, passed));
        // The last question stays closed while the step is saved.
        if (!next) return void advance('strict', given);
        setAt(next.key);
        setInvited(true);
      };
      const wishes = {
        onAnswer: (answer: typeof drafts) => begin(take(answer)),
        keep: (answer: typeof drafts) => void take(answer),
        goOn: () => begin(drafts),
        onCommand: (wish: string) => (wish === 'skip' || wish === 'unknown' ? begin(drafts) : leave(wish)),
      };
      return <Stage ask={askInvitation(step, untold, wishes, invitation)} {...stage} failure={failure} />;
    }
    if (asking) {
      const answered = (given: typeof drafts, left = false) => {
        setErrors({});
        if (only) void advance(left ? 'later' : 'strict', given);
        else goOn(asking, given, left);
      };
      const wishes = {
        goTo,
        onAnswer(answer: typeof drafts) {
          answered(take(answer));
        },
        keep: (answer: typeof drafts) => void take(answer),
        goOn: () => answered(drafts),
        correct(text: string) {
          const answer = readCorrection(talk.script.recent, asking, text, c.assessment.year);
          if (!answer) return null;
          amend(answer);
          return Object.entries(answer).map(([key, draft]) => aloud(readBack(talk.script.recent.find((q) => q.key === key) as Question, draft))).join(' und ');
        },
        onCommand(wish: string) {
          if (wish === 'skip' || wish === 'unknown') return answered(drafts, true);
          const before = wish === 'back' ? open[open.indexOf(asking) - 1] : undefined;
          if (before) reopen(before);
          else leave(wish);
        },
      };
      const typed = (draft: Draft) => {
        change(asking.key, draft);
        answered({ ...drafts, [asking.key]: draft });
      };
      return (
        <Stage ask={askQuestion(asking, open, drafts, c.assessment.year, wishes, talk.mayAsk(asking) ? undefined : typed, telling(asking))} {...stage} failure={errors[asking.key] ?? failure}>
          {step.screen === 'private_sales' && <p className="muted">{v.cryptoByHand}</p>}
          {closing && more.length > 0 && <p className="muted">{v.rare(more.map((q) => q.text?.label ?? q.key).join(', '))}</p>}
        </Stage>
      );
    }
    const onAnswer = (yes: boolean) => {
      const first = open[0];
      if (yes) return void advance(gaps ? 'later' : 'strict');
      if (!first) return talk.stop();
      reopen(first);
    };
    const onCommand = (wish: string) => (wish === 'skip' || wish === 'unknown' ? onAnswer(true) : leave(wish));
    return <Stage ask={askWhether('all-there', say.allThere, { onAnswer, onCommand, goTo })} {...stage} failure={failure} />;
  }

  return (
    <form ref={form} className="step" onSubmit={submit} noValidate onFocus={(e) => onActive((e.target as HTMLElement).closest<HTMLElement>('[data-field]')?.dataset.field ?? null)}>
      <Heading title={title} about={about} intro={wall.length === 0 ? step.intro : tapping ? t.picks.intros[step.screen] : t.picks.amounts} group={step.group} thing={thing} tip={tip} />
      <Hands text={readOut ?? (printed ? (open.filter((q) => !isBlank(drafts[q.key])).length * 2 > open.length ? phrases.filled : (edition && !edition.photos) || step.screen === 'capital' ? phrases.photoOnly : phrases.photo) : phrases.byHand)} />
      {step.screen === 'cert_a' && <CertificateUpload year={c.assessment.year} name={step.newSource ? sourceName : undefined} disabled={busy} questions={step.questions} known={{ home: home !== '', work: addressOf(step.unit) !== '' }} onAccept={takeOver} large={talk?.on} onRead={setReadOut} />}
      {tapping && (
        <PickWall
          picks={wall}
          picked={picked}
          disabled={busy}
          onChange={pick}
          onOpen={(screen) => {
            const list = step.lists.find((l) => l.screen === screen);
            if (list) void addItem(list.countKey, list.screen, list.count);
          }}
        />
      )}
      {wall.length > 0 && !tapping && Object.keys(picked).length > 0 && (
        <PickLines
          picks={wall}
          picked={picked}
          year={c.assessment.year}
          before={c.assessment.previous?.year}
          household={c.assessment.entities.filter((e) => e.kind === 'taxpayer' || e.kind === 'child').length}
          questions={step.questions}
          missing={missingPicks}
          disabled={busy}
          onChange={pick}
          field={(suffix) => {
            const q = step.questions.find((x) => lastPart(x.key) === suffix);
            return q && need(q, merged) !== 'hidden' ? field(q) : null;
          }}
        />
      )}
      {wall.length > 0 && !tapping && (
        <div className="side-actions">
          <Button disabled={busy} onClick={() => setTapping(true)}>
            <Icon name="plus" />
            {t.picks.more}
          </Button>
        </div>
      )}
      {step.screen === 'capital' && (
        <BankCertificates
          case={c}
          id={id}
          person={step.owner}
          disabled={busy}
          before={keepTyped}
          onFacts={(facts) => setDrafts(draftsOf(step.questions, Object.fromEntries(facts.flatMap((f) => (f.current ? [[f.key, f.current.value]] : [])))))}
        />
      )}
      {step.screen === 'private_sales' && <CryptoEntry id={id} person={step.owner} />}
      {!tapping && (wall.length === 0 || open.length > 0) && <div className={`ledger${oneByOne ? ' ledger--talk' : ''}${step.screen.startsWith('cert_') ? ' ledger--numbered' : ''}`}>
        {step.newChild &&
          nameField('child-name', t.step.childName, childName, errors.childName, (v) => {
            setChildName(v);
            setErrors(({ childName: _, ...rest }) => rest);
          })}
        {step.newSource &&
          nameField('source-name', t.group.sourceName[step.newSource.kind] as string, sourceName, errors.sourceName, (v) => {
            setSourceName(v);
            setErrors(({ sourceName: _, ...rest }) => rest);
          })}
        {open.map((q) => oneByOne && q !== current ? (
          (!waiting.includes(q) || at === null) && (
            <AnsweredLine
              key={q.key}
              question={q}
              draft={drafts[q.key]}
              disabled={busy}
              onOpen={() => {
                clearTimeout(pause.current);
                setTapped(null);
                setErrors({});
                setRevising(waiting.length === 0);
                setAt(q.key);
              }}
            />
          )
        ) : (
          <Fragment key={q.key}>
            {field(q)}
            {distanceOffered && /\.(commuting|route_\d+)_km$/.test(q.key) && (
              <DistanceHelper
                home={addresses?.home ?? home}
                work={addresses?.work ?? addressOf(step.unit)}
                disabled={busy}
                onAddresses={setAddresses}
                onFound={(km, state) => {
                  change(q.key, String(km));
                  setWorkState(state);
                }}
              />
            )}
            {q.key.endsWith('.commuting_days') && (
              <DaysHelper
                year={c.assessment.year}
                states={states}
                state={state}
                disabled={busy}
                onAccept={(found) => {
                  change(q.key, String(found.commuting_days));
                  setHomeDays(found.home_office_days);
                }}
              />
            )}
            {q.key.endsWith('.commuting_days') && employer && calendar}
            {q.type === 'days' && carCalendar(q.key)}
          </Fragment>
        ))}
        {step.screen === 'travel' && employer && calendar}
      </div>}
      {car && closing && (
        <CarPanel
          says={car}
          {...benefit}
          waits={open.some((q) => q.type === 'days' && isBlank(drafts[q.key]))}
          disabled={busy}
          onProof={() => void showCarProof()}
        />
      )}
      {closing && step.lists.filter((list) => wall.length === 0 || list.count > 0).map((list) => (
        <div className="item-list" key={list.countKey}>
          {(list.count > 0 || step.questions.length === 0) && <span>{t.step.itemCount(list.count)}</span>}
          <Button disabled={busy} onClick={() => void addItem(list.countKey, list.screen, list.count)}>
            <Icon name="plus" />
            {t.step.addItem[list.screen]}
          </Button>
        </div>
      ))}
      {!tapping && closing && more.length > 0 && (
        <Fold
          className="more"
          open={more.some((q) => c.values[q.key] !== undefined) || undefined}
          label={t.step.more}
          hint={more.map((q) => q.text?.label ?? q.key).join(', ')}
        >
          <div className="ledger">{more.map(field)}</div>
        </Fold>
      )}
      {toTrips && (
        <div className="side-actions">
          <Button variant="link" disabled={busy} onClick={() => void switchToTrips(toTrips)}>
            {tt.way.toTrips}
          </Button>
        </div>
      )}
      {closing && <div className="side-actions">
        {step.addSource &&
          (another === null ? (
            <Button variant="quiet" disabled={busy} onClick={() => setAnother('')}>
              <Icon name="plus" />
              {t.group.addSource[step.addSource.kind]}
            </Button>
          ) : (
            <div className="another">
              {nameField(
                'another-name',
                t.group.sourceName[step.addSource.kind] as string,
                another,
                errors.another,
                (v) => {
                  setAnother(v);
                  setErrors(({ another: _, ...rest }) => rest);
                },
                { onKeyDown: enterAdds },
              )}
              <Button disabled={busy} onClick={() => void addAnother()}>
                {t.group.addAndContinue}
              </Button>
            </div>
          ))}
        {step.removable && (
          <Button variant="link" disabled={busy} onClick={() => void removeItem()}>
            {t.step.remove}
          </Button>
        )}
        {step.removeEntity &&
          (removing ? (
            <span className="confirm-line">
              {t.group.removeConfirm(step.about ?? '')}
              <Button disabled={busy} onClick={() => void removeEntity()}>
                {t.group.removeYes}
              </Button>
              <Button variant="quiet" onClick={() => setRemoving(false)}>
                {t.group.cancel}
              </Button>
            </span>
          ) : (
            <Button variant="quiet" disabled={busy} onClick={() => setRemoving(true)}>
              <Icon name="remove" />
              {t.group.removeEntity[step.removeEntity.kind]}
            </Button>
          ))}
        {/* Only a printed form has empty boxes that mean zero. */}
        {missingAmounts > 0 && step.screen.startsWith('cert_') && (
          <Button disabled={busy} onClick={() => void advance('zero')}>
            {t.step.zeroRest(missingAmounts)}
          </Button>
        )}
      </div>}
      <ActionBar>
        {failure && (
          <p role="alert" className="ui-field-error">
            {failure}
          </p>
        )}
        <div className="action-row">
          <BackLink to={back} />
          {current ? (
            isRequired(current, merged) && isBlank(drafts[current.key]) && (
              <Button variant="quiet" disabled={busy} onClick={() => goOn(current, drafts, true)}>
                {t.step.later}
              </Button>
            )
          ) : gaps || (tapThrough && only && isRequired(only, merged)) ? (
            <Button variant="quiet" disabled={busy} onClick={() => void advance('later')}>
              {t.step.later}
            </Button>
          ) : (
            tapThrough && (
              <Button className="primary" disabled={busy} onClick={() => void advance('later')}>
                {t.step.skip}
              </Button>
            )
          )}
          {!tapThrough && !(current && isTapped(current) && !skipping && (isBlank(drafts[current.key]) || tapped === current.key)) && <SubmitButton busy={busy} quiet={skipping || (!current && emptyNow && !(tapping && Object.keys(picked).length > 0))}>{current ? (skipping ? t.step.skip : t.step.next) : tapping && Object.keys(picked).length > 0 ? t.step.next : emptyNow ? t.step.skip : ahead.kind === 'summary' ? t.step.toResult : t.step.next}</SubmitButton>}
        </div>
      </ActionBar>
    </form>
  );
}
