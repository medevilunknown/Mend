# Roadmap

Compiler work is planned in [Anvil's roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). Dates are left out on purpose. A milestone is finished only when its test passes. The [goals](GOALS.md) say what all of this is for. The reasons for this order are in the [Blood study](BLOOD-STUDY.md).

**Now**

1. **Fewer checks.** Started: checks that the range of the numbers rules out are gone, which made two of five benchmarks 14% and 19% faster with gcc and none with clang. Index checks after a comparison with the length are gone too, for arrays of any length. With one test before a loop, that took [`sort`](../apps/sort) from 1.4 to about 1.25 times the time of C with clang, and multiplying tables with gcc from 0.99 to 0.44 ns for each step. In [`wc`](../apps/wc) all checks together take a third of the time with clang. *Finished when* Mend Bench shows the gain, and test builds confirm that no removed check would have stopped a run.

**Next**

2. **Packages,** with the effects of public functions written down, as [the library](../lib/README.md#what-they-can-do) does. [RFC 0011](rfcs/0011-packages.md) has the design. Its four steps are done: [`mendlang add`](SPEC.md#packages) copies a package from a folder or a Git repository into a program and stops an update that can do more, and two programs use the package [`csv`](../shared). Nobody else has made or used a package yet.
3. **Enumerations.** Values that are one of a few cases, and `match`, which has to handle each of them. All three steps of [RFC 0012](rfcs/0012-enumerations.md) work: [`csv`](../shared) uses cases without fields, and `read_number` in the [library](../lib) gives a number or nothing. A case can also own an array, and `match move` takes it out.

**Later**

4. **Operations for bits.** [`unpack`](../apps/unpack) reads gzip files without them, and C shows that they would save almost half of the time. [RFC 0013](rfcs/0013-bits.md) has a proposal.
5. **A larger program** that needs text, files and a heap. [`unpack`](../apps/unpack) has 560 lines and is a start.

**Done**

- **A language server.** [`mendlang serve`](../editors/README.md) checks files while they are typed, with the text of other open files, and tells what a name is and where it comes from. The [VS Code extension](../editors/vscode) starts it. It also suggests names that are in reach. Renaming is missing.
- **A `mendlang` command and tests.** All steps of [RFC 0010](rfcs/0010-command-and-tests.md): `mendlang check`, `run`, `build` and `test`. Tests stand next to the code. One with parameters runs with 1,000 chosen values, and `mendlang test` shows the smallest case that fails, as a test to paste.
- **Files and arguments** without C code. All steps of [RFC 0009](rfcs/0009-files-and-arguments.md): a program gets its arguments, chooses its exit status, reads and writes standard input and output, and opens files by name. [`wc`, `sort` and `summary`](../apps) have no C left.
- **Modules.** All steps of [RFC 0008](rfcs/0008-modules.md): `import` and `pub`, a [library](../lib) that is imported by its name, and functions that nobody calls are checked but left out of the program.
- **Text and tables.** [`lib/text.mend`](../lib#text) reads the nearest `f64` from text and writes it back, and [`summary`](../apps/summary) uses it for CSV files larger than memory. While writing it, the bytes of a string were missing, so `text.bytes` is part of the language now.
- **Functions for fractions.** [A library in Mend](../lib) with `exp`, `ln`, `tanh`, softmax and tables, next to `sqrt` in the language. It is checked against 60-digit arithmetic, and [`classify`](../apps/classify) trains a small network with it.
- **Ownership and heap allocation.** All steps of [RFC 0006](rfcs/0006-memory.md). A structure can own arrays, `@deny(alloc)` rejects the hidden allocation of experiment 002 in a Mend program, and [`sort`](../apps/sort) reads input of any size.
- **Arrays made while the program runs.** `new [n of 0]` has one owner, `move` gives it away, and the compiler frees it. A second check follows every path and rejects a wrong or missing free.
- **Fractions.** `f64`, as in [RFC 0007](rfcs/0007-fractions.md), with the same digits on every computer.
- **Functions for every length.** A parameter `[i64]` takes an array of any length without a copy, so one sort works for every table.
- **Bytes.** `u8` with written conversions, as in [RFC 0005](rfcs/0005-bytes.md). Arrays of bytes go to C without a copy, and [`wc`](../apps/wc) uses them.
- **A first application.** [`wc`](../apps/wc) counts lines, words and bytes, and is compared with the same program in four languages. Another program uses [zlib](../apps/zlib).
- **Calls to C.** Numbers and arrays of `i64` can be passed, and declarations are compared with the header. A promise that depends on a C function needs a claim, and a test build catches a false `@assume(no io)`.
- **Changing in place.** A function can change an array or structure that its caller lends, as in [RFC 0003](rfcs/0003-changing-in-place.md). An in-place sort passes `@deny(copy)`, and Mend Bench has a program with structures.
- **Copies as an effect.** `@deny(copy)` rules out hidden copies of arrays and structures. The error gives the size and the way there.
- **Structures.** Fixed size, no heap, inside arrays and the other way round. They are values: changing one never changes another.
- **Arrays.** Fixed size, with every index checked. A wrong one stops the program with its position. Passing an array to a function copies nothing.
- **Effects through calls.** Anvil reports whether each function can print, use checked arithmetic or recurse, and through which calls. The tests compare the claims with what programs do.
- **Contracts for these effects.** `@deny` rejects a program in which one is reachable, and the error shows the whole path. A contract that rests on a claim about C is reported as trusted. `alloc` and `free` came with the heap.
