# RFC 0008 · Modules

Status: Draft · Date: 2026-12-30

All [four steps](#order-of-work) are done. The [specification](../SPEC.md#modules) has the rules. Not built yet: a list of the [effects of public functions](#effects-at-the-boundary) that a test can compare. `anvil effects` shows every function and does not say which are public. The [first three questions](#open-questions) are decided.

## Problem

When this was written, a Mend program was one file. The library exists, but a program can only use it by being glued to it:

```sh
cat lib/numbers.mend lib/text.mend apps/summary/summary.mend > build/summary.mend
```

This has four costs, all seen in [`apps/summary`](../../apps/summary):

- **Errors point at the wrong place.** A misspelled field in line 74 of `summary.mend` is reported as `glued.mend:793`, because 719 lines of library come first.
- **Order and dependencies are kept by hand.** `text.mend` uses three functions of `numbers.mend`. Only its README says so.
- **Names collide.** The two library files take 45 names, among them `size`, `sum`, `loss` and `Text`. [`apps/sort`](../../apps/sort) has its own `Text` and `smaller`, so it cannot use the library as it is.
- **Nothing is internal.** `summary.mend` uses 10 of the 45. The others include helpers such as `drop_zeros` and `exp_near_zero`, and any program can start to depend on them.

## Proposal

Each file is a module. A file says which names it takes from other files, and which of its own names others may take.

```mend
import Text, empty_text, add_byte from text
import read_row from "rows.mend"

fn main() {
    let mut line = empty_text()
    add_byte(mut line, 72)
    let row = read_row(line)
    print(row.amount)
}
```

In `rows.mend`:

```mend
import Text from text

pub struct Row { name: Text, amount: f64 }

pub fn read_row(line: Text) -> Row { ... }

fn skip_blanks(line: Text, start: i64) -> i64 { ... }
```

### Imports

- Imports stand at the top of a file, before everything else. Each one lists its names. There is no form that takes everything.
- An imported name is used like a name of the file itself: `add_byte(...)`, not `text.add_byte(...)`. Programs that use the library today keep their code and only gain the imports.
- `import smaller as smaller_number from numbers` gives a name another one in this file. This is the way out of a collision.
- `import` becomes a keyword. `from` and `as` have a meaning only inside an import, because `from` is already a variable in `text.mend`.

### Finding a file

- **In quotes:** a file of the program. The path starts at the folder of the file given to the compiler, ends in `.mend`, uses `/`, and has no `..`. C headers are already found from that folder. One file therefore has one path, wherever it is imported.
- **Without quotes:** a file of the library that comes with the compiler. `text` is `lib/text.mend`. Nothing is downloaded and no other folder is searched. `--library FOLDER` names another folder, which Anvil's own tests need.

A file is read once, however often it is imported. Files cannot import each other in a circle. A file of the library imports only from the library.

### What other files can see

- A function or structure is private to its file unless it starts with `pub`, which becomes a keyword.
- The fields of a `pub struct` can be seen by every file that has a value of it. `summary.mend` reads `line.used` and `line.bytes` today.
- A `pub fn` or `pub struct` cannot mention a private structure of its file. Otherwise a caller would hold a value whose type it cannot write.
- An import is not passed on. If `text.mend` imports `size`, a program that imports `text` does not get `size`.
- A C function declared with `extern` is private to its file. Another file gets it through a `pub fn`.

Two files can use the same name for different things. Only names that one file imports or declares can collide in it.

### One program

`main` belongs to the file given to the compiler, and an imported file has none. All files are compiled together, as one program. So effects, contracts and the removal of unnecessary checks work across files as they do now, and `@deny(alloc)` in one file covers a call into another.

Names in the generated C get the number of their file, as in `mend_1_size`. The first file keeps today's names, so the C of a program with one file does not change by a byte.

### Messages

Every position names its file. The example above becomes `summary.mend:74`. In JSON, an error or a note in another file than the first has a `file` of its own, because one run can find errors in several files, and an error can point to a declaration in another. A trap in `rows.mend` prints `at rows.mend:12:5`, and one in the library `at text:12:5`, without `.mend`, because a program can have a `text.mend` too. In the first file it stays `at 12:5`.

### Effects at the boundary

The [roadmap](../ROADMAP.md) wants the effects of public functions written down. This proposal does not require it in the source, because `@deny` already states the promises that matter to a caller, and the compiler checks them. Instead, `anvil effects` lists the public functions of each file. A library can keep that list next to its code, and a test fails when an edit adds an effect.

## Errors

| Code | Case | Hint |
| --- | --- | --- |
| E0100 | An import after a declaration | Move it to the top |
| E0203 | An imported name is already used in this file | Write `as` and another name |
| E0204 | An imported file has a `main` | Only the first file has one |
| E0500 | The file does not exist, cannot be read, or its path is not allowed, also in the library | The folder that was searched |
| E0501 | Files import each other in a circle | The whole circle, file by file |
| E0502 | The file does not have this name | The nearest public name |
| E0503 | The name is private to its file | Where it is declared, and `pub` |
| E0504 | A public function or structure mentions a private structure | Where that structure is declared |

## Costs

- **To learn:** `import` and `pub`, and the difference between a path in quotes and a library name.
- **To write:** a list of names at the top of each file. `summary.mend` needs 10, `classify.mend` needs 10.
- **To compile:** more text. For a program that only prints a number, both library files in front of it raise checking from 59 to 77 ms and building from 109 to 280 ms, without using any of it. That is the median of nine runs of the Python compiler on one Apple M2, a first look and not a benchmark. Most of the difference is C for functions that nobody calls, so the last step leaves those out. [What came of it](#what-an-unused-import-costs) is below.
- **At run time:** nothing. The program is the same as the one made with `cat`.
- **In the compiler:** positions are offsets into a single text in both compilers, and facts in the Rust compiler are found by position. Both must learn about files first. The interpreter follows from that. The playground keeps one file and can import the library.

## Alternatives

- **Do nothing.** `cat` works, and has the four costs above.
- **Put the file's name in front:** `text.add_byte(...)`. Each call then shows where the function comes from, and lists of names are not needed. But `text` is also the natural name for a variable, and Mend does not allow two meanings for one name. Types would read `text.Text`. JavaScript has [both forms](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/import#forms_of_import_declarations). Mend would rather have one.
- **Take every public name:** `import text`. This is the shortest, but a new function in the library could then break a program that has one of the same name. Python's tutorial calls this form [bad practice in production code](https://docs.python.org/3/tutorial/modules.html#more-on-modules).
- **Everything is public.** No new word, but every helper becomes something that others depend on. In [Rust](https://doc.rust-lang.org/reference/visibility-and-privacy.html) items are private unless marked `pub`, and so are the fields of a structure.
- **Allow circles.** Possible while the whole program is compiled at once. Without them, every file can be understood after the files it imports, and could be compiled alone later. [Go](https://go.dev/ref/spec#Import_declarations) does not allow them either.
- **Packages with versions and downloads.** They need names, a server and trust. That is a separate proposal, after this one is in use.

## Open questions

The first three decide how every program looks. They were decided on 30 December 2026, as suggested. For the last two, the proposal follows the suggestion until a program shows that it is wrong.

1. **How is an imported function called?** Suggested: by its own name, `add_byte(...)`, with the names listed at the top. The other choice is `text.add_byte(...)`.
2. **What can other files see?** Suggested: only what is marked `pub`. The other choice is everything.
3. **How is the library told apart from the program's own files?** Suggested: a library name has no quotes, a path has them.
4. **Can a public structure hide its fields?** Suggested: not yet. A `Text` whose `used` is changed from outside can end up wrong, but it cannot touch memory that is not its own, because every index is checked. Hiding needs functions for reading, and a second real library should show which.
5. **Is an unused import an error?** Suggested: no. Mend has no warnings, and an error would stop a program while it is being changed.

## Order of work

Each step goes to Anvil first, in Python and Rust, with programs that must run and programs that must be rejected.

1. **Positions know their file.** *Done:* errors, notes, JSON and traps can name any file. All output of both compilers for the 216 test programs and examples in Anvil is the same as before, byte for byte.
2. **`import` with a path, and `pub`.** *Done:* programs of up to 1,500 files run, each error above has a test, and both compilers agree on them.
3. **The library.** *Done:* `apps/summary` and `apps/classify` build without `cat`, and their tests expect the same results as before.
4. **Functions that nobody calls are left out of the C.** *Done:* they are checked first and then left out. The goal was that importing the whole library costs a small program less than 20 ms more to build. The Rust compiler reaches it, and the Python one misses it by 3 ms.

### What an unused import costs

| Building a program that prints one number | Python, before | Python, after | Rust, before | Rust, after |
| --- | ---: | ---: | ---: | ---: |
| Without an import | 115 ms | 116 ms | 58 ms | 58 ms |
| Both files imported, nothing used | 288 ms | 139 ms | 113 ms | 60 ms |
| `sum` imported and used | 219 ms | 167 ms | 122 ms | 107 ms |

Medians of 15 runs on one Apple M2 with clang, the compilers taking turns ([all medians](../../lib/results-m2-clang-build-time.csv), [script](../../lib/build_time.py)). Of the 23 ms that are left in Python, 22 are for reading and checking both files. Skipping that would hide mistakes in functions that nobody calls yet.
