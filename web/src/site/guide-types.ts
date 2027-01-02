import type { PersonName } from '../ui';
import type { ThingName } from '../ui/Thing';
import type { CalculatorName } from './calculators';

/** `[Wort](/adresse/)` is a link, `{name}` a figure (figures.ts). */
export type Text = string;

export type Block = {
  title: Text;
  /** Makes a card of it, with this picture on this tab. */
  card?: [picture: ThingName, tab: string];
  text?: Text[];
  list?: Text[];
  /** Numbered, each with a short name. */
  steps?: Array<[name: Text, text: Text]>;
  table?: { head: Text[]; rows: Text[][] };
  /** Commands to copy, each with what it does. */
  code?: Array<[name: Text, command: string]>;
};

export type Page = {
  path: string;
  /** Register tab and picture (docs/app/design.md). */
  tab: string;
  thing: ThingName;
  /** Somebody from this group instead of the thing. */
  person?: PersonName;
  /** Name in lists and in the path above the heading. */
  name: string;
  /** Title of the window and of a search result. */
  title: Text;
  description: Text;
  heading: string;
  /** Answers the question of the heading in at most two sentences. */
  answer: Text;
  blocks: Block[];
  questions?: Array<[question: Text, answer: Text]>;
};

export type Guide = Omit<Page, 'path'> & {
  slug: string;
  /** Worked out by the engine; the last line is the result. */
  example?: { title: Text; rows: Array<[Text, Text]>; result: [Text, Text]; text: Text };
  calculator?: CalculatorName;
  sources: Array<[name: string, address: string]>;
  related: string[];
  /** The day somebody last compared the whole page with its sources. */
  checked: string;
};

const LAW = 'https://www.gesetze-im-internet.de';
/** `law('estg', '9')` is the official text of § 9 EStG. */
export const law = (act: 'estg' | 'estdv_1955' | 'ao_1977' | 'bukg_1990', section: string): [string, string] => [
  `§\u00a0${section} ${{ estg: 'EStG', estdv_1955: 'EStDV', ao_1977: 'AO', bukg_1990: 'BUKG' }[act]}`,
  `${LAW}/${act}/__${section}.html`,
];
