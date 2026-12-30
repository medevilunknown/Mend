# Purpose, end goal and scorecard

## Purpose

Software wastes memory, time and energy in places its authors cannot see. A helper starts to allocate, a check runs a billion times for nothing, a request waits on a lock. The code looks the same and the tests pass.

Mend exists to make those costs visible and to let a programmer rule them out. Its founding question: how much more useful work can the hardware people already own do?

## End goal

A general systems language in which you can state what a piece of code may cost, and the compiler either shows that it holds or shows why it does not.

It is reached when all of this is true:

1. A real program that people use is written in Mend, next to an existing version in another language.
2. Its important functions have contracts, and the build fails when a change breaks one.
3. It is memory safe, and no contract result has been found wrong for a year.
4. It does the same work as the existing version with measurably less memory, time or energy. Losses are published too.
5. Someone outside the project maintains it.

We do not aim to win every benchmark or to have the longest list of features.

## Scorecard

This one is about goals. For measurements, see [Mend next to C, Rust, Python and Blood](SCORECARD.md).

[Blood](BLOOD-STUDY.md) promises much of what a new language should offer, so its [README](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/README.md) is a fair list to work through. We have not tested these claims. For each one, this is Mend's version, the evidence it will need, and where it stands. A row counts as done only when its evidence is in the repository.

| Blood says | Mend's version | Evidence needed | Today |
| --- | --- | --- | --- |
| Memory safety without a garbage collector or lifetime parameters | The same, with an independent check of the compiler's answers | Corpus of accepted and refused programs, and fuzzing with a memory checker | Every array index is checked. Arrays made with `new` have one owner, a variable or a structure, and are freed by the compiler. A [separate check](https://github.com/medevilunknown/ANVIL/blob/main/compiler/ownership.py) follows every path, and generated programs run with AddressSanitizer. No lists, trees or references that can be kept |
| Functions list the services they use | Functions can also promise what they never do | Every contract result compared with real runs | Works for printing, checked arithmetic, recursion, copies, and making and freeing arrays. [Anvil](https://github.com/medevilunknown/ANVIL/blob/main/tests/test_effects.py) compares the claims with test runs, and those about memory with what the allocator saw. Nothing about waiting yet |
| Fast | As fast as C that does the same checks, then faster by proving checks unnecessary | Mend Bench with raw runs | Within 5% of checked C and checked Rust on four of [five small loops](SCORECARD.md#speed), and faster on the fifth by luck. Against plain C, 30% to 56% slower on three with clang and 3 times slower on one with gcc |
| Checks a one-line change in 0.2 s, in 3.6 million lines | Check fast enough to run on every key press | Time against file size, published with the method | Rust version: 10,002 lines to C in 25.8 ms. Nothing is reused between runs |
| Property tests with shrinking and replay | `mendlang test` with the same | Each failure repeats from its printed token | Anvil has generated tests for itself. Nothing for users |
| Model checking | Later, if a user needs it | | Not planned |
| Structured concurrency | Waiting as an effect, so a contract can rule it out | Needs an RFC | Not started |
| Compile-time code generation | Only if a real program needs it | | Not planned |
| Batteries included | A small standard library, then packages | Each part used by a real program | Started: [functions for fractions](../lib), used by [`classify`](../apps/classify) |
| Small WebAssembly | Through C at first | Size of the same module in Mend, C and Rust | Not tested |

What Mend has that is not on that list: two compilers in two languages that must produce the same C, and traps for runaway recursion.

## How we measure

**Benchmarks.** [Mend Bench](BENCHMARKS.md) compares the same algorithm in Mend, Rust, Python, C with checks and C without. A result needs the raw runs, the machine and the commands. Old results are never replaced. Next workloads, each when the language can express it: a loop with contracts that hold (the cost must be zero), a small parser once there are strings to take apart, and memory use once there is a heap.

**Tests.** Every language rule has a corpus program. Two compilers must agree on every output. The interpreter must agree with native code, and no run may do more than the compiler claimed. New tests are checked by putting faults into the compiler: a fault that no test notices means a missing test.

**Usability.** Numbers about speed say nothing about whether people can use a language. [Six short tasks](../usability) measure that, with someone who has not used Mend before. The targets are guesses until the first sessions:

| Measure | Target |
| --- | --- |
| From nothing to a running program | 5 minutes |
| Tasks finished without help | 5 of 6 |
| Broken programs fixed at the first try, using only the error message | 3 of 4 |

No session has been held yet.
