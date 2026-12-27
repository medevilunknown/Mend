---
url: /anvil/
title: The Anvil compiler
description: What the Anvil compiler does today, how to use it and how it is tested.
---
# Anvil

<p class="lead">Anvil checks a Mend program, turns it into a small typed representation and hands C to your system’s compiler. You can stop at any stage and look at the result.</p>

<div class="diagram" tabindex="0"><img src="/brand/anvil-pipeline.svg" alt="Source becomes a syntax tree, checked types, IR and C11. The interpreter runs the checked tree, the C becomes a native program, and both must print the same bytes. Every stage exists in Python and Rust."></div>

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

## Two versions

Anvil exists in Python and in Rust. The Python version runs without a build step, so it is the one Mend includes and the one this site’s playground uses. The Rust version is faster and has to give the same errors, types and C, byte for byte. [How that is tested](/two-checkers.html)

From source to C, including starting the process, on an Apple M2:

| Lines | Python | Rust |
| ---: | ---: | ---: |
| 252 | 49.3 ms | 3.2 ms |
| 10,002 | 196.1 ms | 25.8 ms |

Your system’s C compiler then takes about 500 ms for the larger file, whichever version you use. There are no ready-made downloads yet. To [build the Rust version](https://github.com/medevilunknown/ANVIL#the-rust-version) you need Rust installed.

## Limits

- One error at a time ([issue 7](https://github.com/medevilunknown/ANVIL/issues/7))
- Recursion that is too deep crashes without a message ([issue 6](https://github.com/medevilunknown/ANVIL/issues/6))
- macOS and Linux only. Windows is [untested](https://github.com/medevilunknown/ANVIL/issues/11)
- No optimizer of its own. The C compiler does that work
- C is the only backend

[Status in detail](https://github.com/medevilunknown/ANVIL/blob/main/docs/STATUS.md) · [Compiler speed](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)
