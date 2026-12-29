// What the server says about the crypto of one person, see docs/app/e5a-crypto-import.md. Quantities and amounts
// are decimal strings.

import { call, send } from '../api';
import type { FactView } from '../types';

export interface CryptoFile {
  id: string;
  name: string;
  reader: 'template' | 'trade_republic' | 'kraken' | 'prices';
  provider: string;
  events: number;
  /** Movements another file had brought already. */
  known: number;
  ignored: number;
  rejected: { row: number; reason: string; text: string }[];
  notes: string[];
  accepted: boolean;
  coin: string | null;
}

export type MovementKind = 'buy' | 'sell' | 'swap' | 'spend' | 'coin_fee' | 'gift' | 'staking' | 'lending' | 'airdrop' | 'transfer_out' | 'transfer_in';

export interface Movement {
  event: string;
  kind: MovementKind;
  day: string;
  wallet: string;
  coin: string;
  quantity: string;
  into: [string, string] | null;
  price_day: string;
  typed: string | null;
}

export interface CoinSale extends Movement {
  state: 'free' | 'taxable' | 'part' | 'open';
  taxable_quantity: string;
  /** Purchase days of the coins held longest and shortest. */
  bought: (string | null)[];
  proceeds: string | null;
  cost: string | null;
  gain: string | null;
  price_from: 'typed' | 'file' | 'prices' | 'none';
}

export interface Coin {
  coin: string;
  bought: string;
  received: string;
  rewards: string;
  sold: string;
  gain: string | null;
  sales: CoinSale[];
}

export interface Holding {
  coin: string;
  wallet: string;
  acquired: string | null;
  quantity: string;
  free_from: string | null;
}

export interface Limit {
  net: string;
  limit: string;
  /** What is taxed of it; null if the tax return cannot say it yet. */
  taxable: string | null;
  refusal: string | null;
}

export type QuestionKind = 'files' | 'airdrops' | 'purposes' | 'origins' | 'purchases' | 'values';

export interface CryptoView {
  files: CryptoFile[];
  questions: { files: string[]; move_order: boolean } & Record<Exclude<QuestionKind, 'files'>, Movement[]>;
  /** How many answers `clear` would take back. */
  answered: number;
  coins: Coin[];
  holdings: Holding[];
  last_day: string | null;
  method: 'average' | 'fifo';
  /** Gain minus loss with each of the two permitted methods. */
  methods: Record<'average' | 'fifo', string | null>;
  /** Null while questions are open. */
  taking: Record<string, { crypto: string; others: string; stored: string | null; ask: boolean; done: boolean }> | null;
  limits: { sales: Limit; rewards: Limit } | null;
}

export interface CryptoAnswers {
  /** Takes back everything said before. */
  clear?: boolean;
  values?: Record<string, string>;
  purposes?: Record<string, 'own' | 'gift' | 'paid'>;
  airdrops?: Record<string, boolean>;
  origins?: Record<string, { own?: boolean; acquired?: string; cost?: string }>;
  purchases?: { wallet: string; coin: string; quantity: string; acquired: string; cost: string }[];
  accept_files?: string[];
  method?: 'average' | 'fifo';
  move_order?: 'oldest' | 'newest';
}

const base = (id: number, person: string) => `/assessments/${id}/crypto/${person}`;

export const cryptoApi = {
  view: (id: number, person: string) => call<CryptoView>(base(id, person)),
  /** The server keeps the movements and the name of the file, not the file. */
  addFile: (id: number, person: string, file: File) =>
    call<CryptoView>(`${base(id, person)}/files?name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file }, 'application/octet-stream'),
  removeFile: (id: number, person: string, file: string) => call<CryptoView>(`${base(id, person)}/files/${file}`, { method: 'DELETE' }),
  answer: (id: number, person: string, answers: CryptoAnswers) => call<CryptoView>(`${base(id, person)}/answers`, send('POST', answers)),
  /** Writes the sums into the questions of the tax return. */
  take: (id: number, person: string, others: Record<string, string>) => call<{ crypto: CryptoView; facts: FactView[] }>(`${base(id, person)}/take`, send('POST', { others })),
};

export const TEMPLATE_PATH = '/crypto/template.csv';
