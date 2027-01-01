export type Filing = 'single' | 'joint' | 'separate';

/** The tax years with a catalogue; `usual` is the one most people file at the moment. */
export interface Years {
  years: number[];
  usual: number;
  /** Per year; null where the rules give no last day. */
  deadlines: Record<string, Deadline | null>;
}

/** The last days to file a year (ISO), moved to a working day. */
export interface Deadline {
  /** For everybody who has to file, without an adviser. */
  mandatory: string;
  mandatory_over: boolean;
  /** For everybody who has to file, with an adviser. */
  adviser: string;
  /** For everybody who files because it pays off. */
  voluntary: string;
  voluntary_over: boolean;
  /** The tax year itself has not ended yet. */
  running: boolean;
}

export interface Entity {
  id: string;
  kind: 'taxpayer' | 'child' | 'source';
  label: string | null;
  taxpayer_id: string | null;
  source_kind: string | null;
  /** Home of a person or place of work of an employer, one line. */
  address?: string | null;
}

export interface ChildLink {
  child_id: string;
  taxpayer_id: string;
  relation: string;
}

export interface Interview {
  /** Tile choices per person id or "hh"; a tile that was never shown is missing, not false. */
  topics?: Record<string, Record<string, boolean>>;
  /** Ids of the steps the user has confirmed. */
  seen?: string[];
  /** Number of children the user announced. */
  children?: number;
  /** The case was started from the one of this other year; what came along is checked first. */
  from_year?: number;
  /** Lines of the official forms the user has entered, with the value at that time. */
  form_done?: Record<string, string>;
  /** Answers that were read from a wage tax certificate, with the value read: once changed, it is the person's own. */
  read?: Record<string, string>;
  /** Values confirmed before filing, by the key of the answer. They count as long as the value is the same. */
  checked?: Record<string, string>;
  /** The look at the values was left out on purpose; it is offered again, but no longer stands in the way. */
  check_skipped?: boolean;
  /** What was chosen on the picture walls, by screen and person or employer. The amounts are facts of the case. */
  picks?: Record<string, Record<string, PickEntry>>;
  /** Saving tips put away, `<id>@<person or "hh">`. */
  advice_hidden?: string[];
  /** What the person said about earlier years: whether the return of a year was filed already. */
  filed_years?: Record<string, boolean>;
  /** Whether there is an account at Mein ELSTER; asked once, only for the hints about it. */
  elster_account?: boolean;
}

/** One chosen thing of a picture wall with its amount as typed. */
export interface PickEntry {
  amount: string;
  per: 'month' | 'year';
  /** The amount in the case of the other year this one was started from. */
  last?: string;
  /** The answers its amount was worked out from. */
  laundry?: LaundryAnswers;
}

export interface LaundryAnswers {
  loads: number | null;
  fill: 'few' | 'half' | 'full' | null;
  wash: 'boil' | 'colour' | 'easy';
  dryer: 'none' | 'vented' | 'condenser';
  ironing: boolean;
  /** As typed. */
  weeks: string;
  household: number;
}

/** One entry of the list of saving tips (docs/app/e5a-saving-tips.md). */
/** A condition on the answers about any person, employer or child of the case, or about the household. */
export type Check = Condition & { of: 'taxpayer' | 'source' | 'child' | 'household' };

/** Why a tip probably concerns somebody. `{answer}` in the text is the value of the first condition. */
export interface AdviceReason {
  id: string;
  with: string[];
  without: string[];
  when: Check[];
  text: string;
}

export interface Advice {
  id: string;
  /** Still possible in this return, or something for the time after it. */
  kind: 'now' | 'later';
  /** How much it usually brings; only for the order. */
  worth: 'high' | 'medium' | 'low';
  group: string | null;
  filing: Filing[];
  topic: string | null;
  question: string | null;
  with: string[];
  without: string[];
  when: Check[];
  /** What the amount depends on; null if the kernel cannot know it. */
  effect: 'work' | 'income' | 'own_share' | 'tax' | null;
  reasons: AdviceReason[];
  citation: string;
  source: string;
  title: string;
  text: string;
  /** Said instead of an amount the kernel cannot know. */
  depends: string | null;
}

