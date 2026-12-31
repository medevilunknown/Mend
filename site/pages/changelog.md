---
url: /changelog/
title: Changelog
description: Changes to Mend and Anvil. There are no numbered releases yet.
kind: document
---
# Changelog

Neither project has a release yet. Dates refer to changes on the main branch.

## 31 December 2026

**Mend**

- The command is called `mendlang` now, so that nobody mixes it up with the security scanner `mend` of Mend.io. The language and its files are still Mend and `.mend`. If you made a link to the command, [make it again](/mend/install/#use-it-from-any-folder), and install version 0.5.0 of the VS Code extension
- The [proposal for packages](/research/packages/) is decided, and its first step is built. A folder that you copy to `packages/csv` can be imported with [`import cells from csv`](/mend/docs/#packages), without a change to its files
- [`mendlang add`](/mend/docs/#packages) copies a package into a program. An update stops if a function can do more than before, for example print, or if a program may not build any more. `mendlang packages` finds copies that somebody changed
- It also takes [the address of a Git repository](/mend/docs/#from-a-git-repository), and records the exact commit. Nothing in the repository runs
- The first package is [`csv`](https://github.com/medevilunknown/Mend/tree/main/shared). `summary` uses it, and so does a new program, [`columns`](https://github.com/medevilunknown/Mend/tree/main/apps/columns), which picks columns of a table by name
- [Enumerations](/mend/docs/#enumerations): `enum State { plain, quotes, after }` is a type with three values and no others, and `match` has to handle each of them. A case can have fields, as in `enum Found { at(place: i64), nothing }`
- [Cases that own arrays](/mend/docs/#cases-that-own-arrays), as in `enum Line { text(bytes: [u8]), end }`. `match line` looks at the array without a copy, and `match move line` takes it
- `read_number` in the library gives a number or `nothing`, so a program cannot use a number that was not there. `csv` has names for its states
- [`unpack`](https://github.com/medevilunknown/Mend/tree/main/apps/unpack), a new program, unpacks gzip files and refuses damaged ones. It takes twice as long as the same steps in C, mostly because Mend has no operations for bits
- The language server finds packages, and knows enumerations. It can list the uses of a name in the open files and what they import

**Anvil** · [pull request 56](https://github.com/medevilunknown/ANVIL/pull/56)

- Packages in both compilers. If an imported name is not found, the message says both places that were searched
- Enumerations and `match` in both compilers: [cases without fields](https://github.com/medevilunknown/ANVIL/pull/57) and [cases with fields](https://github.com/medevilunknown/ANVIL/pull/58)

## 30 December 2026

**Mend**

- The [library](https://github.com/medevilunknown/Mend/tree/main/lib#how-exact-they-are) has tests that search for mistakes, and they found three. `size(-0.0)` has no sign now, `largest` gives `nan` wherever the `nan` stands in the list, and `tanh(-x)` is exactly `-tanh(x)`
- [`wc`, `sort` and `summary`](https://github.com/medevilunknown/Mend/tree/main/apps) have such tests too. They found an average in `summary` that was below the smallest number, for `24.96` three times

**Anvil** · [pull request 55](https://github.com/medevilunknown/ANVIL/pull/55)

- A field that does not exist is one error, also in `text.size.len = 2`. The Python and Rust versions agree on more than 180,000 programs with random mistakes

**Anvil** · [pull request 54](https://github.com/medevilunknown/ANVIL/pull/54)

- A file that ends right after `[`, as while typing, is reported as an error. The Python version crashed before

**Mend**

- [VS Code shows errors while you type](/mend/install/#4-errors-and-colours-in-vs-code), also broken promises and errors in imported files that are not saved yet. Pointing at a function shows its declaration, its comment and its effects. Go to definition works across files and into the library
- `mend serve` is a language server, which other editors can start too
- It suggests the variables, functions, fields, types and imports that can be used at the cursor, also while the line is unfinished

**Anvil** · [pull request 53](https://github.com/medevilunknown/ANVIL/pull/53)

- [Tests that search for a mistake](/mend/docs/#tests-that-search-for-a-mistake): a test with parameters runs with 1,000 chosen values. If one fails, the report has the smallest case found, written as a test to paste

**Mend**

- `mend test` has `--runs` and `--seed`. With this, all of the [proposal for the command and tests](/research/command-and-tests/) is built

**Anvil** · [pull request 51](https://github.com/medevilunknown/ANVIL/pull/51)

- [Tests](/mend/docs/#tests) stand next to the code: `@test` in front of a function, and `import expect from system`. A comparison that fails shows both values. A program with tests is not larger or slower

**Mend**

- `mend test` runs them, each in a process of its own. This is the second step of the [proposal for the command and tests](/research/command-and-tests/)
- [`numbers`](/mend/docs/#modules) says `expected 1 == 2` when two lists should have the same length, and not `index out of range`

**Anvil** · [pull request 49](https://github.com/medevilunknown/ANVIL/pull/49)

- Programs [open and create files by name](/mend/docs/#files), with `import create, is_open, open, problem from system`. If that fails, `problem` says why, in the same words on every system. The compiler closes a file where its owner ends. With this, all of the [proposal for files](/research/files-and-arguments/) is built

**Mend**

- [`summary my-table.csv`](https://github.com/medevilunknown/Mend/tree/main/apps/summary) takes the name of a file
- A [`mend` command](/mend/install/#use-it-from-any-folder) with `check`, `run` and `build`, instead of `python3 compiler/anvil.py`. `check` also accepts a file without `main`. This is the first step of the [proposal for the command and tests](/research/command-and-tests/)

**Anvil** · [pull request 48](https://github.com/medevilunknown/ANVIL/pull/48)

- Programs [read standard input and write standard output](/mend/docs/#standard-input-and-output) without C code, with `import input, output, read, write from system`. The range is checked every time, and a file has one owner, like an array. `@deny(io)` now also rejects functions that read

**Mend**

- [`wc`, `sort` and `summary`](https://github.com/medevilunknown/Mend/tree/main/apps) have no C left, and take the same time as before
- The [playground](/playground/) failed on programs with arguments or `stop`. It runs them now, without arguments and with an empty input

**Anvil** · [pull request 47](https://github.com/medevilunknown/ANVIL/pull/47)

- A program can see what was typed after its name, with [`fn main(arguments: [str])`](/mend/docs/#arguments-and-exit-status), and end with a status of its own, with `import stop from system`. `anvil run hello.mend -- Asha` passes arguments on. Files without C code are [proposed](/research/files-and-arguments/) and come next

**Anvil** · [pull request 46](https://github.com/medevilunknown/ANVIL/pull/46)

- `anvil effects --public` lists what each public function of a library can do. [Mend's library](https://github.com/medevilunknown/Mend/tree/main/lib#what-they-can-do) keeps these lists, and a test fails when a function starts to print or allocate

**Anvil** · [pull request 45](https://github.com/medevilunknown/ANVIL/pull/45)

- Functions that nobody calls are checked and then left out of the program. So an import costs little when most of the file is not used

**Anvil** · [pull request 44](https://github.com/medevilunknown/ANVIL/pull/44)

- `import exp, sum from numbers` takes functions from [the library](https://github.com/medevilunknown/Mend/tree/main/lib) that comes with Mend. It works in the [playground](/playground/) too

**Anvil** · [pull request 43](https://github.com/medevilunknown/ANVIL/pull/43)

- A program can have [several files](/mend/docs/#modules). `import read_row from "rows.mend"` takes a function or structure that the other file marks with `pub`. Everything else stays private to its file. `import` and `pub` can no longer be used as names

**Anvil** · [pull requests 41](https://github.com/medevilunknown/ANVIL/pull/41) and [42](https://github.com/medevilunknown/ANVIL/pull/42)

- Errors and traps can name any file of a program. Nothing changes for a program of one file
- [`text.bytes`](/mend/docs/#the-bytes-of-a-string) looks at the bytes of a string, without a copy. They have a length, can be read one by one and can be passed to functions in Mend and C, but cannot change

**Mend**

- [`summary`](https://github.com/medevilunknown/Mend/tree/main/apps/summary) reads a CSV file of any size and prints the count, sum, average, smallest and largest number of each column, compared with C, Rust and Python
- [Text that grows](https://github.com/medevilunknown/Mend/tree/main/lib#text), written in Mend, with numbers to text and back. Reading gives the nearest fraction, for any number of digits

**Anvil** · [pull request 40](https://github.com/medevilunknown/ANVIL/pull/40)

- After `i < list.len`, `list[i]` needs no index check, for arrays of any length. Conditions with `&&` and `||` count too. Checks that can fail stay
- One test before a loop can replace the checks inside it. With that, [`sort`](https://github.com/medevilunknown/Mend/tree/main/apps/sort) takes about 1.25 times as long as C with clang instead of 1.4, and multiplying tables with gcc takes less than half the time

**Anvil** · [pull request 39](https://github.com/medevilunknown/ANVIL/pull/39)

- [`sqrt(x)`](/mend/docs/#fractions) is part of the language. It uses the instruction of the processor and gives the same digits on every computer. No function can be called `sqrt` any more, so a program that took it from C has to remove that line

**Anvil** · [pull request 38](https://github.com/medevilunknown/ANVIL/pull/38)

- [Structures that own arrays](/mend/docs/#structures-that-own-arrays): a field can be an array of any length, as in `struct Text { bytes: [u8], used: i64 }`. The structure is given away and freed as a whole, and a new array for the field frees the old one. This is the last step of the [memory proposal](/research/memory/)
- A function that is lent such a structure could free an array while its caller uses an element. The compiler rejects that

**Mend**

- [Functions for fractions](https://github.com/medevilunknown/Mend/tree/main/lib), written in Mend: `exp`, `ln`, `tanh`, softmax and tables. They give the same digits on every computer and are much slower than those of C
- [`classify`](https://github.com/medevilunknown/Mend/tree/main/apps/classify) uses them to train a small network, compared with automatic differentiation in Python
- [`sort`](https://github.com/medevilunknown/Mend/tree/main/apps/sort) sorts the lines of an input of any size, compared with C, Rust and Python

**Anvil** · [pull request 37](https://github.com/medevilunknown/ANVIL/pull/37)

- [`@deny(alloc)`](/mend/docs/#contracts): a promise that a function never makes an array with `new`, itself or through anything it calls. The error shows the way to the hidden allocation. `free` is an effect of its own. This is the fourth step of the [memory proposal](/research/memory/)
- A test compares these promises with what the allocator of the system saw while programs ran
- For C functions there is `@assume(no alloc)`. With `--test-claims`, the program stops if such a function allocates, on macOS and Linux
- `anvil effects` shows `unknown` for a function that reaches C unless all six effects are ruled out

**Anvil** · [pull request 36](https://github.com/medevilunknown/ANVIL/pull/36)

- [Arrays made while the program runs](/mend/docs/#memory-and-owners): `new [n of 0]`. Each has one owner, `move a` gives it away, and the compiler frees it. There is no garbage collector. This is the third step of the [memory proposal](/research/memory/)
- Using an array after giving it away is an error that shows where that happened. A second check inside the compiler follows every path and rejects a missing or repeated free
- Such an array cannot be inside a structure yet, and `@deny` cannot rule out `new` yet
- **Can break a program:** `new` and `move` are now reserved words

**Anvil** · [pull request 35](https://github.com/medevilunknown/ANVIL/pull/35)

- `print` allocates no memory, on macOS and Linux. This is the second step of the [memory proposal](/research/memory/)
- Printing fractions is 4.6 times faster: 0.73 s instead of 3.36 s for a million, on an Apple M2. **Fixed:** the smallest fraction now prints as `5.0e-324`, not `4.9e-324`

**Anvil** · [pull request 34](https://github.com/medevilunknown/ANVIL/pull/34)

- [Fractions](/mend/docs/#fractions): `f64`, with `print(0.1 + 0.2)`, arrays, structures and calls to C. Every step is rounded on its own, so the digits are the same on every computer. The [proposal](/research/fractions/) has the reasons
- **Can break a program:** a function can no longer be called `f64`

**Anvil** · [pull request 33](https://github.com/medevilunknown/ANVIL/pull/33)

- A parameter can take an [array of any length](/mend/docs/#arrays-of-any-length): `fn sum(a: [i64])`. Nothing is copied. It also works for C functions. This is the first step of the [memory proposal](/research/memory/)

**Mend**

- [A small neural network](https://github.com/medevilunknown/Mend/tree/main/experiments/007), trained in Mend without a library. Its slopes are checked in two ways, and a test makes sure that both notice a mistake
- [A language model that counts](https://github.com/medevilunknown/Mend/tree/main/experiments/006), written in Mend and checked against Python. It predicts text like its training text well and other text badly
- A [registry](/experiments/#every-record) of all public experiments, with failed cases and limits. It also has results reported from earlier work, marked as such
- **Corrected:** the [scorecard](/scorecard/) still said that Mend cannot call C, and the README had an old time for `wc`. A test now tries what the scorecard and the specification call missing

## 28 December 2026

**Anvil** · [pull request 32](https://github.com/medevilunknown/ANVIL/pull/32)

- A byte type, `u8`. `u8(n)` stops the program if the number does not fit, and `i64(b)` goes back. Nothing converts by itself, and there is [no arithmetic on bytes](/mend/docs/#bytes)
- Bytes and arrays of them can be passed to [C functions](/mend/docs/#calling-c)
- **Can break a program:** a function can no longer be called `u8` or `i64`

**Mend**

- [`wc`](https://github.com/medevilunknown/Mend/tree/main/apps/wc), the first application in Mend, counts lines, words and bytes. With gcc it takes about as long as C, and with clang almost five times as long. Before it used `u8`, it took 1.2 times as long as C with gcc, and the same as now with clang. The page has Rust, Go and Python too
- A program that [uses zlib](https://github.com/medevilunknown/Mend/tree/main/apps/zlib)

**Anvil** · [pull request 31](https://github.com/medevilunknown/ANVIL/pull/31)

- Overflow, division and index checks that can never fail are left out. With gcc two of our five benchmarks ran 14% and 19% faster, and the others the same. Clang already did this, so nothing changed there
- `--keep-checks` builds a program with every check, to compare

**Anvil** · [pull request 30](https://github.com/medevilunknown/ANVIL/pull/30)

- Arrays of `i64` can be passed to [C functions](/mend/docs/#calling-c), without a copy. With `mut`, C can change them

**Anvil** · [pull request 29](https://github.com/medevilunknown/ANVIL/pull/29)

- `--test-claims` stops a program when a C function with `@assume(no io)` writes to standard output or standard error. It then reports how many calls were tested, and which claims were not

**Anvil** · [pull request 27](https://github.com/medevilunknown/ANVIL/pull/27) and [28](https://github.com/medevilunknown/ANVIL/pull/28)

- A program can [call C functions](/mend/docs/#calling-c) with numbers: `extern "stdlib.h" fn labs(n: i64) -> i64`. The C compiler compares the declaration with the header
- `--with FILE.c` and `--lib NAME` add C code to `run` and `build`
- A promise that depends on a C function needs your word for it, as in `@assume(no io)`. Without that, the new error E0401 shows the way to the function
- The playground cannot call C and says so

**Mend**

- A fifth [benchmark](/benchmarks/) moves 1,000 particles, each a structure that is changed in place

**Anvil** · [pull request 26](https://github.com/medevilunknown/ANVIL/pull/26)

- A function can [change an array or structure](/mend/docs/#lending) that its caller lends: `fn sort(mut a: [6 of i64])`, called as `sort(mut table)`
- If a call lends a variable, no other argument can use it. The new errors are E0307 and E0308

**Mend**

- The [playground](/playground/#map) draws your program as a map while you type. A broken promise turns red, with the way to its cause marked
- The playground checks promises. It used to run programs that the real compiler rejects

**Anvil** · [pull request 22](https://github.com/medevilunknown/ANVIL/pull/22)

- `@deny(copy)` [rules out hidden copies](/one-line.html) of arrays and structures. The error says how many bytes
- `a = f(b)` makes the new value directly in `a`, without a copy

**Anvil** · [pull request 21](https://github.com/medevilunknown/ANVIL/pull/21)

- [Structures](/same-player.html): `struct Point { x: i64, y: i64 }`, made with `Point(x: 1, y: 2)`
- Arrays and structures inside each other, as in `game.players[2].score = 10`
- Breaking: `struct` is a reserved word, and in `a[i] = f()` the index is checked before `f` is called

**Anvil** · [pull request 20](https://github.com/medevilunknown/ANVIL/pull/20)

- Arrays of a fixed size: `[1, 2, 3]`, `[100 of false]`, `a[i]` and `a.len`
- An index outside an array [stops the program](/past-the-end.html), or is an error if it is written as a number
- Arrays that do not fit on the stack stop the program with a message

**Mend**

- The specification and the VS Code colours cover arrays and structures
- A [scorecard](/scorecard/) against C, Rust, Python and Blood, with a sieve as the fourth benchmark

## 27 December 2026

**Mend**

- Draft [specification 0.1](/mend/docs/) and an RFC process
- Mend Bench, with a first comparison against C
- Experiment 002 on hidden allocations
- VS Code syntax highlighting, with a script that builds an installable package
- An [installation guide](/mend/install/) and a page that counts [who uses Mend](/mend/ecosystem/)
- This website and the playground

**Anvil** · [pull request 19](https://github.com/medevilunknown/ANVIL/pull/19)

- Without a C compiler, `run` and `build` say what to install

**Anvil** · [pull request 18](https://github.com/medevilunknown/ANVIL/pull/18)

- `@deny` before a function [rules out](/promises.html) printing, checked arithmetic or recursion in everything it calls

**Anvil** · [pull request 17](https://github.com/medevilunknown/ANVIL/pull/17)

- `anvil effects` lists what each function can do, and through which calls

**Anvil** · [pull request 16](https://github.com/medevilunknown/ANVIL/pull/16)

- Fixed: interrupting `anvil run` in the Rust version left a temporary folder behind

**Anvil** · [pull request 15](https://github.com/medevilunknown/ANVIL/pull/15)

- Recursion that is too deep [stops with a message](/too-deep.html) and keeps the output printed so far

**Anvil** · [pull request 14](https://github.com/medevilunknown/ANVIL/pull/14)

- All name and type errors are [reported in one run](/one-typo.html)
- Breaking: `--json` prints one `anvil-diagnostic/1` document with a list of errors

**Anvil** · [pull request 13](https://github.com/medevilunknown/ANVIL/pull/13)

- Typing a semicolon now gets an explanation instead of “unexpected character”

**Anvil** · pull requests [3](https://github.com/medevilunknown/ANVIL/pull/3), [4](https://github.com/medevilunknown/ANVIL/pull/4) and [5](https://github.com/medevilunknown/ANVIL/pull/5)

- The Rust version checks, builds and runs programs, with C identical to the Python version’s
- Fixed: on macOS, a program rebuilt while the old one was running was [killed at launch](/killed-program.html)

**Anvil** · [pull request 2](https://github.com/medevilunknown/ANVIL/pull/2)

- A type checker in Rust, tested against the Python version
- A new README with a diagram of the compiler

**Anvil** · [pull request 1](https://github.com/medevilunknown/ANVIL/pull/1)

- Functions, recursion, conditions, loops and `let mut`
- `i64` and `bool`, with arithmetic that traps on overflow
- A typed representation, a validator and a reference interpreter
- Errors with codes and source excerpts, also as JSON
- A lexer and parser in Rust, tested against the Python version
- Breaking: `mut`, `if`, `else`, `while`, `return`, `true` and `false` are now reserved words

**Earlier the same day**

- First Anvil bootstrap: one `main` function, fixed strings and `print`
- Mend and Anvil identities, 42 interface icons
- Experiment 001 on temporary arrays
