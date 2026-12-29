import { call } from '../api';

export interface Note {
  year: number | null;
  text: string;
}

export interface ChangedCase {
  id: number;
  year: number;
  people: string[];
  before: string | null;
  after: string | null;
}

export interface Updates {
  version: string;
  years: number[];
  notes: Note[];
  previous: string | null;
  server: boolean;
  checked_at: string | null;
  program_too_old: boolean;
  offer: { version: string; notes: Note[]; changed: ChangedCase[] } | null;
}

export const updates = {
  state: () => call<Updates>('/updates'),
  check: () => call<Updates>('/updates/check', { method: 'POST' }),
  file: (file: File) => call<Updates>('/updates/file', { method: 'POST', body: file }, 'application/zip'),
  switch: (version: string) => call<Updates>('/updates/switch', { method: 'POST', body: JSON.stringify({ version }) }),
};

/** "2026.12.22" or "2026.12.22.1" -> "22.12.2026" */
export function versionDate(version: string): string {
  const [year, month, day] = version.split('.');
  return `${day}.${month}.${year}`;
}