/** What a tip brings: of 100 euro, or in total if `bound` is given; it counts only from `above` euro on. */
export interface Worth {
  saves: string;
  above: string | null;
  bound: 'at_least' | 'up_to' | 'exact' | null;
}

export interface WorkCosts {
  actual: string;
  lump_sum: string;
  gap: string;
  saves?: string;
}

/** How far costs are from the amount from which on they count. */
export interface Threshold {
  gap: string;
  actual: string;
  lump_sum: string;
}

/** A year that has ended and until when it can still be filed; the days come from the rules of the year. */
export interface EarlierYear {
  year: number;
  /** Last day without a duty to file. */
  voluntary: string;
  voluntary_over: boolean;
  days_left: number;
  /** Last day on time for whoever has to file, and until when a late return still counts. */
  mandatory: string;
  mandatory_over: boolean;
  mandatory_last: string;
  /** Least late fee for each month begun, if there was a duty. */
  late_fee_month: string;
  /** The case of these people for the year, if there is one. */
  case: number | null;
  /** What the person said, or true once it was sent from here; null: not asked yet. */
  filed: boolean | null;
}

export interface EarlierYears {
  /** This year and all before it can no longer be filed voluntarily. */
  closed: number;
  years: EarlierYear[];
}

/** What the answers about expenses brought, by area; the parts add up to the total. */
export interface Earned {
  total: string | null;
  parts: { group: string; topics: string[]; amount: string }[];
}

export interface Saving {
  worth: Record<string, Worth | null>;
  work: Record<string, WorkCosts>;
  /** Joint compared with separate assessment; positive: joint is better, null: cannot be said. */
  couple: { difference: string | null } | null;
  /** What 100 euro less income bring. */
  rate: string | null;
  /** Costs of illness and the like, and the part people bear themselves; null without such costs. */
  burden: { costs: string; share: string; gap: string; saves?: string } | null;
  /** Interest taxed like wages (§ 32d Abs. 6 EStG): whether it is asked for and what that brings. */
  capital: { claimed: boolean; saves: string } | null;
  /** Donations and the like, as long as they are below the amount everybody gets. */
  special: Threshold | null;
}

/** One line of an official form. Without a value, `problem` says why. */
export interface OfficialLine {
  id: string;
  line: string | null;
  kz: string | null;
  label: string;
  person: string | null;
  value: string | null;
  /** Text for the field in Mein ELSTER; null if the value is only a hint for what to enter. */
  copy: string | null;
  edata: boolean;
  note: string | null;
  problem: { kind: 'missing' | 'refused' | 'unknown'; text: string } | null;
}

export interface OfficialForm {
  id: string;
  name: string;
  /** Person, child or employer when there is one annex for each. */
  instance: string | null;
  lines: OfficialLine[];
}

export interface OfficialFormsView {
  year: number;
  /** False until all official forms of the year are published; `forms` then has those that are. */
  available: boolean;
  forms: OfficialForm[];
  sources: { title: string; url: string; read: string }[];
}

export interface Assessment {
  id: number;
  household_id: number;
  year: number;
  filing: Filing;
  label: string;
  interview: Interview;
  entities: Entity[];
  child_links: ChildLink[];
  /** The return was sent; missing or null while it was not. */
  submission?: SubmissionNote | null;
  previous?: Remembered | null;
  /** How the business trips are entered, by employer or business; missing while nobody has chosen. */
  trips?: Record<string, 'trips' | 'totals'>;
}

export interface SubmissionNote {
  sent_on: string;
  route: 'online' | 'paper';
  /** Negative: refund. The result as it was sent. */
  balance: string;
  /** Answers may change again. */
  reopened: boolean;
}

/** What the case of another year said; only shown until somebody takes it. */
export interface Remembered {
  year: number;
  values: Record<string, boolean | string>;
  carryforwards: Carryforward[];
  /** False: a loss may be left over, but that year had no result to tell. */
  complete: boolean;
}

export interface Carryforward {
  taxpayer_id: string;
  pot: string;
  amount: string;
}

