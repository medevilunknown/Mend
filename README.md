<img src="blog/brand/readme.svg" alt="Mend. See what your code costs. A small systems language, built in public." width="100%">

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/SPEC.md">Specification</a> ·
  <a href="docs/STATUS.md">Status</a> ·
  <a href="docs/ROADMAP.md">Roadmap</a> ·
  <a href="experiments">Experiments</a> ·
  <a href="https://github.com/medevilunknown/ANVIL">Anvil, the compiler</a>
</p>

<p align="center">
  <a href="https://github.com/medevilunknown/Mend/actions/workflows/test.yml"><img src="https://github.com/medevilunknown/Mend/actions/workflows/test.yml/badge.svg?branch=main" alt="Test status on main"></a>
</p>

A helper three calls away starts allocating memory, and your frame rate drops. Nothing in your code changed. Mend is an experimental language that aims to make such costs visible: hidden allocations, waits and data transfers.

That goal is ahead of us, and the [scorecard](docs/GOALS.md) shows how far. Today Mend is a small, strict language that compiles to native code and can check a first few promises, next to a set of experiments that anyone can rerun.

## Quick start

You need Python 3.9 or newer and a C11 compiler, on macOS or Linux. A copy of the compiler is included, so there is nothing to install.

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
./mendlang run examples/main.mend
```

```text
Hello, Mend!
```

## A taste of Mend

```rust
fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 {
        return a
    }
    return gcd(b, a % b)
}

