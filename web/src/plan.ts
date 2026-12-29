// The guided flow as a pure function of the case: which steps exist, in which order, and which of
// them are still open. Nothing here talks to the server or to React.

import { need, siblingKey, type FactValues } from './conditions';
import { entryName, expand, labelOf, matchKey, MAX_ITEMS } from './questions';
import type { Assessment, Catalogue, Entity, Heading, Question, Result, Topic } from './types';

export const HOUSEHOLD = 'hh';
/** At most this many fields are open at once on a step. */
export const MAX_FIELDS = 5;
/** From the year of this birthday on, wages can be tax-free after the standard retirement age (§ 3 Nr. 21 EStG). */
const RETIREMENT_AGE = 66;
/** Groups that are asked per person; the others once for the household. */
const PERSONAL = ['about', 'job', 'health', 'provision', 'money', 'capital', 'rental', 'farm', 'business'];
const GROUP_ORDER = ['job', 'family', 'home', 'health', 'provision', 'money', 'capital', 'rental', 'farm', 'business', 'special', 'abroad'];

export interface Case {
  catalogue: Catalogue;
  assessment: Assessment;
  values: Record<string, boolean | string>;
  result?: Result;
}

/** A count fact shown as an "add another" button. */
export interface ItemList {
  countKey: string;
  screen: string;
  count: number;
  /** Known only as missing until the user adds an entry or goes on without one. */
  open: boolean;
}

export interface GroupStep {
  kind: 'group';
  id: string;
  group: string;
  owner: string;
  title: string;
  topics: Topic[];
}

export interface FieldsStep {
  kind: 'fields';
  id: string;
  group: string;
  screen: string;
  owner: string;
  title: string;
  intro: string | null;
  /** What the button leading here calls it. */
  short: string;
  /** Person, employer or child the step is about, when the title alone does not say it. */
  about: string | null;
  questions: Question[];
  lists: ItemList[];
  /** Person, employer or child the questions belong to. */
  unit: string;
  /** The child this step creates; its questions already use the new id. */
  newChild: string | null;
  /** The employer, pension or business this step creates, asked for its name first. */
  newSource: NewSource | null;
  /** One of several employers, or a child, can be removed on its first step. */
  removeEntity: { id: string; kind: 'source' | 'child' } | null;
  /** Another source of this kind can be added here, after the last one. */
  addSource: { owner: string; kind: SourceKind } | null;
  /** Last item of a repeated group, which may be removed again. */
  removable: { countKey: string; count: number; keys: string[] } | null;
}

const SOURCE_KINDS = ['employment', 'pension', 'business', 'rental', 'agriculture'] as const;
export type SourceKind = (typeof SOURCE_KINDS)[number];

export interface NewSource {
  id: string;
  owner: string;
  kind: SourceKind;
}

/** What came along from another year, looked through once before the questions start. */
export interface CheckStep {
  kind: 'check';
  id: 'check';
}

export type Step = GroupStep | FieldsStep | CheckStep | { kind: 'summary'; id: 'summary' };

export const SUMMARY: Step = { kind: 'summary', id: 'summary' };
export const CHECK: CheckStep = { kind: 'check', id: 'check' };

/** The case was started from another year. */
export const isTakenOver = (c: Case): boolean => c.assessment.interview.from_year !== undefined;

const taxpayersOf = (assessment: Assessment) => assessment.entities.filter((e) => e.kind === 'taxpayer');

function lastPart(key: string): string {
  return key.slice(key.lastIndexOf('.') + 1);
}

/** Work questions that a business answers as well as an employer; see `reuses` in the catalogue. */
const SHARED_WORK = /^(home_office_|business_travel$|travel_|trip_abroad_|double_household$|dhh_)/;

/** What only an employer pays, and the car, which a business enters with its other costs. Not answered means none. */
const FROM_EMPLOYER = /^(travel_car_km|travel_(full|part)_\w+|travel_reimbursement|trip_abroad_\{?\w+\}?_(full|part)_\w+|dhh_employer_meals|dhh_reimbursement)$/;

const isBusiness = (source: Entity | undefined) => source?.source_kind === 'business' || source?.source_kind === 'self_employed';
const isFarm = (source: Entity | undefined) => source?.source_kind === 'agriculture';

