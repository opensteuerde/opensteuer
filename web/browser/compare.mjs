// Runs compared.py in the built runtime of the browser edition.
// Usage: node compare.mjs <cases.json> <out.json>; called by scripts/browser-compare.py
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { startRuntime } from './start-node.mjs';

const [input, output] = process.argv.slice(2);
try {
  const { pyodide } = await startRuntime();
  pyodide.globals.set('source', readFileSync(join(import.meta.dirname, 'compared.py'), 'utf8'));
  pyodide.globals.set('cases', readFileSync(input, 'utf8'));
  const found = await pyodide.runPythonAsync(`
import json, sys
import opensteuer_start
exec(compile(source, "compared.py", "exec"))
json.dumps({"python": sys.version.split()[0], "lines": await compared(json.loads(cases))})
`);
  writeFileSync(output, found);
} catch (error) {
  // Only the message: Node would print the whole minified source of Pyodide around it.
  console.error(error.message);
  process.exit(1);
}
