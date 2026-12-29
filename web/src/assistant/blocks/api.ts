// What the blocks ask while they are used. No model is involved and nothing is stored.

import { call, send } from '../../api';
import type { ResultBlock } from './types';

export interface Tried {
  /** Null: no result with this value. */
  then: string | null;
  difference: string | null;
}

export const tryValue = (assessment_id: number, key: string, value: string, signal: AbortSignal) =>
  call<Tried>('/assistant/try', { ...send('POST', { assessment_id, key, value }), signal });

export const fetchResult = (id: number) => call<{ block: ResultBlock | null }>(`/assistant/result?assessment_id=${id}`);