/** The tile that asks for an entry: a business or farm has its own tiles for the questions it shares with a job. */
export function topicIdOf(topics: Topic[], question: Pick<Question, 'topic'>, source: Entity | undefined): string | null {
  if (isFarm(source) && question.topic === 'business') return 'agriculture';
  return ((isBusiness(source) || isFarm(source)) && topics.find((t) => t.reuses !== null && t.reuses === question.topic)?.id) || question.topic;
}

/** Pension, business, farm and rental sources have their own questions; everything else is asked of an employer. */
export function sourceMatches(question: Question, source: Entity): boolean {
  const name = question.key.split('.').slice(2).join('.');
  const pension = name.startsWith('pension_') && !question.ask;
  const business = /^(profit|partial_income_|trade_tax_|cash_accounting$|eur_|disposal)/.test(name);
  const rental = name.startsWith('rental_');
  const farm = /^(farm_|wood_)/.test(name);
  if (source.source_kind === 'rental') return rental;
  if (source.source_kind === 'pension') return pension;
  // The profit of a farm belongs to its financial years, and there is neither trade tax nor a flat rate for expenses.
  if (isFarm(source)) return farm || (business && !/^(profit$|trade_tax_|eur_flat_|eur_care_)/.test(name)) || SHARED_WORK.test(name);
  if (source.source_kind === 'business' || source.source_kind === 'self_employed') return business || SHARED_WORK.test(name);
  return !pension && !business && !rental && !farm;
}

/** Whose choice a stored fact belongs to: the person named or owning the source, else the household. */
function ownerOfFact(ids: Record<string, string>, assessment: Assessment): string {
  if (ids.source) return assessment.entities.find((e) => e.id === ids.source)?.taxpayer_id ?? HOUSEHOLD;
  return ids.taxpayer ?? HOUSEHOLD;
}

/** Printed on the wage certificate: read from there, they do not say that anybody was asked about the way to work. */
const PRINTED = /\.commuting_(tax_free|flat_taxed)_reimbursement$/;

/** Stored facts that belong to a topic for one owner; facts that only repeat the tile are included. */
export function factKeysOfTopic(c: Case, topic: Topic, owner: string): string[] {
  return Object.keys(c.values).filter((key) => {
    const found = matchKey(c.catalogue.questions, key);
    // An empty line of a certificate chooses no tile.
    if (!found || (PRINTED.test(key) && Number(c.values[key]) === 0)) return false;
    const source = c.assessment.entities.find((e) => e.id === found.ids.source);
    if (topicIdOf(c.catalogue.topics, found.pattern, source) !== topic.id) return false;
    if (topic.entity === 'household') return true;
    const who = ownerOfFact(found.ids, c.assessment);
    return who === owner || who === HOUSEHOLD;
  });
}

export function sourcesOfTopic(assessment: Assessment, topic: Topic, owner: string): Entity[] {
  if (!topic.source) return [];
  const kinds = topic.source === 'business' ? ['business', 'self_employed'] : [topic.source];
  return assessment.entities.filter((e) => e.kind === 'source' && e.taxpayer_id === owner && kinds.includes(e.source_kind ?? ''));
}

const choices = new WeakMap<Case, Map<string, boolean>>();

/** Chosen on the tile, or selected by a stored fact or source (imported and older cases). */
export function isChosen(c: Case, topic: Topic, owner: string): boolean {
  const key = topic.entity === 'household' ? HOUSEHOLD : owner;
  // A case object is never changed once it is planned, so each answer is worked out once.
  let known = choices.get(c);
  if (!known) choices.set(c, (known = new Map()));
  const id = `${topic.id}:${key}`;
  let chosen = known.get(id);
  if (chosen === undefined) known.set(id, (chosen = decide(c, topic, key)));
  return chosen;
}

function decide(c: Case, topic: Topic, key: string): boolean {
  if (c.assessment.interview.topics?.[key]?.[topic.id] === true) return true;
  if (sourcesOfTopic(c.assessment, topic, key).length > 0) return true;
  if (factKeysOfTopic(c, topic, key).length > 0) return true;
  return c.catalogue.topics.some((other) => other.implies.includes(topic.id) && other.id !== topic.id && isChosen(c, other, key));
}