/** Another year of the same people. `person` files without the other one of a couple, `partner` joins. */
export interface OtherYear {
  year: number;
  filing?: Filing;
  person?: string;
  partner?: string;
  label?: string;
}

export interface Condition {
  when: string;
  equals?: boolean | string | null;
  /** Holds once the other answer is given and is a different one. */
  differs?: boolean | string | null;
  present?: boolean | null;
  above?: string | null;
  /** A date before this day, or from this day on (ISO). */
  before?: string | null;
  since?: string | null;
  /** In a repeated entry: `when` is an answer about the whole, not about the same item. */
  outer?: boolean;
  /** A second condition that has to hold as well. */
  also?: Condition | null;
  /** Another condition that is enough instead. */
  either?: Condition | null;
  /** Shown while the condition holds, but may be left empty. */
  optional?: boolean;
}

export type Rule = boolean | Condition;

export interface Question {
  key: string;
  pattern: string | null;
  type: 'amount' | 'number' | 'yes_no' | 'text' | 'date' | 'days' | 'choice' | 'checks';
  section: string;
  entity: 'taxpayer' | 'child' | 'source' | 'link' | 'household';
  required: Rule;
  default: string | boolean | null;
  whole: boolean;
  min: string | null;
  max: string | null;
  ask?: 'always' | null;
  only_with?: 'child' | 'second_job' | 'church' | 'one_church_member' | 'retirement_age' | 'not_joint' | 'support_net' | 'support_net_profit' | 'support_limit_alone' | 'support_limit_children' | 'support_household' | null;
  /** Topic whose tile has to be chosen; null: always asked. */
  topic: string | null;
  screen: string;
  /** Name of the count fact of the same entity; keys with {n} repeat once per item up to that count. */
  repeat?: string | null;
  /** This count is typed in; others grow with every item the user adds. */
  typed_count?: boolean;
  /** Applies to few people: folded away until opened. */
  rare?: boolean;
  /** Stays the same in other years: a person, a thing or a contract. */
  lasting?: boolean;
  /** A balance at the start of the year, which last year only leads to. */
  opening?: boolean;
  options: { value: string; label: string; hint?: string }[];
  /** A month of the year, stored as 1 to 12. */
  month?: boolean;
  /** The options are states or places (`state__place`) of an official list. */
  places?: boolean;
  text: { label: string; question: string; question_named?: string | null; help: string; help_business?: string | null; hint?: string | null; where_to_find: string; form: string } | null;
  problem: string | null;
}

export interface Topic {
  id: string;
  group: string;
  entity: 'taxpayer' | 'household';
  icon: string;
  implies: string[];
  requires: 'child' | 'church' | 'average_rate' | 'cash_accounting' | 'employment' | 'rental' | 'agriculture' | 'capital_other' | 'abroad' | null;
  /** Asks the entries of this other topic, but about a business instead of an employer. */
  reuses: string | null;
  source: 'employment' | 'pension' | 'business' | 'rental' | 'agriculture' | null;
  /** Yes/no facts that choosing the tile answers with yes. */
  confirms: string[];
  unsupported: boolean;
  label: string;
  hint: string;
  reason: string | null;
}

export interface Heading {
  title: string;
  title_named: string | null;
  short: string | null;
  /** One line under the title that says what to do or where to look. */
  intro?: string | null;
}

export interface Screen extends Heading {
  id: string;
  group: string;
}

export interface Tip {
  text: string;
  citation: string;
}

export interface Catalogue {
  year: number;
  questions: Question[];
  topics: Topic[];
  screens: Screen[];
  groups: Record<string, Heading>;
  tips: Record<string, Tip>;
}

export interface FactView {
  key: string;
  current: { value: boolean | string; origin: string } | null;
  conflict: boolean;
}

export interface Balance {
  income_tax: string;
  solidarity: string;
  church_tax: string;
  total: string;
}

export type ResultStatus = 'complete' | 'placeholder' | 'incomplete' | 'unsupported';

