import { rmSync } from 'node:fs';

/** Removes the temporary directory (database, traces) of the run. */
export default function teardown(): void {
  const dir = process.env.E2E_DATABASE_DIR;
  if (dir) rmSync(dir, { recursive: true, force: true });
}