/** The tiles of a group screen for this case and person. */
export function topicsOf(c: Case, group: string, owner: string): Topic[] {
  const says = (fact: string) => c.assessment.entities.some((e) => e.taxpayer_id === owner && c.values[`src.${e.id}.${fact}`] === true);
  const fits = (requires: string): boolean => {
    if (requires === 'child') return childCount(c.assessment) > 0;
    if (requires === 'church') return churchMembers(c).length > 0;
    // The tiles list expenses; who types in a finished profit has none to tell.
    if (requires === 'cash_accounting') return says('cash_accounting');
    if (requires === 'average_rate') return says('farm_average_rate');
    // Another tile, chosen by this person or, on a screen for the household, by anyone.
    return [HOUSEHOLD, ...(owner === HOUSEHOLD ? taxpayersOf(c.assessment).map((p) => p.id) : [owner])].some((o) => chosenId(c, requires, o));
  };
  return c.catalogue.topics.filter((t) => t.group === group && (t.requires === null || fits(t.requires)));
}

const churchMembers = (c: Case) => taxpayersOf(c.assessment).filter((p) => c.values[`tp.${p.id}.church_member`] === true);

/** Which questions about the own net income the supported persons call for (§ 33a EStG): none for a spouse. */
function supportAsks(c: Case, what: string): boolean {
  const persons = Array.from({ length: Number(c.values['hh.support_persons']) || 0 }, (_, i) => c.values[`hh.support_${i + 1}_relation`]);
  const limited = persons.includes('other');
  const shared = persons.includes('household');
  if (what === 'support_net_profit') return (limited || shared) && c.assessment.entities.some((e) => isBusiness(e) || isFarm(e));
  if (what === 'support_limit_alone') return limited && c.assessment.filing === 'single' && !persons.includes('spouse');
  if (what === 'support_limit_children') return limited && childCount(c.assessment) > 0;
  if (what === 'support_household') return shared;
  return limited || shared;
}

export function childCount(assessment: Assessment): number {
  return Math.max(assessment.entities.filter((e) => e.kind === 'child').length, assessment.interview.children ?? 0);
}

/** Unsupported cases the user has chosen; any of them makes the result unusable. */
export function unsupportedTopics(c: Case): Topic[] {
  const owners = [HOUSEHOLD, ...taxpayersOf(c.assessment).map((p) => p.id)];
  return c.catalogue.topics.filter((t) => t.unsupported && owners.some((o) => c.assessment.interview.topics?.[o]?.[t.id] === true));
}

export function freeId(prefix: string, entities: Entity[]): string {
  let n = 1;
  while (entities.some((e) => e.id === `${prefix}${n}`)) n++;
  return `${prefix}${n}`;
}

/**
 * Every chosen source tile without a source yet gets a stand-in, so that its questions are planned
 * before anything is created. The first step of the stand-in creates the source.
 */
function standIns(c: Case): NewSource[] {
  const known = [...c.assessment.entities];
  const found: NewSource[] = [];
  for (const person of taxpayersOf(c.assessment)) {
    for (const topic of c.catalogue.topics) {
      if (!topic.source || sourcesOfTopic(c.assessment, topic, person.id).length > 0 || !isChosen(c, topic, person.id)) continue;
      const id = freeId('s', known);
      known.push({ id, kind: 'source', label: null, taxpayer_id: person.id, source_kind: topic.source });
      found.push({ id, owner: person.id, kind: topic.source });
    }
  }
  return found;
}

export function heading(text: Heading, name: string | null): string {
  return name !== null && text.title_named ? text.title_named.replaceAll('{name}', name) : text.title;
}

/** Screens that ask about both persons of a joint return at once. */
const TOGETHER = ['single_parent', 'church_share'];

interface Instance {
  question: Question;
  owner: string;
  /** Person, source, child or household the step is about. */
  unit: string;
  n: number;
}

const forBusiness = (q: Question): Question => (q.text?.help_business ? { ...q, text: { ...q.text, help: q.text.help_business } } : q);

/** The yearly questions about trips. With a list of trips they all belong to its step, which answers them. */
const TRAVEL = /^(travel_|trip_abroad_)/;
const TRIPS_SCREEN = 'travel';

/** Whether this source is asked at all: a business has no employer. */
function isAsked(c: Case, question: Question, source: Entity): boolean {
  const name = lastPart(question.key);
  if (!(isBusiness(source) || isFarm(source)) || !FROM_EMPLOYER.test(name)) return true;
  // An amount from before is still shown, so that it can be taken back.
  const plain = (key: string) => key.replace(/_(\d+|\{n\})_/, '_');
  return Object.entries(c.values).some(([key, value]) => key.startsWith(`src.${source.id}.`) && plain(lastPart(key)) === plain(name) && value !== false && Number(value) !== 0);
}

