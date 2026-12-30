# Mend next to C, Rust, Python and Blood

Five small programs and four common mistakes, tried on one laptop on 28 December 2026. C, Rust and Python were run. **Blood was not.** What this page says about Blood comes from its documentation.

| Question | Short answer |
| --- | --- |
| Is Mend fast? | On this M2, particles took 101.5 ms in Mend, 102.8 ms in checked C and 64.9 ms in plain C |
| Is it faster than Python? | 27 to 136 times here, in loops written the same way. Python programs often hand such loops to a library written in C |
| Does it catch mistakes? | It stopped at all four, and named the line. So did Rust with overflow checks turned on, except for one line number |
| Can you use it for real work? | No. All four others have more, and C, Rust and Python far more |

## Speed

Median CPU time in milliseconds. Lower is better. Ten runs each, three for Python.
The historical harness warmed native binaries once and skipped the Python warm-up despite the shared metadata field. New runs warm every variant once. Each timed sample starts a new process.

| Program | Mend | C, checked | C | Rust, checked | Rust | Python |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [primes](../bench/workloads/primes.mend) | 58.6 | 58.6 | 59.5 | 59.0 | 56.7 | 2,744.7 |
| [collatz](../bench/workloads/collatz.mend) | 170.2 | 178.2 | 131.7 | 176.7 | 130.9 | 6,302.7 |
| [fib](../bench/workloads/fib.mend) | 371.9 | 370.3 | 282.8 | 367.2 | 282.6 | 9,924.4 |
| [sieve](../bench/workloads/sieve.mend) | 51.6 | 73.4 | 62.9 | 63.5 | 63.6 | 2,071.2 |
| [particles](../bench/workloads/particles.mend) | 101.5 | 102.8 | 64.9 | 101.4 | 71.2 | 13,835.6 |

*Checked* means that the program stops when a number gets too big or an index is outside an array, as Mend always does. Rust's default release build checks the index but not the number.

**The sieve result depends on the compiler.** Clang gave Mend a lower median. With GCC 15 the medians were much closer.

| gcc 15.2 | Mend | C, checked | C |
| --- | ---: | ---: | ---: |
| primes | 62.9 | 64.0 | 57.8 |
| collatz | 187.9 | 189.6 | 137.9 |
| fib | 386.5 | 360.1 | 124.4 |
| sieve | 49.1 | 48.9 | 50.3 |
| particles | 99.8 | 99.3 | 48.0 |

The same table has Mend's worst result: `fib` takes three times as long as plain C. Checked C took 360.1 ms. These measurements alone cannot establish the cause.

