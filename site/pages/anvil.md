---
url: /anvil/
title: The Anvil compiler
description: What the Anvil compiler does today, how to use it and how it is tested.
---
# Anvil

<p class="lead">Anvil checks a Mend program, turns it into a small typed representation and hands C to your system’s compiler. You can stop at any stage and look at the result.</p>

<div class="diagram" tabindex="0"><img src="/brand/anvil-pipeline.svg" alt="Source becomes a syntax tree, checked types, IR and C11. The interpreter runs the checked tree, the C becomes a native program, and both must print the same bytes. The first three stages exist in Python and Rust."></div>

```sh
git clone https://github.com/medevilunknown/ANVIL.git
cd ANVIL
python3 compiler/anvil.py run examples/primes.mend
```

| Command | What you get |
| --- | --- |
| `check` | Errors with the source line and a stable code |
| `interpret` | Program output without a C compiler |
| `emit-ast` | The syntax tree as JSON |
| `emit-ir` | The typed representation, as text or JSON |
| `emit-c` | The generated C11 |
| `build`, `run` | A native executable |

[See the stages in your browser](/playground/#ir) · [Read the architecture](/anvil/architecture/) · [Source on GitHub](https://github.com/medevilunknown/ANVIL)

## How we check it

Each program in the test corpus runs four ways: in an interpreter, and as native code with three different build settings. All four must print the same bytes. A generator also writes random programs and compares the interpreter with native code. 150 of them agreed on 27 December 2026.

The lexer, parser and type checker also exist in Rust. They must produce exactly the same trees, types and errors as the Python version. They are the first half of a faster compiler and are not used to build programs yet. [How the port is tested](/two-checkers.html)

## Limits

- One error at a time
- macOS and Linux only
- No optimizer of its own. The C compiler does that work
- C is the only backend

[Status in detail](https://github.com/medevilunknown/ANVIL/blob/main/docs/STATUS.md) · [Compiler speed](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)