/** Every concrete question of the case, before topics and conditions are applied. */
function instancesOf(c: Case): { all: Instance[]; newChildren: string[]; nameOf: (unit: string) => string | null } {
  const { assessment, catalogue, values } = c;
  const joint = assessment.filing === 'joint';
  const taxpayers = taxpayersOf(assessment);
  const children = assessment.entities.filter((e) => e.kind === 'child');
  const sources = assessment.entities.filter((e) => e.kind === 'source');
  const newChildren: string[] = [];
  const known = [...assessment.entities];
  for (let i = children.length; i < childCount(assessment); i++) {
    const id = freeId('k', known);
    newChildren.push(id);
    known.push({ id, kind: 'child', label: null, taxpayer_id: null, source_kind: null });
  }
  const childIds = [...children.map((e) => e.id), ...newChildren];
  const links = [
    ...assessment.child_links.map((l) => ({ child: l.child_id, taxpayer: l.taxpayer_id })),
    ...newChildren.flatMap((child) => taxpayers.map((p) => ({ child, taxpayer: p.id }))),
  ];
  const personName = (id: string) => {
    const person = taxpayers.find((p) => p.id === id);
    return person ? labelOf(person, assessment.entities) : '';
  };
  const childName = (id: string) => {
    const child = known.find((e) => e.id === id) as Entity;
    return labelOf(child, known);
  };
  const nameOf = (unit: string): string | null => {
    if (childIds.includes(unit)) return childName(unit);
    const source = sources.find((s) => s.id === unit);
    if (source) return labelOf(source, assessment.entities);
    return joint && taxpayers.some((p) => p.id === unit) ? personName(unit) : null;
  };
  const all: Instance[] = [];
  const push = (pattern: Question, ids: Record<string, string>, owner: string, unit: string, name: string | null) => {
    if (!pattern.key.includes('{n}')) {
      all.push({ question: expand(pattern, ids, name), owner, unit, n: 0 });
      return;
    }
    const countKey = siblingKey(expand(pattern, { ...ids, n: '1' }).key, pattern.repeat ?? '');
    const count = Math.min(Number(values[countKey]) || 0, MAX_ITEMS);
    for (let n = 1; n <= count; n++) {
      const at = { ...ids, n: String(n) };
      all.push({ question: expand(pattern, at, name, entryName(catalogue.questions, expand(pattern, at).key, values)), owner, unit, n });
    }
  };
  // With two parents the label says whose answer this is.
  const named = (q: Question, person: string): Question => (q.text ? { ...q, text: { ...q.text, label: `${personName(person)}: ${q.text.label}`, question: `${personName(person)}: ${q.text.question}` } } : q);
  for (const pattern of catalogue.questions) {
    if (pattern.entity === 'taxpayer') {
      for (const p of taxpayers) {
        // Both parents answer this on one step; the label then says whose answer it is.
        if (joint && TOGETHER.includes(pattern.screen)) push(named(pattern, p.id), { taxpayer: p.id }, p.id, HOUSEHOLD, personName(p.id));
        else push(pattern, { taxpayer: p.id }, p.id, p.id, joint ? personName(p.id) : null);
      }
    } else if (pattern.entity === 'source') {
      for (const s of sources.filter((x) => sourceMatches(pattern, x) && isAsked(c, pattern, x))) push(isBusiness(s) || isFarm(s) ? forBusiness(pattern) : pattern, { source: s.id }, s.taxpayer_id ?? HOUSEHOLD, s.id, null);
    } else if (pattern.entity === 'child') {
      for (const id of childIds) push(pattern, { child: id }, HOUSEHOLD, id, childName(id));
    } else if (pattern.entity === 'link') {
      for (const l of links) {
        push(joint ? named(pattern, l.taxpayer) : pattern, { child: l.child, taxpayer: l.taxpayer }, HOUSEHOLD, l.child, null);
      }
    } else {
      push(pattern, {}, HOUSEHOLD, HOUSEHOLD, null);
    }
  }
  const listed = (i: Instance) => assessment.trips?.[i.unit] === 'trips' && TRAVEL.test(lastPart(i.question.key));
  return { all: all.map((i) => (listed(i) ? { ...i, n: 0, question: { ...i.question, screen: TRIPS_SCREEN } } : i)), newChildren, nameOf };
}