/** Why the engine does not compute the case, in German (docs/app/refusal-reasons.md). */
export interface Refusal {
  code: string;
  /** `entries`: answers contradict each other or are invalid; `not_covered`: no rule for this case yet. */
  kind: 'entries' | 'not_covered';
  title: string;
  text: string;
  action: string;
  /** Fact key of the answer that caused it. */
  key: string | null;
  entity: string | null;
  /** Number of the entry in a list, e.g. the second asset. */
  item: number | null;
}

export interface Result {
  status: ResultStatus;
  balance: Balance | null;
  missing: Question[];
  unsupported: Refusal[];
  parameters_unchecked: string[];
}

export interface Household {
  id: number;
  name: string;
}

export interface DerivationStep {
  node: string;
  entity: string | null;
  /** "assessment", or the side calculation the value belongs to. */
  context: string;
  label: string | null;
  explanation: string | null;
  citation: string | null;
  /** Money and decimals arrive as strings, flags as booleans, grouped results as objects of strings. */
  value: boolean | number | string | Record<string, unknown> | null;
  status: string;
  inputs: { node: string; entity: string | null; context: string }[];
  facts: { key: string; origin: string }[];
  /** `text`: the statutory value with its unit, null for tables. */
  parameters: { key: string; text: string | null; citation: string | null; checked: boolean }[];
  missing: string[];
  refusal: Refusal | null;
}

export interface Derivation {
  node: string;
  steps: DerivationStep[];
}

/** What the server read from a wage tax certificate; nothing of it is stored before the person agrees. */
export interface WageCertificate {
  /** Printed year, null if it is unclear. */
  year: number | null;
  employer: string | null;
  /** Null unless the address is printed without any doubt. */
  employer_address: string | null;
  employee_address: string | null;
  values: { suffix: string; line: string; label: string; value: boolean | string }[];
  unread: string[];
  /** Numbers of the lines few people have that are not certain on a picture. */
  unseen: string[];
  not_covered: { line: string; text: string }[];
}

/** What was found for one address; `chosen` is null while the person has to pick one of the places. */
export interface FoundAddress {
  places: string[];
  chosen: number | null;
}

export interface Distance {
  /** Full kilometres of the shortest road; null while a place has to be picked. */
  km: number | null;
  /** State of the place of work, for its public holidays. */
  state: string | null;
  home: FoundAddress;
  work: FoundAddress;
}

export interface DaysWorked {
  year: number;
  state: string;
  days_per_week: number;
  home_per_week: number;
  first_month: number;
  last_month: number;
  vacation: number;
  sick: number;
}

export interface DaysProposal {
  workdays: number;
  commuting_days: number;
  home_office_days: number;
}

export type DayKind = 'trip' | 'office' | 'home' | 'leave' | 'sick';

export interface CalendarDay {
  date: string;
  /** Null: the rules cannot tell, so the person is asked. */
  kind: DayKind | null;
  /** What the day is if the open entry does not matter. */
  otherwise: 'home' | 'office' | null;
  /** Index of the title in `series`. */
  series: number;
  /** Number of the place; days in a row at the same place are one journey. */
  site: number;
  /** From the first to the last entry in minutes of the day; null if only whole days are known. */
  hours?: [number, number] | null;
  /** The entries alone take more than eight hours. */
  long: boolean;
  /** The journey began before the first or goes on after the last day of the year. */
  runs_on: boolean;
}

/** What the server read from a calendar; it keeps nothing, and only the counts are stored after the person agrees. */
export interface CalendarFound {
  /** Entries nobody could read. */
  unread: number;
  series: { title: string; place: string }[];
  days: CalendarDay[];
  holidays: string[];
}

/** What one step stores, in one transaction. A fact with the value null is removed. */
export interface Changes {
  add?: { kind: Entity['kind']; id: string; label: string | null; taxpayer_id?: string; source_kind?: string; links?: { taxpayer_id: string; relation: string }[] }[];
  facts?: Record<string, boolean | string | null>;
  /** Keys of the facts that were said aloud and confirmed. */
  spoken?: string[];
  /** One line per person or employer; null removes it. */
  addresses?: Record<string, string | null>;
  remove?: string[];
  /** Entry `n` of the list whose length is the answer `key`; the ones behind it move up. */
  remove_items?: { key: string; n: number }[];
  interview?: Interview;
}
