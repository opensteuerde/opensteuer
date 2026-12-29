// Compiles the Python files of the browser edition with the interpreter that will run them, so that no start has to.
// Usage: node compile.mjs <folder of Pyodide> <folder with stdlib/, site/ and the later parts>
import { pathToFileURL } from 'node:url';
import { join, resolve } from 'node:path';

const [core, input] = process.argv.slice(2).map((path) => resolve(path));
const { loadPyodide } = await import(pathToFileURL(join(core, 'pyodide.mjs')));
// The same at every build: the order of a set is part of the bytecode, and of the name of the folder with the reader.
const pyodide = await loadPyodide({ indexURL: core, env: { HOME: '/home/pyodide', PYTHONHASHSEED: '0' } });
pyodide.FS.mkdirTree('/build/in');
pyodide.FS.mount(pyodide.FS.filesystems.NODEFS, { root: input }, '/build/in');
const run = pyodide.runPythonAsync(`
import py_compile, sys
from pathlib import Path

root = Path("/build/in")
sys.path += [str(path) for path in root.iterdir() if path.name != "stdlib"]
from opensteuer_app.rule_data import bundled
from opensteuer_app.updates import load_all
from steuerkern.regeln import CHECKED_MARKER

# Every rule file is checked once here instead of at each start.
data = bundled()
load_all(data)
data.rules.joinpath(CHECKED_MARKER).touch()

count = 0
for path in sorted(root.rglob("*.py")):
    shown = path.relative_to(root).as_posix()
    # Beside where the source was, without a look at its date: that is how Python finds modules without source.
    try:
        py_compile.compile(path, cfile=path.with_suffix(".pyc"), dfile=shown, doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    except py_compile.PyCompileError as error:
        # The standard library holds templates that are no Python on purpose.
        print("left as it is:", shown, type(error.exc_value).__name__)
        continue
    path.unlink()
    count += 1
print(count, "modules compiled")
`);
// Only the message: Node would print the whole minified source of Pyodide around it.
await run.catch((error) => {
  console.error(error.message);
  process.exit(1);
});
