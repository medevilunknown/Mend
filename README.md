<picture>
  <source media="(prefers-color-scheme: dark)" srcset="blog/brand/mend-white.svg">
  <img alt="Mend" width="320" src="blog/brand/mend-ink.svg">
</picture>

An experimental programming language for making hidden allocations, waits and data transfers visible in performance-sensitive code.

**[Read Mend Build Notes](https://mend-build-notes.rohitkumargond129.chatgpt.site)** · [Reproduce experiment 001](experiments/001) · [Report a replication](https://github.com/medevilunknown/Mend/issues/new?template=replication.md)

## Start with Anvil

<img src="blog/brand/anvil-icon.svg" width="80" alt="Anvil compiler">

**[Anvil](https://github.com/medevilunknown/ANVIL)** now has its own compiler repository. This checkout includes a [pinned bootstrap](https://github.com/medevilunknown/ANVIL/commit/6e172b278bc3bf039da845570ec569d967f2372f6d1123898612f055343e6119) so you can run Mend without a second clone. It supports one main function, immutable string bindings and print calls. Try [greeting.mend](examples/greeting.mend). Use Python 3.9+ and a C11 compiler on macOS or Linux. Resource checking and the planned Rust frontend remain future work.

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
python3 compiler/anvil.py check examples/main.mend
python3 compiler/anvil.py run examples/main.mend
python3 compiler/anvil.py build examples/main.mend
./build/main
python3 -m unittest discover -s tests
```

Expect `Hello, Mend!` from each execution. Open the repository folder in VS Code and use **Run Build Task** (Cmd+Shift+B on Mac) for the example. See [agent instructions](AGENTS.md), [the icon sheet](blog/brand/overview.svg) and [Anvil vectors](blog/brand/anvil.svg).



## Experiments

| Study | Question | Evidence |
| --- | --- | --- |
| [001 · Where did 16 MiB go?](experiments/001) | Why did removing a temporary array save 16 MiB of peak RAM while shrinking the executable by 32 bytes? | [30 Linux runs](experiments/001/results.csv) |
| 002 · The hidden allocation | Can we detect a temporary allocation added inside a helper before it reaches a game loop? | Planned |

## How we work

1. Rebuild a small piece of a real application. Write down the expected output and the cost we want to change.
2. Compare against an existing implementation. Keep the workload and quality fixed.
3. Publish code, toolchain, raw runs, limitations and a plain-language explanation. Retain failed experiments and corrections.
4. Invite independent runs. Keep the original CSV intact and add replications separately with the revision and machine configuration.
5. Decide what belongs in the compiler, what a library can handle and what needs more evidence.

For the first prototype we want one checked function callable from an existing game. An opaque dependency should be reported as unknown. The compiler should explain the call path responsible for each violation.

## Contribute

Open an issue with a counterexample, a reproduction or an application you want tested. For a code change, include a correctness check and instructions to reproduce the result. Remove private paths and identifiers from logs.

The static journal source lives in [blog](blog). The companion source and recorded data live in [experiments](experiments).