/** All steps of the case in the order they are walked, ending with the summary. */
export function planSteps(stored: Case): Step[] {
  const added = standIns(stored);
  const entities = added.map((n) => ({ id: n.id, kind: 'source' as const, label: null, taxpayer_id: n.owner, source_kind: n.kind }));
  const c: Case = { ...stored, assessment: { ...stored.assessment, entities: [...stored.assessment.entities, ...entities] } };
  const { assessment, catalogue, values } = c;
  const taxpayers = taxpayersOf(assessment);
  if (taxpayers.length === 0) return [SUMMARY];
  const joint = assessment.filing === 'joint';
  const topics = new Map(catalogue.topics.map((t) => [t.id, t]));
  const screens = new Map(catalogue.screens.map((s, order) => [s.id, { ...s, order }]));
  const counters = new Set(catalogue.questions.filter((q) => q.repeat).map((q) => q.repeat as string));
  const { all, newChildren, nameOf } = instancesOf(c);

  const chosenBy = (topic: Topic, owner: string): string | null => {
    if (topic.entity === 'household') return isChosen(c, topic, HOUSEHOLD) ? (owner === HOUSEHOLD ? HOUSEHOLD : owner) : null;
    const owners = owner === HOUSEHOLD ? taxpayers.map((p) => p.id) : [owner];
    return owners.find((o) => isChosen(c, topic, o)) ?? null;
  };

  // What the tiles say counts before the engine has it, so that conditions on it hold from the start.
  const known = { ...values };
  const buckets = new Map<string, { group: string; screen: string; owner: string; unit: string; n: number; questions: Question[] }>();
  for (const item of all) {
    const q = item.question;
    const screen = screens.get(q.screen);
    if (!screen) continue;
    let owner = item.owner;
    let group = screen.group;
    const topicId = topicIdOf(catalogue.topics, q, q.entity === 'source' ? assessment.entities.find((e) => e.id === item.unit) : undefined);
    if (topicId) {
      const topic = topics.get(topicId) as Topic;
      if (topic.reuses) group = topic.group;
      const chooser = chosenBy(topic, owner);
      if (chooser === null) continue;
      if (PERSONAL.includes(group)) owner = chooser;
      // With several employers or properties one tile cannot answer for each of them, so the question is asked.
      const kind = assessment.entities.find((e) => e.id === item.unit)?.source_kind;
      const several = q.entity === 'source' && assessment.entities.filter((e) => e.source_kind === kind && (topic.entity === 'household' || e.taxpayer_id === owner)).length > 1;
      if (topic.confirms.includes(lastPart(q.key)) && !several) {
        known[q.key] = true;
        continue;
      }
    }
    if (q.only_with === 'child' && childCount(assessment) === 0) continue;
    if (q.only_with === 'second_job' && assessment.entities.filter((e) => e.source_kind === 'employment' && e.taxpayer_id === owner).length < 2) continue;
    if (q.only_with === 'church' && values[`tp.${owner}.church_member`] !== true) continue;
    if (q.only_with === 'one_church_member') {
      const members = churchMembers(c);
      const others = taxpayers.filter((p) => values[`tp.${p.id}.church_member`] === false);
      if (!joint || members.length !== 1 || others.length !== 1 || (q.entity === 'taxpayer' && item.owner !== members[0]?.id)) continue;
    }
    if (q.only_with === 'retirement_age' && !(assessment.year - Number(String(values[`tp.${owner}.birth_date`] ?? assessment.year).slice(0, 4)) >= RETIREMENT_AGE)) continue;
    if (q.only_with === 'not_joint' && joint) continue;
    if (q.only_with?.startsWith('support_') && !supportAsks(c, q.only_with)) continue;
    // Personal groups follow the person; everything else belongs to the household chapter.
    const chapter = PERSONAL.includes(group) ? (owner === HOUSEHOLD ? (taxpayers[0] as Entity).id : owner) : HOUSEHOLD;
    let unit = group === 'money' && item.unit === HOUSEHOLD ? HOUSEHOLD : item.unit;
    // A question about the person or household on an employer's screen is asked with the last employer.
    if ((q.entity === 'taxpayer' || q.entity === 'household') && group === 'job') {
      const last = assessment.entities.filter((e) => e.source_kind === 'employment' && e.taxpayer_id === owner).pop();
      if (last) unit = last.id;
    }
    const id = `f:${q.screen}:${unit}${item.n ? `:${item.n}` : ''}`;
    const bucket = buckets.get(id) ?? { group, screen: q.screen, owner: chapter, unit, n: item.n, questions: [] };
    bucket.questions.push(q);
    buckets.set(id, bucket);
  }

  /** An entry of a list can be asked on several steps; it is named and removed on the first of them. */
  const firstScreen = (repeat: string) => catalogue.questions.find((p) => p.repeat === repeat)?.screen;
  const itemKeys = (repeat: string, unit: string, n: number) =>
    all.filter((i) => i.question.repeat === repeat && i.unit === unit && i.n === n).map((i) => i.question.key);

  const demanded = new Set((c.result?.missing ?? []).map((m) => m.key).filter((key) => values[key] === undefined));
  const visible = (q: Question) => need(q, known) !== 'hidden' || demanded.has(q.key);
  const shown = (b: { questions: Question[] }) => b.questions.some(visible);
  const fieldSteps: FieldsStep[] = [...buckets.entries()].filter(([, b]) => shown(b)).map(([id, b]) => {
    const screen = screens.get(b.screen) as Heading & { id: string };
    const lists: ItemList[] = [];
    const questions = b.questions.filter((q) => {
      const name = lastPart(q.key);
      if (!counters.has(name) || q.typed_count) return true;
      if (!visible(q)) return false;
      const lacking = values[q.key] === undefined && (demanded.has(q.key) || isRequired(q, known));
      lists.push({ countKey: q.key, screen: firstScreen(name) ?? '', count: Math.min(Number(values[q.key]) || 0, MAX_ITEMS), open: lacking });
      return false;
    });
    const isSource = assessment.entities.some((e) => e.id === b.unit && e.kind === 'source');
    const isChild = questions.some((q) => q.entity === 'child' || q.entity === 'link');
    const countName = b.n ? catalogue.questions.find((p) => p.screen === b.screen && p.repeat)?.repeat : undefined;
    const typed = catalogue.questions.some((p) => p.typed_count && p.key.endsWith(`.${countName}`));
    const countKey = countName ? siblingKey(b.questions[0]!.key, countName) : null;
    const count = countKey ? Number(values[countKey]) || 0 : 0;
    const entry = b.questions.map((q) => entryName(catalogue.questions, q.key, values)).find((name) => name !== null);
    return {
      kind: 'fields',
      id,
      group: b.group,
      screen: b.screen,
      owner: b.owner,
      intro: screen.intro ?? null,
      short: screen.short ?? screen.title,
      title: heading(screen, isSource || isChild ? (joint ? nameOf(b.owner) : null) : nameOf(b.owner)),
      about: [isSource || isChild ? nameOf(b.unit) : null, count > 1 ? (entry ?? `Eintrag ${b.n}`) : null].filter(Boolean).join(', ') || null,
      questions,
      lists,
      unit: b.unit,
      newSource: null,
      addSource: null,
      removeEntity: null,
      newChild: newChildren.includes(b.unit) && b.screen === 'child' ? b.unit : null,
      removable: countName && countKey && !typed && b.n === count && b.screen === firstScreen(countName) ? { countKey, count, keys: itemKeys(countName, b.unit, b.n) } : null,
    };
  });
  // All steps of one entry follow each other before the next entry starts.
  const order = (s: FieldsStep) => {
    const own = screens.get(s.screen)?.order ?? 0;
    const repeat = catalogue.questions.find((p) => p.screen === s.screen && p.repeat)?.repeat;
    const first = repeat ? (screens.get(firstScreen(repeat) ?? '')?.order ?? own) : own;
    return first + Number(s.id.split(':')[3] ?? 0) / 100 + (own - first) / 10_000;
  };
  const unitOrder = new Map(assessment.entities.map((e, i) => [e.id, i]));
  fieldSteps.sort(
    (a, b) =>
      (unitOrder.get(a.id.split(':')[2] ?? '') ?? 99) - (unitOrder.get(b.id.split(':')[2] ?? '') ?? 99) || order(a) - order(b),
  );

  // The first step of a stand-in creates it; another source can be added after the last one.
  for (const source of added) {
    const first = fieldSteps.find((s) => s.unit === source.id);
    if (first) first.newSource = source;
  }
  for (const person of taxpayers) {
    for (const kind of SOURCE_KINDS) {
      const last = assessment.entities.filter((e) => e.kind === 'source' && e.taxpayer_id === person.id && e.source_kind === kind).pop();
      const step = last && fieldSteps.filter((s) => s.unit === last.id && PERSONAL.includes(s.group)).pop();
      if (step) step.addSource = { owner: person.id, kind };
    }
  }

  for (const entity of assessment.entities) {
    const several = entity.kind === 'source' && assessment.entities.filter((e) => e.source_kind === entity.source_kind && e.taxpayer_id === entity.taxpayer_id).length > 1;
    if (!(several || entity.kind === 'child') || added.some((n) => n.id === entity.id)) continue;
    const first = fieldSteps.find((s) => s.unit === entity.id);
    if (first) first.removeEntity = { id: entity.id, kind: entity.kind as 'source' | 'child' };
  }

  const groupStep = (group: string, owner: string): GroupStep | null => {
    const tiles = topicsOf(c, group, owner);
    if (tiles.length === 0) return null;
    const personal = PERSONAL.includes(group);
    return {
      kind: 'group',
      id: `g:${group}:${owner}`,
      group,
      owner,
      title: heading(catalogue.groups[group] as Heading, joint && personal ? nameOf(owner) : null),
      topics: tiles,
    };
  };
  const chapter = (group: string, owner: string): Step[] => {
    const first = GROUP_ORDER.includes(group) ? groupStep(group, owner) : null;
    return [...(first ? [first] : []), ...fieldSteps.filter((s) => s.group === group && s.owner === owner)];
  };

  const steps: Step[] = isTakenOver(c) && !assessment.interview.seen?.includes(CHECK.id) ? [CHECK] : [];
  const personal = GROUP_ORDER.filter((g) => PERSONAL.includes(g));
  const shared = GROUP_ORDER.filter((g) => !PERSONAL.includes(g));
  if (joint) {
    // One person is finished before the other.
    for (const p of taxpayers) steps.push(...chapter('about', p.id), ...personal.flatMap((g) => chapter(g, p.id)));
    steps.push(...chapter('children', HOUSEHOLD), ...shared.flatMap((g) => chapter(g, HOUSEHOLD)));
  } else {
    const me = (taxpayers[0] as Entity).id;
    steps.push(...chapter('about', me), ...chapter('children', HOUSEHOLD));
    for (const g of GROUP_ORDER) steps.push(...chapter(g, PERSONAL.includes(g) ? me : HOUSEHOLD));
  }
  demandMissing(c, steps);
  const rest = leftOver(c, steps);
  if (rest) steps.push(rest);
  steps.push(SUMMARY);
  return steps;
}

