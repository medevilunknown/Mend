// The worker downloads Python and runs the pinned Anvil compiler unchanged.
const LIMIT = 10000, PAUSE = 500;
const find = (id) => document.querySelector('#' + id);
const [source, result, state, run, examples, bench, frame, changes, share, reset] =
  ['source', 'result', 'state', 'run', 'examples', 'bench', 'map', 'changes', 'share', 'reset'].map(find);
const views = [...document.querySelectorAll('[data-view]')];
const data = await (await fetch('/assets/anvil.json')).json();
let view = 'output', worker, timer, typing, ready = false, busy = false, again = false;

for (const name of Object.keys(data.examples)) examples.add(new Option(name + '.mend', name));

// The address after # holds the view, and the program if it was shared. Browsers do not send that part to a server.
const encode = (text) => btoa(String.fromCharCode(...new TextEncoder().encode(text))).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
const decode = (text) => new TextDecoder('utf-8', { fatal: true }).decode(Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0)));
const [wanted, detail = ''] = location.hash.slice(1).split(':');
if (views.some((b) => b.dataset.view === wanted)) view = wanted;
let original = data.examples[view === 'map' ? 'broken-promise' : 'functions'];
examples.value = view === 'map' ? 'broken-promise' : 'functions';
if (Object.hasOwn(data.examples, detail)) {
  examples.value = detail;
  original = data.examples[detail];
} else if (detail) {
  try { original = decode(detail); examples.selectedIndex = -1; } catch { state.textContent = 'The program in this link is damaged, so an example is shown instead.'; }
}
source.value = original;
run.disabled = false;

function finish(message) {
  clearTimeout(timer);
  busy = false;
  run.disabled = false;
  state.textContent = message.note;
  if (message.graph) {
    result.hidden = true;
    pass({ type: 'program', graph: JSON.parse(message.graph), source: message.source });
  } else {
    // A map of the last program that compiled stays, and the reason is shown under it.
    result.hidden = false;
    result.textContent = message.text;
    result.classList.toggle('error', message.failed);
  }
  if (again) { again = false; go(); }
}
const fail = (note) => finish({ text: '', failed: true, note });

function start() {
  worker = new Worker('/assets/worker.js', { type: 'module' });
  worker.onmessage = ({ data: message }) => {
    if (message.ready) { ready = true; send(); }
    // An answer for a view that was left in the meantime is of no use.
    else if (message.view !== view) { busy = false; clearTimeout(timer); go(); }
    else finish(message);
  };
  worker.onerror = () => {
    const loaded = ready;
    stop();
    fail(loaded ? 'The compiler crashed. Try a smaller program, or run it on your computer.'
      : 'The compiler could not be loaded. Check your connection and press Run again.');
  };
  worker.postMessage({ compiler: data.compiler, library: data.library, driver: data.driver });
}

function stop() {
  worker.terminate();
  worker = undefined;
  ready = false;
}

function send() {
  state.textContent = 'Compiling…';
  timer = setTimeout(() => {
    stop();
    fail('Stopped after 10 seconds. The browser version interprets programs and is much slower than native code.');
  }, LIMIT);
  worker.postMessage({ source: source.value, view });
}

function go() {
  if (busy) { again = true; return; }
  busy = true;
  run.disabled = true;
  if (ready) return send();
  state.textContent = 'Downloading Python for the browser. This happens once and takes a few seconds.';
  start();
}

// The map is Revim's own canvas in a frame. It gets what the compiler said and never the compiler itself.
let mapReady = false, waiting;
function pass(message) {
  waiting = message;
  if (mapReady) frame.contentWindow.postMessage(message, location.origin);
}
addEventListener('message', ({ data: message, origin, source: from }) => {
  if (origin !== location.origin || from !== frame.contentWindow || message?.from !== 'revim') return;
  if (message.type === 'ready') {
    mapReady = true;
    if (waiting) pass(waiting);
  } else if (message.type === 'source') select(message.line);
  else if (message.type === 'failed') state.textContent = message.message;
  else if (message.type === 'shown') {
    changes.hidden = !message.changes;
    if (message.changes) changes.querySelector('pre').textContent = message.changes;
  }
});
find('compare').onclick = () => frame.contentWindow.postMessage({ type: 'compare' }, location.origin);

function select(line) {
  const lines = source.value.split('\n'), start = lines.slice(0, line - 1).join('\n').length + (line > 1);
  source.focus();
  source.setSelectionRange(start, start + (lines[line - 1] ?? '').length);
  source.scrollTop = Math.max(0, (line - 4) * parseFloat(getComputedStyle(source).lineHeight));
}

function choose(name) {
  view = name;
  for (const button of views) button.setAttribute('aria-pressed', String(button.dataset.view === name));
  const map = name === 'map';
  bench.classList.toggle('wide', map);
  frame.hidden = !map;
  find('origin').hidden = !map;
  if (map && !frame.src) frame.src = '/assets/revim/index.html';
  if (!map) { changes.hidden = true; result.hidden = false; }
}
for (const button of views) {
  button.onclick = () => {
    choose(button.dataset.view);
    history.replaceState(null, '', '#' + view);
    go();
  };
}
choose(view);
run.onclick = go;
examples.onchange = () => {
  source.value = original = data.examples[examples.value];
  if (view === 'map' && ready) go();
};
reset.onclick = () => { source.value = original; if (view === 'map' && ready) go(); };
share.onclick = async () => {
  history.replaceState(null, '', `#${view}:${encode(source.value)}`);
  try {
    await navigator.clipboard.writeText(location.href);
    state.textContent = 'Link copied. It holds your program.';
  } catch {
    state.textContent = 'The link is in the address bar. It holds your program.';
  }
};
source.oninput = () => {
  clearTimeout(typing);
  // The map follows what you type. The other views wait for Run.
  if (view === 'map' && ready) typing = setTimeout(go, PAUSE);
};
source.onkeydown = (event) => {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && !run.disabled) go();
};
