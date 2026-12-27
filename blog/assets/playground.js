// The worker downloads Python and runs the pinned Anvil compiler unchanged.
const LIMIT = 10000;
const source = document.querySelector('#source');
const result = document.querySelector('#result');
const state = document.querySelector('#state');
const run = document.querySelector('#run');
const examples = document.querySelector('#examples');
const views = [...document.querySelectorAll('[data-view]')];
const data = await (await fetch('/assets/anvil.json')).json();
let view = views.some((b) => b.dataset.view === location.hash.slice(1)) ? location.hash.slice(1) : 'output';
let worker, timer, ready = false;

for (const name of Object.keys(data.examples)) examples.add(new Option(name + '.mend', name));
examples.value = 'functions';
source.value = data.examples.functions;
examples.onchange = () => { source.value = data.examples[examples.value]; };
run.disabled = false;

function finish(text, failed, note) {
  clearTimeout(timer);
  result.textContent = text;
  result.classList.toggle('error', failed);
  state.textContent = note;
  run.disabled = false;
}

function start() {
  worker = new Worker('/assets/worker.js', { type: 'module' });
  worker.onmessage = ({ data: message }) => {
    if (message.ready) {
      ready = true;
      send();
    } else {
      finish(message.text, message.failed, message.note);
    }
  };
  worker.onerror = () => {
    const loaded = ready;
    stop();
    finish('', true, loaded ? 'The compiler crashed. Try a smaller program, or run it on your computer.'
      : 'The compiler could not be loaded. Check your connection and press Run again.');
  };
  worker.postMessage({ compiler: data.compiler });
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
    finish('', true, 'Stopped after 10 seconds. The browser version interprets programs and is much slower than native code.');
  }, LIMIT);
  worker.postMessage({ source: source.value, view });
}

function go() {
  run.disabled = true;
  if (ready) return send();
  state.textContent = 'Downloading Python for the browser. This happens once and takes a few seconds.';
  start();
}

function choose(name) {
  view = name;
  for (const button of views) button.setAttribute('aria-pressed', String(button.dataset.view === name));
}
for (const button of views) {
  button.onclick = () => {
    choose(button.dataset.view);
    history.replaceState(null, '', '#' + view);
    if (!run.disabled) go();
  };
}
choose(view);
run.onclick = go;
source.onkeydown = (event) => {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && !run.disabled) go();
};
