<picture>
  <source media="(prefers-color-scheme: dark)" srcset="blog/brand/mend-white.svg">
  <img alt="Mend" width="320" src="blog/brand/mend-ink.svg">
</picture>

An experimental programming language for making hidden allocations, waits and data transfers visible in performance-sensitive code.

**[Read Mend Build Notes](https://mend-build-notes.rohitkumargond129.chatgpt.site)** · [Reproduce experiment 001](experiments/001) · [Report a replication](https://github.com/medevilunknown/Mend/issues/new?template=replication.md)

## What works today

The first reproducible experiment runs in C. Mend is in the research stage. There is no released compiler or installable CLI yet. Mend source files use **`.mend`**. See [main.mend](examples/main.mend) for a syntax sketch and the [brand kit](blog/brand) for logos and icons.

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
