# Status

Updated 2026-12-30. Mend is experimental and has no release. The [audit](AUDIT.md) says what a new user can and cannot do, and [capabilities.json](capabilities.json) lists every part with its evidence.

| Area | State |
| --- | --- |
| Language | [Specification 0.1 draft](SPEC.md): functions, recursion, `if`, `while`, `let mut`, `i64`, [`f64`](SPEC.md#fractions), `u8`, `bool`, `str`, arrays, parameters for [arrays of any length](SPEC.md#arrays-of-any-length), structures and [lending](SPEC.md#lending) them to a function. New and experimental: [arrays made while the program runs](SPEC.md#memory-and-owners), with one owner and freed by the compiler. A structure can own them too. Also new: [enumerations](SPEC.md#enumerations) and `match`, for cases with and without fields |
| Programs of several files | [`import` and `pub`](SPEC.md#modules), new and experimental. The playground has one file, and the library |
| Calling C | [Experimental](SPEC.md#calling-c): `i64`, `f64`, `u8`, `bool` and arrays of numbers. Declarations are compared with the header. Not in the playground |
| Applications | [`wc`](../apps/wc), which counts lines, words and bytes, compared with C, Rust, Go and Python. [`sort`](../apps/sort), which sorts the lines of an input of any size. [`summary`](../apps/summary), which adds up the columns of a CSV file in constant memory, and [`columns`](../apps/columns), which picks some of them. Both use the package [`csv`](../shared). A [round trip through zlib](../apps/zlib) |
| Library | [Functions for fractions](../lib): `exp`, `ln`, `tanh`, softmax, a loss and tables, with the same digits on every computer. [Text](../lib#text) that grows, and exact reading of numbers. `import exp from numbers` takes a function from it. [`classify`](../apps/classify) uses it to train a small network |
| Compiler | Pinned copy of [Anvil](https://github.com/medevilunknown/ANVIL/blob/main/docs/STATUS.md) |
| Contracts | [`@deny`](SPEC.md#contracts) works for `io`, `arithmetic`, `recursion`, `copy`, `alloc` and `free`. C functions need a claim, [`@assume`](SPEC.md#calling-c), and `--test-claims` stops a program when one about output or allocation is false. Waiting is a [draft RFC](rfcs/0001-resource-contracts.md) |
| VS Code support | [Errors while typing, completion, hover, go to definition, a list of uses, an outline](../editors/vscode), colours and a file icon, with a script that builds the `.vsix`. Not on the Marketplace |
| Language server | New and experimental: [`mendlang serve`](../editors/README.md) for any editor. No renaming. The list of uses covers open files and what they import |
| Mend Bench | [Five workloads against C, Rust and Python](SCORECARD.md) |
| Website | [Static pages and a browser playground](../blog) that also draws a program as a map. Deployment is tracked separately |
| `mendlang` command | `check`, `run`, `build` and `test`. [Tests](SPEC.md#tests) are functions marked with `@test`. For a test with parameters, the command [chooses 1,000 values](SPEC.md#tests-that-search-for-a-mistake) and shows the smallest case that fails |
| Packages | New and [experimental](SPEC.md#packages): folders in `packages` are imported by name. `mendlang add` copies them from a folder or [a commit of a Git repository](SPEC.md#from-a-git-repository), and an update stops if a function can do more than before. There is no list of packages to search |
| Formatter, linter, debugger | Not started |

Mend and Anvil are under the [MIT License](../LICENSE-MIT) or the [Apache License 2.0](../LICENSE) with the [LLVM exception](../EXCEPTION.txt).
