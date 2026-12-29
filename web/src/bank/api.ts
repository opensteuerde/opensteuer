import { call, send } from '../api';
import type { FactView } from '../types';

/** One line of the certificate with its printed name. `zeile`: the line of the Anlage KAP printed beside it. */
export interface PrintedLine {
  name: string;
  zeile: string | null;
  amount: string | null;
}

export interface ReadCertificate {
  year: number | null;
  /** Why it cannot be taken, as a code; see `texts.ts`. */
  blocked: string | null;
  issuer: string | null;
  holders: string[];
  period: string | null;
  part: [number, number] | null;
  unread: PrintedLine[];
  /** Printed lines with an amount nobody knows. */
  unknown: string[];
  notes: string[];
  /** The questions that get an amount, with the lines it is made of. */
  fields: { suffix: string; label: string; value: string; parts: (PrintedLine & { minus: boolean })[] }[];
  aside: (PrintedLine & { text: string })[];
  attention: (PrintedLine & { text: string })[];
  /** What is sent back to confirm it. */
  certificate: unknown;
  /** Suggested person, or both spouses. */
  owner: string;
  /** Amounts by person that were typed in before. */
  typed: Record<string, { label: string; value: string }[]>;
}

export interface BankCertificate {
  id: string;
  issuer: string;
  period: string | null;
  part: [number, number] | null;
  /** Null if it belongs to both spouses. */
  owner: string | null;
  /** What it added, by question. */
  shares: Record<string, string>;
  /** Lines without a question, still to be looked at. */
  attention: (PrintedLine & { text: string })[];
}

export interface Taken {
  certificates: BankCertificate[];
  facts: FactView[];
}

export const BOTH = 'both';

const base = (id: number) => `/assessments/${id}/bank-certificates`;

export const bankApi = {
  list: (id: number) => call<BankCertificate[]>(base(id)),
  /** Stores nothing. */
  read: (id: number, person: string, file: File) =>
    call<ReadCertificate>(`${base(id)}/read?person=${encodeURIComponent(person)}`, { method: 'POST', body: file }, 'application/octet-stream'),
  take: (id: number, certificate: unknown, owner: string, existing: 'add' | 'replace' | null) => call<Taken>(base(id), send('POST', { certificate, owner, existing })),
  remove: (id: number, certificate: string) => call<Taken & { kept: string[] }>(`${base(id)}/${certificate}`, { method: 'DELETE' }),
};
