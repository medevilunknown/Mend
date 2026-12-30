import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs';

let execute;

self.onmessage = async ({ data }) => {
  if (data.compiler) {
    const python = await loadPyodide();
    for (const folder of ['compiler', 'library']) {
      const path = '/home/pyodide/' + (folder === 'library' ? 'lib' : folder);
      python.FS.mkdirTree(path);
      for (const [name, text] of Object.entries(data[folder])) python.FS.writeFile(path + '/' + name, text);
    }
    python.runPython("import sys\nif '/home/pyodide' not in sys.path: sys.path.insert(0, '/home/pyodide')");
    python.runPython(data.driver);
    execute = python.globals.get('execute');
    self.postMessage({ ready: true });
    return;
  }
  const answer = execute(data.source, data.view);
  const [text, failed, note, graph] = answer.toJs();
  answer.destroy();
  self.postMessage({ text, failed, note, graph, view: data.view, source: data.source });
};
// A failed download should reach the page as an error event.
self.onunhandledrejection = (event) => { throw event.reason; };
