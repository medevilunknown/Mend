# RFC 0009 · Files and arguments

Status: Draft · Date: 2026-12-30

Two of three [steps](#order-of-work) are done: arguments and `stop`, and standard input, output and errors. The [specification](../SPEC.md#arguments-and-exit-status) has the rules. Opening files by name is not built yet. The [first three questions](#open-questions) are decided.

## Problem

*This describes Mend before the first step.* A Mend program can print. It cannot read, open a file, see what was typed after its name, or say that it failed. Each program that needs this brings its own C: [`wc`](../../apps/wc), [`sort`](../../apps/sort) and [`summary`](../../apps/summary) have 93 lines of it, and all three contain nearly the same function for reading. This has four costs:

- **Mend's guarantees end there.** The C function gets an address and a size, and nothing compares the size with the array. A program that gives `sort`'s `read_input` an array of 10 bytes and the size 1000 compiles. With 1,000 bytes of input, AddressSanitizer reports a write outside the array.
- **Output can change its order.** `print` collects output, and `write_output` does not. A program that prints 1, writes 2 and prints 3 shows `2 1 3` through a pipe, with clang and gcc. No existing program mixes them, but nothing warns about it.
- **Contracts are only trusted.** A function that reads can never have a verified `@deny(alloc)`, because the compiler does not know what the C function does.
- **It is hard to use.** Building needs `--with input.c`, the interpreter refuses to run the program, and a file can only come in as `./build/summary < table.csv`.

## Proposal

The compiler brings a module named `system`. A program imports from it by name, as from the [library](0008-modules.md#finding-a-file). `main` can take the arguments.

This program copies a file to standard output:

```mend
import File, errors, is_open, open, output, problem, read, stop, write from system

fn fail(reason: str) {
    let mut out = errors()
    write(mut out, "show: ".bytes, 0, 6)
    write(mut out, reason.bytes, 0, reason.bytes.len)
    write(mut out, "\n".bytes, 0, 1)
    stop(u8(1))
}

fn main(arguments: [str]) {
    if arguments.len != 1 { fail("give the name of one file") }
    let mut file = open(arguments[0].bytes)
    if !is_open(file) { fail(problem(file)) }

    let mut out = output()
    let mut block = [65536 of u8(0)]
    let mut size = read(mut file, mut block, 0)
    while size > 0 {
        write(mut out, block, 0, size)
        size = read(mut file, mut block, 0)
    }
}
```

The file is closed at the end of `main`. Nothing in the program says so, as with an array.

### What `system` has

| Function | What it does |
| --- | --- |
| `open(path: [u8]) -> File` | Opens a file for reading |
| `create(path: [u8]) -> File` | Opens a file for writing. It is made if it does not exist, and emptied if it does |
| `input() -> File`, `output() -> File`, `errors() -> File` | Standard input, output and error |
| `is_open(file: File) -> bool` | Whether opening worked |
| `problem(file: File) -> str` | Why it did not, such as `does not exist`. Empty if it did |
| `read(mut file: File, mut bytes: [u8], from: i64) -> i64` | Reads into `bytes`, starting at index `from`. The result is how many bytes came, and 0 only at the end of the file |
| `write(mut file: File, bytes: [u8], from: i64, to: i64)` | Writes the bytes from index `from` up to, but not including, `to` |
| `stop(status: u8)` | Ends the program with this status |

A path is bytes, because a program may have put it together itself. The whole array is the path, so it must not have unused room at its end.

### A file has one owner

`File` follows the rules for [memory](0006-memory.md): it has one owner, `move` gives it away, and it is closed when its owner ends or gets another file. It can be a field of a structure, but not an element of an array. Using a file after it was given away is an error today's check already knows.

```mend
let mut a = open("table.csv".bytes)
let b = a          // E0312: a file cannot have two owners
```

To close a file early, give it to a function with `move`. Standard input, output and error stay open when their owner ends, because `print` and traps still need them.

### What happens when it fails

- **Opening is expected to fail**, because people mistype names. So `open` and `create` always return a `File`, and the program asks `is_open`. A folder counts as a failure. The reasons are a short list of Mend's own words, so they are the same on every system.
- **A forgotten question does not go unnoticed.** Reading or writing a file that is not open is a trap, `file is not open`, with its position. It never looks like an empty file. Reading a file that is only open for writing, or the other way round, is a trap too.
- **Reading and writing rarely fail**, for example when a disk is full. Then the program writes the reason to standard error and exits with status 1. `print` already exits that way. This includes a failure that the system reports only when a written file is closed.
- **A wrong range is a trap**, `index out of range`, before anything is read or written. `from` has to be inside the array for `read`. If a full array returned 0, that would look like the end of the file.

### Arguments

`main` has either no parameter or one with the type `[str]`. It holds what was typed after the name of the program, without that name. Only `main` gets it, so a function that uses an argument shows it among its parameters.

A `str` is always UTF-8. If an argument is not, the program stops before `main` with a message and status 1. macOS and Linux allow such file names, but they are rare. A program that has to open one can read its name as bytes from standard input.

`anvil run show.mend -- table.csv` passes arguments on, and so does `anvil interpret`.

### Effects

Everything in `system` has the effect `io`, except `is_open` and `problem`. Closing a file has it too. So the meaning of `io` grows from "prints" to "reaches outside the program", and `@deny(io)` rejects a function that reads, opens or stops the program.

None of it allocates. A path that is too long for the system is a failure to open.

This changes what `@assume(no io)` claims about a C function: one that reads can no longer make that claim. `wc`, `sort` and `summary` claim it today, and would lose that C altogether.

### Order of output

`write` to standard output first sends what `print` has collected. Everything appears in the order in which the program wrote it. `write` itself collects nothing, so a program should write large pieces.

## Errors

| Code | Case |
| --- | --- |
| E0204 | `main` has another parameter than one `[str]`, or a result |
| E0309 | A `File` is given to a C function |
| E0311 | A `File` is the element of an array |
| E0312 | A `File` gets a second owner without `move` |
| E0502 | `system` does not have this name |

## Costs

- **To learn:** ten functions, and that `File` behaves like an array made with `new`.
- **To write:** an import and a check after `open`.
- **At run time:** `read` and `write` do what the C in `apps` does, plus one comparison of the range. The goal is that the three programs take at most 3% longer than today. Measured: [between -1.2% and +1.2%](../../apps/README.md#without-c), with clang and gcc.
- **In existing programs:** no name is taken unless a program imports it. The library cannot have a file named `system`. Anvil and Mend have none.
- **In the compiler:** both compilers and the interpreter get a second kind of owned value. That is the largest part of the work. The second check that finds a missing or repeated free must cover files as well.
- **In the playground:** there are no files. `open` and `create` fail with `not allowed`, there are no arguments, and standard input is empty.

## Alternatives

- **Do nothing.** The four costs above stay, and every new program copies the C again.
- **Put the C into the library.** This is the least work: `lib/files.mend` next to `lib/files.c`. But contracts would stay trusted, the interpreter could not run such programs, and a file would be a plain number that nobody closes.
- **Close by hand.** Python's tutorial [recommends `with`](https://docs.python.org/3/tutorial/inputoutput.html#reading-and-writing-files), because output can otherwise be incomplete. Mend already knows where an owner ends.
- **Close automatically and ignore errors.** Rust's [`File`](https://doc.rust-lang.org/std/fs/struct.File.html) does that and offers `sync_all` for programs that want to know. The Linux manual warns that ignoring them [may lead to silent loss of data](https://man7.org/linux/man-pages/man2/close.2.html). Mend would stop the program instead.
- **A function that returns the arguments,** as in [Rust](https://doc.rust-lang.org/std/env/fn.args.html), or a variable, as in [Go](https://pkg.go.dev/os#pkg-variables). Then any function can depend on them without showing it. Both also put the program's name first. Rust's page says it can be set to any text and might not even exist.
- **Ask for permission in the types.** In [Austral](https://austral-lang.org/spec/spec.html), `main` gets a value that a function needs before it can open files. This shows more than an effect does, because a program can hand out less than everything. It also adds a parameter to every function on the way. `@deny(io)` and [lists of effects](0008-modules.md#effects-at-the-boundary) come first. This proposal does not rule it out.
- **Read a whole file at once.** Shorter for small files, but `summary` reads files larger than memory. Such a function can be written in the library with `open` and `read`.

## Open questions

The first three decide how programs look. They were decided on 30 December 2026, as suggested. For the others, the proposal follows the suggestion until a program shows that it is wrong.

1. **Where do files come from?** Suggested: a module `system` in the compiler. The other choice is a library file with C next to it, which is less work and keeps contracts trusted.
2. **How does a program get its arguments?** Suggested: `fn main(arguments: [str])`, without the program's name. The other choice is a function that can be called anywhere.
3. **What happens when reading or writing fails in the middle?** Suggested: the program stops with a message, like `print`. The other choice is a result that the program has to check. Without enumerations, nothing would make it check.
4. **Does `io` need to be split** into reading, writing and stopping? Suggested: not yet. A list such as `@deny(io)` stays short, and splitting later breaks no program that denies `io`.
5. **Should `create` refuse to empty a file that exists?** Suggested: no, but a second function could, once a program needs it. The same goes for adding to the end of a file.

Not part of this: folders, deleting and renaming, moving inside a file, the time, the network, and Windows.

## Order of work

Each step goes to Anvil first, in Python and Rust, with programs that must run and programs that must be rejected.

1. **`main(arguments: [str])` and `stop`.** *Done:* both compilers and the interpreter agree, also on an argument that is not UTF-8. The check for that agrees with Python's on every mix of up to four bytes from the edges of what UTF-8 allows.
2. **`File` with `input`, `output`, `errors`, `read` and `write`.** *Done:* `wc`, `sort` and `summary` have no C left and pass their tests, and the time is within the goal above.
3. **`open` and `create`.** Done when `summary` takes a file name, and tests cover a missing file, a folder, a file without permission and a full disk where the system can imitate one.