/**
 * The catalogue calls some questions optional that the engine needs for certain cases, e.g. the
 * reference amount of an older pension. Once the result names one, its step has to ask for it.
 */
function demandMissing(c: Case, steps: Step[]): void {
  const needed = new Set((c.result?.missing ?? []).map((m) => m.key).filter((key) => c.values[key] === undefined));
  for (const step of steps) {
    if (step.kind !== 'fields' || !step.questions.some((q) => needed.has(q.key))) continue;
    step.questions = step.questions.map((q) => (needed.has(q.key) ? { ...q, required: true, default: null } : q));
  }
}

/** Id of the step below. */
export const LEFT_OVER = 'f:rest';

/** Safety net: whatever the engine still misses and no step asks, asked once all tiles are answered. */
function leftOver(c: Case, steps: Step[]): FieldsStep | null {
  if (!steps.every((s) => s.kind !== 'group' || isAnswered(c, s))) return null;
  const covered = new Set(steps.flatMap((s) => (s.kind === 'fields' ? [...s.questions.map((q) => q.key), ...s.lists.map((l) => l.countKey)] : [])));
  const questions: Question[] = [];
  for (const missing of c.result?.missing ?? []) {
    const found = matchKey(c.catalogue.questions, missing.key);
    if (!found || covered.has(missing.key) || c.values[missing.key] !== undefined) continue;
    const name = c.assessment.entities.find((e) => e.id === (found.ids.child ?? found.ids.source ?? found.ids.taxpayer));
    questions.push(expand(found.pattern, found.ids, name && c.assessment.filing === 'joint' ? labelOf(name, c.assessment.entities) : null));
  }
  if (questions.length === 0) return null;
  return {
    kind: 'fields',
    id: LEFT_OVER,
    group: 'special',
    screen: 'rest',
    owner: HOUSEHOLD,
    title: 'Das fehlt noch für die Berechnung',
    intro: null,
    short: 'Fehlende Angaben',
    about: null,
    questions,
    lists: [],
    unit: HOUSEHOLD,
    newChild: null,
    newSource: null,
    addSource: null,
    removeEntity: null,
    removable: null,
  };
}

