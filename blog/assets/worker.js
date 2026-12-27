import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs';

const DRIVER = `
from compiler import checker, emit_c, interpreter, ir, lowering, parsing
from compiler.source import Diagnostic, Source

# WebAssembly has a small stack. Deeper calls would crash Python itself.
interpreter.MAX_CALLS = 150

def execute(text, view):
    out = bytearray()
    def shown():
        return out.decode('utf8', 'replace')
    try:
        program = checker.check(parsing.parse(Source('playground.mend', text.encode('utf8'))))
        if view == 'output':
            # Threads are unavailable here, so call the interpreter directly.
            interpreter.Interpreter(program, out.extend).call('main', [])
            return shown(), False, 'Finished with status 0'
        module = lowering.lower(program)
        ir.validate(module)
        return (ir.to_text(module) if view == 'ir' else emit_c.emit(module)), False, 'Compiled'
    except Diagnostic as error:
        return error.render(), True, 'Rejected by the compiler'
    except interpreter.Trap as trap:
        return shown() + str(trap), True, 'Stopped with status 101'
    except (interpreter.LimitReached, RecursionError):
        return shown(), True, 'Too many nested calls for the browser interpreter'
`;
let execute;

self.onmessage = async ({ data }) => {
  if (data.compiler) {
    const python = await loadPyodide();
    python.FS.mkdirTree('/home/pyodide/compiler');
    for (const [name, text] of Object.entries(data.compiler)) {
      python.FS.writeFile('/home/pyodide/compiler/' + name, text);
    }
    python.runPython("import sys\nif '/home/pyodide' not in sys.path: sys.path.insert(0, '/home/pyodide')");
    python.runPython(DRIVER);
    execute = python.globals.get('execute');
    self.postMessage({ ready: true });
    return;
  }
  const answer = execute(data.source, data.view);
  const [text, failed, note] = answer.toJs();
  answer.destroy();
  self.postMessage({ text, failed, note });
};
// A failed download should reach the page as an error event.
self.onunhandledrejection = (event) => { throw event.reason; };
