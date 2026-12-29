// The backup file: one line that says what it is, one line of JSON about the protection, then the content (a zip file). With a
// password the content is encrypted and everything before it is authenticated as well; without one a checksum shows damage.

const MAGIC = 'opensteuer-backup';
const FORMAT = 1;
/** OWASP asks for 600,000 with SHA-256 (Password Storage Cheat Sheet); about a second on a phone. */
const ITERATIONS = 1_000_000;
/** A foreign file must neither weaken the key nor keep the browser busy for minutes. */
const ALLOWED_ITERATIONS = [600_000, 10_000_000] as const;
const MAX_HEAD = 2_000;
export const MAX_FILE_BYTES = 100_000_000;

type Bytes = Uint8Array<ArrayBuffer>;

interface Head {
  format: number;
  created: string;
  sha256?: string;
  key?: { kdf: 'PBKDF2-SHA-256'; iterations: number; salt: string };
  cipher?: { name: 'AES-256-GCM'; iv: string };
}

export type BackupProblem = 'not_ours' | 'newer' | 'damaged' | 'password_needed' | 'wrong_password';

export class BackupError extends Error {
  constructor(readonly problem: BackupProblem) {
    super(problem);
  }
}

const base64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
const fromBase64 = (text: string): Bytes => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const checksum = async (content: Bytes) => base64(new Uint8Array(await crypto.subtle.digest('SHA-256', content)));

async function keyOf(password: string, salt: Bytes, iterations: number, use: KeyUsage) {
  // The same letters can be typed in two ways on different devices; NFC makes them equal.
  const secret = await crypto.subtle.importKey('raw', new TextEncoder().encode(password.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations }, secret, { name: 'AES-GCM', length: 256 }, false, [use]);
}

const headBytes = (head: Head): Bytes => new TextEncoder().encode(`${MAGIC}\n${JSON.stringify(head)}\n`);

export async function seal(content: Bytes, password: string): Promise<Blob> {
  const created = new Date().toISOString();
  if (!password) {
    return new Blob([headBytes({ format: FORMAT, created, sha256: await checksum(content) }), content]);
  }
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const head = headBytes({
    format: FORMAT,
    created,
    key: { kdf: 'PBKDF2-SHA-256', iterations: ITERATIONS, salt: base64(salt) },
    cipher: { name: 'AES-256-GCM', iv: base64(iv) },
  });
  const key = await keyOf(password, salt, ITERATIONS, 'encrypt');
  return new Blob([head, await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: head }, key, content)]);
}

/** The content of a backup file. `password` null: not asked for yet. */
export async function unseal(file: Bytes, password: string | null): Promise<Bytes> {
  const first = file.indexOf(10);
  const second = file.subarray(0, MAX_HEAD).indexOf(10, first + 1);
  if (new TextDecoder().decode(file.subarray(0, Math.max(0, Math.min(first, 40)))) !== MAGIC || second < 0) throw new BackupError('not_ours');
  const text = file.slice(0, second + 1);
  const content = file.slice(second + 1);
  let head: Head;
  try {
    head = JSON.parse(new TextDecoder().decode(file.subarray(first + 1, second))) as Head;
  } catch {
    throw new BackupError('damaged');
  }
  if (head.format !== FORMAT) throw new BackupError(head.format > FORMAT ? 'newer' : 'damaged');
  if (!head.key || !head.cipher) {
    if (head.sha256 !== (await checksum(content))) throw new BackupError('damaged');
    return content;
  }
  const { iterations, salt } = head.key;
  if (!(iterations >= ALLOWED_ITERATIONS[0] && iterations <= ALLOWED_ITERATIONS[1])) throw new BackupError('damaged');
  if (password === null) throw new BackupError('password_needed');
  const key = await keyOf(password, fromBase64(salt), iterations, 'decrypt');
  try {
    return new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: fromBase64(head.cipher.iv), additionalData: text }, key, content));
  } catch {
    // The cipher cannot tell a wrong password from a damaged file.
    throw new BackupError('wrong_password');
  }
}