export function isAnswered(c: Case, step: GroupStep): boolean {
  const given = c.assessment.interview.topics?.[step.owner] ?? {};
  return step.topics.every((t) => given[t.id] !== undefined);
}

/** Whether the result needs an answer: required, with no default the engine could honestly use. */
export function isRequired(question: Question, facts: FactValues): boolean {
  if (question.ask === 'always') return true;
  if (need(question, facts) !== 'required') return false;
  return question.default === null;
}

export function missingIn(c: Case, step: Step): Question[] {
  if (step.kind !== 'fields') return [];
  return step.questions.filter((q) => c.values[q.key] === undefined && isRequired(q, c.values));
}

/** Still to do: an unanswered tile screen, a missing required answer, or a step nobody has looked at. */
export function isOpen(c: Case, step: Step): boolean {
  if (step.kind === 'summary') return false;
  if (step.kind === 'check') return true;
  if (missingIn(c, step).length > 0) return true;
  if (step.kind === 'fields' && step.lists.some((l) => l.open)) return true;
  if (step.kind === 'group') return !isAnswered(c, step);
  if (step.newChild || step.newSource) return true;
  if (c.assessment.interview.seen?.includes(step.id)) return false;
  // What came along does not answer for the new year: whatever may differ from year to year is still asked.
  const answered = step.questions.some((q) => c.values[q.key] !== undefined && !PRINTED.test(q.key));
  if (isTakenOver(c)) return step.questions.some((q) => (!q.lasting || !answered) && asksAgain(c, q));
  return !answered && !step.lists.some((l) => l.count > 0);
}

