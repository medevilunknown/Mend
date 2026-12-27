---
url: /playground/
title: Playground
description: Run Mend in your browser and inspect what the Anvil compiler produces.
scripts: playground.js
---
# Playground

<p class="lead">Run a program, then look at Anvil’s representation of it and the C it generates.</p>

<div class="workbench"><div><div class="tools"><button type="button" id="run" class="primary" disabled>Run</button><label>Example <select id="examples"></select></label></div><textarea id="source" aria-label="Mend source" spellcheck="false" autocapitalize="off" autocomplete="off"></textarea></div><div><div class="tools" role="group" aria-label="Show"><button type="button" data-view="output" aria-pressed="true">Output</button><button type="button" data-view="ir" aria-pressed="false">IR</button><button type="button" data-view="c" aria-pressed="false">C</button></div><pre id="result" tabindex="0" aria-label="Result"></pre></div></div>

<p id="state" role="status">Press Run to download the compiler. Your code stays in this browser.</p>

<noscript><p>The playground needs JavaScript. You can also <a href="/mend/learn/">run Mend on your computer</a>.</p></noscript>

## What is running?

The unmodified Anvil compiler that Mend’s repository pins. It is written in Python, so the first run downloads [Pyodide](https://pyodide.org), a build of Python for browsers, from the jsDelivr network. Your program is compiled and run on your own device.

Programs run in Anvil’s reference interpreter here, not as native code, and stop after ten seconds or 150 nested calls. Timing in this page says nothing about Mend’s speed. See [benchmarks](/benchmarks/) for that.

New to the representation in the IR tab? [How Anvil works](/anvil/architecture/) walks through it.