fn main() {
    print(gcd(1071, 462))
}
```

This prints `21`. Save it as `gcd.mend` and use `./mendlang run gcd.mend`, or `./mendlang build gcd.mend` for an executable. [One link](site/pages/install.md#use-it-from-any-folder) makes `mend` work in every folder. For errors and colours in VS Code, run `python3 editors/vscode/package.py` and install the file it names ([details](editors/vscode)).

A function can also promise what it will never do, and the compiler checks everything it calls:

```rust
@deny(io)
fn update(n: i64) {
    step(n)
}
```

If `step` prints, or anything it calls does, the program is rejected and the error lists the calls that lead there. The [specification](docs/SPEC.md#contracts) has the rules.

| Works today | Does not exist yet |
| --- | --- |
| Functions, recursion, `if`, `while`, `return`, [enumerations](docs/SPEC.md#enumerations) and `match`, which has to handle every case. Enumerations are experimental | A `match` that gives a value |
| `let` for fixed values, `let mut` for changing ones | Lists, trees, and references that can be kept |
| [Arrays made while the program runs](docs/SPEC.md#memory-and-owners), with one owner and freed by the compiler. Experimental | The same inside other arrays |
| `i64`, `f64`, `u8`, `bool`, `str`, arrays and structures, with no implicit conversion. A function can change what its caller lends | A complete standard library |
| Overflow, division by zero, an index outside an array and endless recursion stop the program and say where | Calls to languages other than C |
| [Programs of several files](docs/SPEC.md#modules) with `import` and `pub`, a [small library](lib), and [packages](docs/SPEC.md#packages) from a folder or a Git repository, that show when an update can do more | A place to search for packages |
| `@deny` for printing, checked arithmetic, recursion, hidden copies and allocation | Contracts about waiting |
| [Calls to C](docs/SPEC.md#calling-c) with numbers and arrays of numbers, compared with the header. Experimental | Text and structures as arguments of C functions |
| [Tests](docs/SPEC.md#tests) next to the code, with `@test`, `expect` and `mendlang test`, which also [searches for values that fail](docs/SPEC.md#tests-that-search-for-a-mistake) | Measuring speed or covered lines with a command |
| Native executables on macOS and Linux | Windows support |
| [VS Code](editors/vscode) shows errors while you type, suggests names, and shows what a name is and where it comes from. Other editors can use the same [language server](editors/README.md) | Renaming and formatting |

[Status](docs/STATUS.md) has the details.

## What we have measured

| Question | Finding | Evidence |
| --- | --- | --- |
| [Where did 16 MiB go?](experiments/001) | Removing one temporary array saved 16 MiB of peak memory and 32 bytes of executable | [30 Linux runs](experiments/001/results.csv) |
| [Can a tool find a hidden allocation?](experiments/002) | A prototype that reads C names the calls that lead to it, and says when it cannot know | [Verdicts compared with clang and counted allocations](experiments/002/results.csv) |
| [What does one hidden copy cost?](experiments/004) | Little with clang, which removes it. 20 times the run time with gcc, in a program made to show it | [Every run](experiments/004/results-m2.csv) |
| [What does changing in place save?](experiments/005) | A million changes to a board of 1,000 numbers: 1.4 ms when it is lent, 327 ms when a copy is returned. Made to show it | [Every run](experiments/005/results-m2.csv) |
| [How fast is a small real program?](apps/wc) | `wc` in Mend takes 4.9 times as long as C with clang, about as long with gcc, and half as long as Python | Every run with [clang](apps/wc/results-m2-clang-bytes.csv) and [gcc](apps/wc/results-m2-gcc-bytes.csv) |
| [Can Mend handle input of any size?](apps/sort) | `sort` in Mend takes 1.2 to 1.3 times as long as C with the same steps, most of it for checks with clang. Rust's library sort takes less than half as long as Mend | Every run with [clang](apps/sort/results-m2-clang-relations.csv) and [gcc](apps/sort/results-m2-gcc-relations.csv) |
| [Can Mend work with tables of any size?](apps/summary) | A summary of a CSV file in Mend takes 1.3 to 1.4 times as long as C. It uses 1.4 MB for a file of 25 MB. Python's `csv` module takes seven to nine times as long as Mend | Every run with [clang](apps/summary/results-m2-clang.csv) and [gcc](apps/summary/results-m2-gcc.csv) |
| [Can Mend read a binary format?](apps/unpack) | `unpack` in Mend unpacks gzip files and refuses damaged ones like Python does. It takes twice as long as C with the same steps, mostly because Mend has no operations for bits. zlib is ten times as fast | Every run with [clang](apps/unpack/results-m2-clang.csv) and [gcc](apps/unpack/results-m2-gcc.csv) |
| [Can Mend learn from text?](experiments/006) | A model that counts pairs of bytes predicts familiar text well and unfamiliar text badly. A mixture that adapts does better on unfamiliar text. Not a neural network | Results with [clang](experiments/006/results-m2-clang.json) and [gcc](experiments/006/results-m2-gcc.json) |
| [Can Mend train a neural network?](experiments/007) | A small one, with 33 weights. It gets 1,911 of 2,000 unseen points right, a straight line 1,215. Its slopes agree with a second implementation | Results with [clang](experiments/007/results-m2-clang.json) and [gcc](experiments/007/results-m2-gcc.json) |
| [Can Mend calculate the same digits everywhere?](lib) | `exp`, `ln` and `tanh` in Mend are within 3 steps of the exact result, and give the same digits with every compiler tested. They are 6 to 31 times slower than C's. `sqrt` is one instruction and always the closest number | [Accuracy tests](tests/test_numbers.py), times with [clang](lib/results-m2-clang-relations.csv) and [gcc](lib/results-m2-gcc-relations.csv) |
| [What does an overflow check cost?](docs/BENCHMARKS.md) | About 30% in two small loops, nothing measurable in a third. Mend runs about as fast as C with the same checks | [Every run](bench/results/2026-12-27-m2.csv) |
| [How does Mend compare with C, Rust, Python and Blood?](docs/SCORECARD.md) | Speed close to checked C and Rust, and it stops at four common mistakes. It has a very small library and one package. Blood was only read about, not run | [Every run](bench/results/2026-12-28-m2-languages.csv) |

Each one is a small test on one kind of machine. The pages list the limits. If you get a different result, [report a replication](https://github.com/medevilunknown/Mend/issues/new?template=replication.md).

## How the project fits together

| Where | What |
| --- | --- |
| [docs](docs) | [Specification](docs/SPEC.md), [RFCs](docs/rfcs), [decisions](docs/DECISIONS.md), [research](docs/RESEARCH.md) |
| [usability](usability) | Six tasks for people new to Mend. [Trying them](usability/README.md) helps a lot |
| [experiments](experiments), [bench](bench) | Questions, code and raw results |
| [compiler](compiler) | A [pinned copy](https://github.com/medevilunknown/ANVIL/commit/0f8c0d1a560e21ea87cb93a9c672bb4d7f0e94b7d20a0d77fc98fc832ecd64e9) of Anvil. Changes go to [its own repository](https://github.com/medevilunknown/ANVIL) first |
| [site](site), [blog](blog) | Website sources and the generated pages, with a playground |

Run the tests with `python3 -m unittest discover -s tests`. [Architecture](docs/ARCHITECTURE.md) explains how Mend and Anvil depend on each other.

## Contribute

The most useful things are a counterexample, a rerun of an experiment on your machine, or a real program with a cost you could not see. Open an issue for any of them. Known problems and open questions are listed as issues for [Mend](https://github.com/medevilunknown/Mend/issues) and [Anvil](https://github.com/medevilunknown/ANVIL/issues). To start small, look for [good first issue](https://github.com/medevilunknown/ANVIL/labels/good%20first%20issue) or [help wanted](https://github.com/medevilunknown/ANVIL/labels/help%20wanted).

For a code change, include a check that it is correct and the steps to reproduce the result. Remove private paths and names from logs. Failed experiments and corrections stay in the record.

## License

Copyright (c) 2026 Rohit Kumar Gond. Use the code under the [MIT License](LICENSE-MIT) or the [Apache License 2.0](LICENSE) with the [LLVM exception](EXCEPTION.txt), whichever you prefer. Both allow commercial use and changes.

**Programs you compile are yours.** Anvil puts a little of its own code into them. Under the Apache option, the exception lets you ship them without any notice. The logos are not covered by either license. Unless you say otherwise, contributions you send in are under both.

<sub>[Build notes](https://mend-build-notes.rohitkumargond129.chatgpt.site) · [Brand assets](blog/brand) · [For coding agents](AGENTS.md)</sub>