/** An answer that may be missing without anybody noticing: visible, empty, and not only for few people. */
function asksAgain(c: Case, q: Question): boolean {
  if (c.values[q.key] !== undefined || need(q, c.values) === 'hidden') return false;
  return !q.rare || c.assessment.previous?.values[q.key] !== undefined;
}

/**
 * The step after `from`: the next open one, then an earlier open one that was never confirmed, else the
 * summary. A step confirmed with gaps is not forced on the user again; the summary lists it.
 */
export function nextStep(c: Case, steps: Step[], from: string | null): Step {
  const at = steps.findIndex((s) => s.id === from);
  const seen = new Set(c.assessment.interview.seen ?? []);
  const later = steps.slice(at + 1).find((s) => isOpen(c, s) && !seen.has(s.id));
  return later ?? steps.slice(0, Math.max(at, 0)).find((s) => isOpen(c, s) && !seen.has(s.id)) ?? SUMMARY;
}

/** Steps that still keep the result from being final. */
export function blockingSteps(c: Case, steps: Step[]): Step[] {
  // In a case from another year an unseen step may lack an amount that nobody would miss otherwise.
  if (isTakenOver(c)) return steps.filter((s) => isOpen(c, s));
  return steps.filter((s) => (s.kind === 'group' ? !isAnswered(c, s) : missingIn(c, s).length > 0 || (s.kind === 'fields' && (s.newChild !== null || s.newSource !== null || s.lists.some((l) => l.open)))));
}

function chosenId(c: Case, id: string, owner: string): boolean {
  const topic = c.catalogue.topics.find((t) => t.id === id);
  return topic !== undefined && isChosen(c, topic, owner);
}

export interface Section {
  key: string;
  group: string;
  owner: string;
  steps: (GroupStep | FieldsStep)[];
  state: 'done' | 'current' | 'missing' | 'todo';
}

/** The steps by section and person, with what is still to do; `current` is the step on screen. */
export function sectionsOf(c: Case, steps: Step[], current: string | null): Section[] {
  const sections: Section[] = [];
  for (const step of steps) {
    if (step.kind === 'summary' || step.kind === 'check') continue;
    const key = `${step.group}:${step.owner}`;
    const found = sections.find((s) => s.key === key);
    if (found) found.steps.push(step);
    else sections.push({ key, group: step.group, owner: step.owner, steps: [step], state: 'todo' });
  }
  for (const section of sections) {
    const open = section.steps.some((s) => isOpen(c, s));
    const lacking = section.steps.some((s) => s.kind === 'fields' && missingIn(c, s).length > 0 && c.assessment.interview.seen?.includes(s.id));
    section.state = section.steps.some((s) => s.id === current) ? 'current' : lacking ? 'missing' : open ? 'todo' : 'done';
  }
  return sections;
}