**Particles** moves 1,000 structures 100,000 times, each [changed in place](SPEC.md#lending). The plain C median was 36% lower with Clang and 52% lower with GCC than the corresponding Mend median.

## Memory and size

| | Mend | C, checked | C | Rust, checked | Rust | Python |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Peak memory of the sieve, KiB | 2,272 | 2,272 | 2,256 | 2,480 | 2,480 | 39,024 |
| Executable of the sieve, bytes | 34,120 | 33,696 | 33,656 | 436,752 | 436,616 | |

The Python version uses an ordinary list. A `bytearray` would need far less. Rust's executable contains parts of its standard library and was not stripped.

## Four mistakes

Each program prints a line, makes one mistake, and prints what it got. The compiler cannot see the mistake coming.

| Mistake | Mend | C | Rust, checked | Rust | Python |
| --- | --- | --- | --- | --- | --- |
| A number passes the largest `i64` | Stops, names the line | **Prints a negative number** | Stops, names the line | **Prints a negative number** | Right answer, its integers grow |
| Division by zero | Stops, names the line | **Prints 0** | Stops, names the line | Stops, names the line | Stops, names the line |
| Index 5 in a list of 3 | Stops, names the line | **Prints a number from elsewhere in memory** | Stops, names the line | Stops, names the line | Stops, names the line |
| A function calls itself forever | Stops, names the line | Killed, no message | Stops, no line | Stops, no line | Stops, names the line |

In C, all four have no defined result, so another compiler or computer can do something else. C compilers can add checks for test runs, which we did not turn on.

[Blood's documentation](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/traps.md) says that it stops at the first three, in release builds too. For endless recursion it says that the stack [can overflow](https://github.com/anomalyco/blood/blob/v0.0.25/skills/blood/references/traps.md).

## What you get

| | Mend | C | Rust | Python | Blood 0.0.25, from its docs |
| --- | --- | --- | --- | --- | --- |
| Standard library | [Functions for fractions](../lib) only | Small | Large | Very large | Yes, with [SQL, HTTP and UI libraries](https://github.com/anomalyco/blood/blob/v0.0.25/README.md) next to it |
| Packages | **None** | No official tool | Cargo | pip | [Yes](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/packages.md) |
| Memory that grows while running | In part: [arrays](SPEC.md#memory-and-owners) with one owner, a variable or a structure, not inside other arrays | By hand | Ownership | Garbage collected | [Ownership](https://github.com/anomalyco/blood/blob/v0.0.25/docs/features/ownership-spec.md) |
| Memory safe | Experimental ownership checks include E0313. C calls require trust. Overall safety remains unproven. | No | Yes, outside `unsafe` | Yes, outside C extensions | Aims to be. It [lists gaps](https://github.com/anomalyco/blood/blob/v0.0.25/.github/SECURITY.md) |
| A function can promise to never print, checked through every call | Yes, `@deny(io)` | No | No | No | [Yes](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/effects.md), a function must list what it uses |
| The same for never recursing | Yes, `@deny(recursion)` | No | No | No | We did not find it |
| The same for never copying an array or structure | Yes, `@deny(copy)` | No | No, but copies of large types are mostly written out as `clone()` | No. It shares them instead | No, but copies are [mostly written out](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/perf.md) as `clone()` |
| The same for never allocating | Yes, `@deny(alloc)` | [In Clang](https://clang.llvm.org/docs/FunctionEffectAnalysis.html), as an extension | No | No | [While running](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/perf.md), not when compiling |
| Can call C | In part: [numbers, bytes and arrays of them](SPEC.md#calling-c), not text or structures | Yes | Yes | Yes | [Yes](https://github.com/anomalyco/blood/blob/v0.0.25/docs/guide/ffi.md) |
| Windows | **Not tried** | Yes | Yes | Yes | Experimental |
| Used in production | **No** | Everywhere | Widely | Everywhere | It calls itself early pre-alpha |

The rows for C, Rust and Python describe the languages as commonly shipped, without add-on tools. We know them and did not test them for this page. Extra tools exist for some of the "No" entries.

## Where Mend stands

These runs measure whole implementations. They cannot isolate the effect of the language from the algorithm, compiler or libraries. For example, GCC took 386.5 ms for Mend fib and 124.4 ms for plain C. Neither this gap nor a win predicts performance on an application.

## Safety evidence

This program should fail during checking with E0313. Remove the last print and the program should pass.

```mend-part
fn take(move a: [i64]) { print(a[0]) }
fn main() {
    let a = new [3 of 7]
    take(move a)
    print(a[0])
}
```

This tests a single use after a move. Other paths require separate tests. Foreign code can retain a pointer or exceed a buffer. An external claim is a trust assumption. Passing tests cannot establish that every accepted program is safe.

## Limits

- One Apple M2 laptop that was not idle, with Apple clang 21.0, gcc 15.2, Rust 1.100 and Python 3.12.
- Five small loops. Nothing here tests text, files, many threads or a large program.
- The programs are translations of each other, not the best way to write them in each language. C uses `-O2` and Rust `opt-level=2`. Cargo's release builds use 3, which we did not try.
- We did not benchmark Blood. Its column describes the linked version only.
- We make Mend. Check us.

## Run it yourself

```sh
python3 bench/mendbench.py --out bench/results/my-machine
python3 bench/mistakes.py
```

Every run with [clang, Rust and Python](../bench/results/2026-12-28-m2-languages.csv) and with [gcc](../bench/results/2026-12-28-m2-gcc.csv), and of `particles`, which was added later, with [the first three](../bench/results/2026-12-28-m2-particles.csv) and with [gcc](../bench/results/2026-12-28-m2-particles-gcc.csv) · [Medians and tools](../bench/results/2026-12-28-m2-languages.json) · [What the four mistakes printed](../bench/results/2026-12-28-m2-mistakes.json) · [Programs](../bench/workloads)
