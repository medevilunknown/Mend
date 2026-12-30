# RFC 0011 · Packages

Status: Draft, implemented · Date: 2026-12-30

The four [steps](#order-of-work) are done, and the [specification](../SPEC.md#packages) has the rules. The six [open questions](#open-questions) are decided. The command has its new name, `mendlang`.

## Problem

A program can use the library that comes with Mend, and its own files. *This describes Mend before the first step.* Using Mend code that somebody else wrote means copying it by hand. We tried that with a folder `csv` of two files, where `rows.mend` has `import is_comma from "bytes.mend"`:

- **Copied code breaks.** `mendlang check csv/rows.mend` accepts it. Copied into the folder of a program, it is rejected, because paths start at the folder of the program:

  ```text
  app/csv/rows.mend:1:22: error[E0500]: cannot read bytes.mend in the folder of main.mend
  ```

  Every path in the copy has to be changed, and again after each update.
- **Nobody knows where a copy came from,** which version it is, or whether somebody changed it.
- **A new version can do more than the old one.** We added one line that prints to a function of `rows.mend`. Its name and types stay the same, so a program that uses it still builds, and now prints. Anvil already sees the difference:

  ```text
  < cells: arithmetic
  > cells: io, arithmetic
  ```

  Nothing shows that to the person who updates.

## Proposal

A package is a folder of Mend files. A program has its own copy of each package that it uses, and `mendlang` keeps a record of where it came from and what it can do. There is no server, and nothing in a package runs when it is added.

```sh
mendlang add csv ../shared/csv
```

```mend
import cells from csv

fn main() { print(cells("a,b".bytes)) }
```

### Where packages are

```text
main.mend
packages.json       what was added, written by mendlang
packages/csv/       the copy, kept in the repository of the program
    csv.mend        what "import ... from csv" means
    bytes.mend
```

- `packages` is next to the file given to the compiler. The copy belongs to the program, so it builds without a network, and a change to a package shows up in review like any other change.
- `import cells from csv` reads `packages/csv/csv.mend`. Other files of a package cannot be imported from outside, so `csv.mend` decides what is offered. As it cannot pass on an import, it declares those functions itself.
- A name without quotes is one of the library first. `mendlang add` refuses a name that the library has. If a later Mend has a new library file with the name of a package, the compiler reports an error and does not choose.
- A name has lower-case letters, digits and `_`, and starts with a letter.

### Inside a package

- Paths in quotes start at the folder of the package. This repairs the first problem.
- A package can import the library and other packages. Those have to be in `packages` of the program too, and `mendlang add` says which are missing. A program has one copy of each package, never two versions.
- A package has no `main`. Its tests stay in it: `mendlang test packages/csv/csv.mend` runs them.

### The record

`packages.json` has for each package its name, where it was copied from, a SHA-256 checksum of its files, and the effects of its public functions:

```json
{"schema": "mend-packages/0",
 "packages": {"csv": {"from": "../shared/csv", "sha256": "…", "effects": {"cells": ["arithmetic"]}}}}
```

`mendlang add csv ../shared/csv` for a package that is there already is an update. It compares first:

```text
csv: 1 function can do more than before
  cells: io, in rows.mend:6: print(n)
Nothing was changed. To accept this: mendlang add --accept csv ../shared/csv
```

It also stops if a public function is gone or has other types, or if somebody changed the copy by hand, because an update would lose that change. An effect that disappears is only reported.

`mendlang packages` checks that every copy still has its checksum and effects. It is meant for the tests of a program.

### What this does not promise

Effects say what code *can do*, not that it is right. A function with the same effects can still give wrong results, and [effects are coarse](../SPEC.md#contracts): `io` covers printing a line and deleting the content of a file. A program that needs more certainty puts `@deny(io)` on its own function, and then the compiler rejects every package below it that breaks this.

The checksum shows that a copy changed. It does not show who wrote it.

## Errors

| Code | Case | Hint |
| --- | --- | --- |
| E0500 | A name without quotes is neither in the library nor in `packages` | Both folders that were searched, and `mendlang add` |
| E0505 | The library and `packages` both have the name | Rename the package |
| E0506 | A package declares a C function | The [question about C](#open-questions) |

## Costs

- **To learn:** one command and one folder.
- **To store:** each program has its own copy of the source.
- **To compile:** imported files are parsed and checked with their tests, as in the library, where both files take [about 32 ms](../../lib/results-m2-clang-build-time-tests.csv) of a build.
- **In the compiler:** a file has to know the folder that its paths start from. Today there is one such folder for the program and one for the library. The Python and Rust compilers, the language server and the playground all find files that way.
- **To maintain:** the format of `packages.json`. Its schema has the number 0 until somebody outside of this repository uses it.

## Alternatives

- **Do nothing, but repair the paths.** If paths started at the folder of each file, copies would work. But then one file could have several paths, which [RFC 0008](0008-modules.md#finding-a-file) avoids, and the other two problems stay.
- **A shared folder for all programs,** filled by downloads. It saves space, but a program then depends on something outside of its repository. Go has both: with a [`vendor` folder](https://go.dev/ref/mod#vendoring) it uses neither the network nor its cache.
- **Several versions of a package in one program.** Two packages could then need different versions of a third. But `Row` of one version would not be `Row` of the other, and errors would have to explain that. One version is easier to understand, and harder to keep up to date.
- **Scripts that run when a package is added or built.** Cargo [compiles and runs `build.rs`](https://doc.rust-lang.org/cargo/reference/build-scripts.html), and npm runs [`install` scripts](https://docs.npmjs.com/cli/v11/using-npm/scripts). They make difficult packages possible, such as those that build a C library. They also run foreign code before anybody has read it. Mend would not have them.
- **A server with names for everybody.** It needs accounts, rules for names, and people who react to abuse. There is no package to put on it yet.

## Open questions

All six were decided on 31 December 2026, as suggested.

1. **What is the command called?** [RFC 0010](0010-command-and-tests.md#open-questions) keeps `mend` until there are packages. Mend.io, which sells security scanners, already has [a command with this name](https://docs.mend.io/platform/latest/download-the-mend-cli). A command that also handles packages would make a mix-up more likely. Suggested: decide now, before anybody depends on it. Keep `mend` for the language and its files, and rename only the command, for example to `mendlang`. On that day npm, PyPI, crates.io and Homebrew had nothing with this name, and a web search found no other use of it. This is not legal advice about the name.
2. **Where do packages live?** Suggested: as copies in the repository of the program. The other choice is a shared folder with downloads.
3. **How is a package imported?** Suggested: without quotes, like the library, `import cells from csv`. The other choice shows at each import that the code is from somebody else, `import cells from package csv`.
4. **Does an update stop when a function can do more?** Suggested: yes, until the person writes `--accept`. The other choice is to report it and go on.
5. **Can a package call C?** Suggested: not at first. What a C function does is only [claimed](../SPEC.md#calling-c), so the list of effects would no longer be something that the compiler knows. The cost is that a package for zlib is not possible.
6. **Can a package come from the network?** Suggested: later, from a commit of a Git repository, once copying folders works. The record then has the commit as well.

## Order of work

Each step to the compiler goes to Anvil first, in Python and Rust, with programs that must run and programs that must be rejected.

1. **A folder that paths start from,** for each package. *Finished when* the folder `csv` above works in a program without a change to it, in both compilers, the language server and the interpreter. *Done.*
2. **`mendlang add` and `packages.json`,** for folders on the same computer. *Finished when* the update with the added `print` is stopped. *Done.* It also stops if another package in the program does more because of the update.
3. **A first real use.** `apps/summary` reads CSV itself. *Finished when* that part is a package which a second program uses too. *Done.* It is [`shared/csv`](../../shared), and [`columns`](../../apps/columns) is the second program. The part could not be moved as it was, because it filled the table of `summary` itself and a Mend function cannot take another function. So the package gives back one cell at a time. `summary` [takes the same time](../../apps/README.md#with-a-package) with clang, and less with gcc.
4. **Git repositories,** once the first three steps work. *Done.* `mendlang add` takes [an address](../SPEC.md#from-a-git-repository) and records the commit. On 31 December 2026 it added `csv` from the public repository of Mend, and the copy was the same as the folder. It runs `git` and does not check the repository out, because Git can run programs that a repository names when it does. There is still no list of packages, and nothing shows who wrote one.
