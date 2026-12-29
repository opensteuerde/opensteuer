// Somebody loads a backup of the whole device where the overview takes the file of one year. The page about this device is the
// one that can open it, so the file goes there. Kept in memory only, never in the history of the browser.

const FIRST_LINE = 'opensteuer-backup\n';
let waiting: File | null = null;

export const isBackup = async (file: File) => (await file.slice(0, FIRST_LINE.length).text()) === FIRST_LINE;

export function handOver(file: File) {
  waiting = file;
}

export function takeOver(): File | null {
  const file = waiting;
  waiting = null;
  return file;
}
