---
url: /playground/
title: Playground
description: Run Mend in your browser and inspect what the Anvil compiler produces.
scripts: playground.js
---
# Playground

<p class="lead">Run a program. Then look at what the compiler made of it, or open its map and watch it change while you type.</p>

<div class="workbench" id="bench"><div><div class="tools"><button type="button" id="run" class="primary" disabled>Run</button><label>Example <select id="examples"></select></label><button type="button" id="reset">Reset</button><button type="button" id="share">Copy link</button></div><textarea id="source" aria-label="Mend source" spellcheck="false" autocapitalize="off" autocomplete="off"></textarea></div><div><div class="tools" role="group" aria-label="Show"><button type="button" data-view="output" aria-pressed="true">Output</button><button type="button" data-view="map" aria-pressed="false">Map</button><button type="button" data-view="effects" aria-pressed="false">Effects</button><button type="button" data-view="tree" aria-pressed="false">Tree</button><button type="button" data-view="ir" aria-pressed="false">IR</button><button type="button" data-view="c" aria-pressed="false">C</button></div><iframe id="map" title="Map of the program, drawn by Revim" hidden></iframe><p id="origin" class="origin" hidden><b>Live compiler data.</b> Everything on this map comes from Anvil. Double-click a function to go to its line.</p><pre id="result" tabindex="0" aria-label="Result"></pre></div></div>

<p id="state" role="status">Press Run to download the compiler. Your code stays in this browser.</p>

<section id="changes" class="changes" aria-live="polite" hidden><h2>What your last change does</h2><pre></pre><div class="tools"><button type="button" id="compare">Mark it on the map</button></div></section>

<noscript><p>The playground needs JavaScript. You can also <a href="/mend/learn/">run Mend on your computer</a>.</p></noscript>

## What is running?

The unmodified Anvil compiler that Mend’s repository pins. It is written in Python, so the first run downloads [Pyodide](https://pyodide.org), a build of Python for browsers, from the jsDelivr network. Your program is compiled and run on your own device.

Programs run in Anvil’s reference interpreter here, not as native code, and stop after ten seconds or 150 nested calls. Timing in this page says nothing about Mend’s speed. See [benchmarks](/benchmarks/) for that.

## What does the map show?

One card for each function and one line for each call. The map is drawn by [Revim](https://github.com/medevilunknown/revim), which gets its facts from Anvil and does not guess them from the text.

A function can start with a promise such as `@deny(io)`, which means that it never prints, not even through the functions it calls. If that is not true, its card turns red, and the cards on the way to the cause get a dashed frame. Select a card to read why. The [broken promise example](/playground/#map) starts that way.

The map follows your typing. When a program does not compile, the last map that worked stays, with the error under it.

New to the representation in the IR tab? [How Anvil works](/anvil/architecture/) walks through it.
