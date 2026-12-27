<picture>
  <source media="(prefers-color-scheme: dark)" srcset="blog/brand/mend-white.svg">
  <img alt="Mend" width="320" src="blog/brand/mend-ink.svg">
</picture>

An experimental programming language for making hidden allocations, waits and data transfers visible in performance-sensitive code.

**[Read Mend Build Notes](https://mend-build-notes.rohitkumargond129.chatgpt.site)** · [Reproduce experiment 001](experiments/001) · [Report a replication](https://github.com/medevilunknown/Mend/issues/new?template=replication.md)

## Start with Anvil

<img src="blog/brand/anvil-icon.svg" width="80" alt="Anvil compiler">

**[Anvil](https://github.com/medevilunknown/ANVIL)** now has its own compiler repository. This checkout includes a [pinned bootstrap](https://github.com/medevilunknown/ANVIL/commit/110d575c2c2a8d3c2b7067729d7e81e18eca123dcbed632d02f0a843dbf1e270) so you can run Mend without a second clone. Mend has functions, recursion, `if`, `while`, `let mut`, and `i64`, `bool` and `str` values. Overflow stops the program. The [specification](docs/SPEC.md) has the rules and [status](docs/STATUS.md) lists what is missing. Use Python 3.9+ and a C11 compiler on macOS or Linux.

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
python3 compiler/anvil.py check examples/main.mend
python3 compiler/anvil.py run examples/main.mend
python3 compiler/anvil.py build examples/main.mend
./build/main
python3 compiler/anvil.py run examples/primes.mend
python3 -m unittest discover -s tests
```

Expect `Hello, Mend!` from the first two executions and 168 primes from the last. Open the repository folder in VS Code and use **Run Build Task** (Cmd+Shift+B on Mac) for the example. For syntax highlighting, install the [VS Code extension](editors/vscode). See [agent instructions](AGENTS.md), [the icon sheet](blog/brand/overview.svg) and [Anvil vectors](blog/brand/anvil.svg).



## Experiments

| Study | Question | Evidence |
| --- | --- | --- |
| [001 · Where did 16 MiB go?](experiments/001) | Why did removing a temporary array save 16 MiB of peak RAM while shrinking the executable by 32 bytes? | [30 Linux runs](experiments/001/results.csv) |
| [002 · The hidden allocation](experiments/002) | Can we detect a temporary allocation added inside a helper before it reaches a game loop? | [Prototype for C, compared with clang and counted allocations](experiments/002/results.csv) |

[Mend Bench](bench) compares Mend programs with C. [Results and limits](docs/BENCHMARKS.md).

## Documentation

[Specification](docs/SPEC.md) · [Status](docs/STATUS.md) · [Roadmap](docs/ROADMAP.md) · [RFCs](docs/rfcs) · [Decisions](docs/DECISIONS.md) · [Research index](docs/RESEARCH.md) · [How Mend and Anvil fit together](docs/ARCHITECTURE.md)

## How we work

1. Rebuild a small piece of a real application. Write down the expected output and the cost we want to change.
2. Compare against an existing implementation. Keep the workload and quality fixed.
3. Publish code, toolchain, raw runs, limitations and a plain-language explanation. Retain failed experiments and corrections.
4. Invite independent runs. Keep the original CSV intact and add replications separately with the revision and machine configuration.
5. Decide what belongs in the compiler, what a library can handle and what needs more evidence.

For the first prototype we want one checked function callable from an existing game. An opaque dependency should be reported as unknown. The compiler should explain the call path responsible for each violation.

## Contribute

Open an issue with a counterexample, a reproduction or an application you want tested. For a code change, include a correctness check and instructions to reproduce the result. Remove private paths and identifiers from logs.

The website is served from [blog](blog). Its page sources are in [site](site). The companion source and recorded data live in [experiments](experiments).
