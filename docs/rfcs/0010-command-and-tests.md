# RFC 0010 · The mend command and tests

Status: Draft, implemented · Date: 2026-12-30

The three [steps](#order-of-work) are done. The [first four questions](#open-questions) are decided. The first was decided again in [RFC 0011](0011-packages.md#open-questions): the command is now called `mendlang`. This text keeps the old name.

## Problem

*This describes Mend before the first step.* Starting and testing a Mend program is harder than writing one:

- **The command is long.** `python3 compiler/anvil.py run examples/main.mend` only works in the folder of this repository. From anywhere else it needs the full path.
- **A test needs its own `main`.** It prints something, and another program has to compare that with what should have come. The tests of [`lib`](../../lib) are 341 lines of Python for that reason. Someone who only knows Mend cannot test a function.
- **Private functions cannot be tested** from another file, because only `pub` functions can be imported.
- **Examples miss cases.** This function looks right, and gives the right answer for `[1, 5, 3]`:

```mend
fn largest(values: [i64]) -> i64 {
    let mut best = 0
    let mut i = 0
    while i < values.len {
        if values[i] > best { best = values[i] }
        i = i + 1
    }
    return best
}
```

For `[-1]` it returns 0. The person who wrote it did not think of negative numbers, so there is probably no test with one either.

## Proposal

### The command

| Command | What it does |
| --- | --- |
| `mend check rows.mend` | Reports errors and runs nothing. The file needs no `main` |
| `mend run rows.mend table.csv` | Compiles and runs. Everything after the file goes to the program |
| `mend build rows.mend` | Writes an executable to `build/` |
| `mend test rows.mend` | Runs the [tests](#a-test) |

Options stand before the file, so the program's arguments need no `--`. The options for C code, `--cc`, `--with` and `--lib`, work as they do in Anvil. Everything else, such as `emit-c` and `effects`, stays in `anvil`, which does not change.

`mend` is a file in the main folder of this repository. It uses the included compiler and needs what the compiler needs: Python 3.9 and, except for `check`, a C compiler. It installs nothing. To use it from every folder, a person makes one link to it:

```sh
ln -s "$PWD/mend" ~/.local/bin/mend
```

### A test

A test is a function with `@test` in front. It can stand in any file, next to what it tests, and can use the private functions there:

```mend
import expect from system

@test
fn finds_the_largest() {
    expect(largest([1, 5, 3]) == 5)
}
```

`expect` takes a `bool`. If it is `false`, the program stops with a trap, like a wrong index. If the argument compares two numbers, truth values or bytes, the message has both:

```text
trap: expected 0 == -1 at 14:5
```

**A test passes** if it returns. It fails if it traps, calls `stop`, or takes longer than ten seconds.

- A test has no result, no `pub` and no `mut` or `move` parameter. It can have a contract, such as `@test @deny(alloc) fn`.
- Only a test can call a test.
- `@test` is not a reserved word. Programs can still have a function named `test`.
- `check`, `run` and `build` check tests like all other code, but leave them out of the program. Anvil already does that with functions nobody calls.
- `expect` can be used outside tests too, and is never removed there. It has none of the effects.

### Which tests run

`mend test rows.mend` runs the tests in `rows.mend` and in every file that it imports by path, directly or not. The library is not included. To test a library file, name it. `main` does not run, and the file does not need one.

This follows from [how imports work](0008-modules.md#finding-a-file): paths start at the folder of the file given to the compiler. Without that file, a tool cannot know what a path means. A file that nothing imports is therefore not tested. The command can take several files.

Each test starts with empty standard input, in the current folder. One that fails does not stop the others. What a test prints is shown only if it fails. The exit status is 0 if all passed, and 1 if one failed or there were none, so that a wrong name does not look like success.

### Tests that search for a mistake

A test can have parameters. Then `mend test` chooses the values:

```mend
@test
fn largest_is_inside(values: [i64]) {
    if values.len == 0 { return }
    expect(contains(values, largest(values)))
}
```

The test says what has to be true for every array. It runs 1,000 times with different ones. For the function above, the report would be:

```text
rows.mend  finds_the_largest  passed
rows.mend  largest_is_inside  failed
    trap: expectation failed at 27:5

    the smallest case found, from seed 1:

    @test
    fn largest_is_inside_again() {
        largest_is_inside([-1])
    }

1 passed, 1 failed
```

- **Types.** `i64`, `u8`, `f64`, `bool`, `str`, structures, and arrays of these, also of any length. A `File` is an error, because no value for it can be chosen.
- **Values.** Small ones and those at the edges come more often: 0, 1, -1, the smallest and largest `i64`, infinity, empty text and empty arrays. They are the same on every system.
- **A smaller case.** When a test fails, the command tries shorter arrays and numbers closer to zero, as long as the test still fails. That gives `[-1]` instead of forty large numbers. It is the smallest case found, which need not be the smallest there is.
- **Repeating.** The seed is always 1 unless `--seed` gives another, so a second run finds the same. The report is also a test. Pasted into the file, it checks this case from then on, whatever the seed. If a value cannot be written down in Mend, the report says so and gives the seed.
- **More.** `--runs 100000` searches longer.

The values for one test depend on the seed and the name of the test only. Adding a test does not change what the others get.

A test that passes has not proven anything. It found no mistake in 1,000 tries, and the report says how many there were.

## Errors

| Code | Case |
| --- | --- |
| E0209 | *New.* A test has a result, `pub`, or a parameter for which no value can be chosen, or something that is not a test calls it |
| E0100 | `@` with another word than `deny`, `assume` or `test` |
| E0503 | A test is imported. It is private to its file |

## Costs

- **To learn:** four commands, `@test` and `expect`.
- **To read:** files with tests are longer.
- **At run time:** nothing, because tests are not in the program.
- **When compiling:** tests are checked each time. How much that costs has to be measured.
- **When testing:** one compilation for each file named. Today `run` takes about 0.4 seconds for a ten-line program on an M2 with clang, and nearly all of that is the C compiler. The goal is less than one second for a file with ten tests of 1,000 runs each, if the tests themselves are short.
- **In the compiler:** both compilers learn `@test`, `expect` and the new error. Choosing values, making them smaller and reporting is one program in Python at first, like the interpreter.
- **In existing programs:** nothing changes.

## Alternatives

- **Do nothing.** Tests stay in Python. For comparing `exp` with 60-digit arithmetic that is still right, and those tests stay.
- **Files for tests only.** In Go, tests are functions whose names begin with `Test` in files that [end in `_test.go`](https://pkg.go.dev/testing#pkg-overview). In Mend such a file could not reach private functions. Anyone who prefers separate files can still import into one.
- **Tests with a sentence as a name.** Zig has [`test "name" { }`](https://ziglang.org/documentation/master/#Zig-Test) at the top level of a file. It reads well, but needs a new word in the language and has no place for parameters. Rust marks functions [with `#[test]`](https://doc.rust-lang.org/book/ch11-01-writing-tests.html#structuring-test-functions), and Mend already writes contracts with `@`.
- **A library for choosing values.** Without closures and generics, Mend cannot express one. The types of the parameters already say what is needed.
- **Keep failing cases in files.** Go's fuzzing [writes them to `testdata/fuzz`](https://go.dev/doc/security/fuzz/#failing-input), and proptest [recommends keeping its files of seeds](https://proptest-rs.github.io/proptest/proptest/failure-persistence.html) with the code. Hypothesis keeps a local database, and [recommends a written example](https://hypothesis.readthedocs.io/en/latest/tutorial/replaying-failures.html#prefer-example-over-the-database-for-correctness) where a case must be checked every time. Mend would go straight to the written example. No folder appears that needs explaining.
- **Test every file in a folder.** Convenient, but paths in imports would need a second meaning, or a file that marks the project. Packages may bring one.

## Open questions

The first four decide what people type and write. They were decided on 30 December 2026, as suggested.

1. **Is the command called `mend`?** Mend.io, which sells security scanners, already has [a command with this name](https://docs.mend.io/platform/latest/download-the-mend-cli), and its instructions put it at `/usr/local/bin/mend`. Suggested: keep `mend`, since nothing is installed without the person making the link, and they can choose another name for it. That has to be decided again before Mend is offered through a package manager. The other choice is a name that is still free, such as `mendc`, if a search confirms that. This is about avoiding confusion and is not legal advice about the name.
2. **How is a test written?** Suggested: `@test fn`, in any file. The other choice is `test "a sentence" { }`.
3. **How are values chosen?** Suggested: from the types of the parameters. The other choice is to leave this out and only have tests with fixed values, which is much less work.
4. **Is the seed fixed?** Suggested: yes, so that the same code gives the same result, also in automatic checks. The other choice is a new seed each time. That finds more over the weeks, but a change can then fail because of a mistake that was there before. `--seed` allows both.
5. **How does a test say that a trap is right?** Mend promises to stop at a wrong index, and a library should be able to test that. Suggested: later, as `@test(trap)`, when a library needs it.
6. **What about cases that a test skips?** `if values.len == 0 { return }` counts as a run. If a test skips nearly everything, 1,000 runs mean little. An experiment has to show how often that happens before anything is added.

Not part of this: measuring speed, measuring which lines ran, running tests side by side, formatting, and packages.

## Order of work

Each step goes to Anvil first where it changes the compiler, with programs that must run and programs that must be rejected.

1. **`mend` with `check`, `run` and `build`.** *Done:* the quick start in the README uses it. Tests start it from another folder, through a link and by its name alone.
2. **`@test`, `expect` and `mend test`** for tests without parameters. *Done:* the examples of this proposal are under test, and a program with tests produces the same C as without them, apart from positions.
3. **Parameters, seeds and smaller cases.** *Done:* the search finds `[-1]` in the example above. It finds the mistakes in all of the [twelve small functions](https://github.com/medevilunknown/ANVIL/blob/main/tests/test_choosing.py) with known ones, and the tests that it writes for them fail too. Ten tests of 1,000 runs took 0.62 to 0.81 seconds in five tries, on an M2 with clang and with compiling. Mistakes that people did not plant are the better measure, and there are no numbers for that yet.
