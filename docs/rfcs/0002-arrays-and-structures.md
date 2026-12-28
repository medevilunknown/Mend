# RFC 0002 · Arrays and structures

Status: Draft, implemented · Date: 2026-12-28

Arrays work since [Anvil #20](https://github.com/medevilunknown/ANVIL/pull/20), structures and nesting since [Anvil #21](https://github.com/medevilunknown/ANVIL/pull/21). The specification has the rules for [arrays](../SPEC.md#arrays) and [structures](../SPEC.md#structures). The `copy` effect works since [Anvil #22](https://github.com/medevilunknown/ANVIL/pull/22). Every step is done, and the [open questions](#open-questions) remain. Comments are welcome in [issue 6](https://github.com/medevilunknown/Mend/issues/6).

## Problem

A Mend program can hold a fixed number of whole numbers, each with its own name. It cannot hold a table, a list of points or the state of a game. Finding all primes below a million with a sieve is impossible, and so is almost every real program.

Other languages solve this and add two problems that Mend exists to avoid: reading outside an array, and copies that nobody sees.

## Proposal

Arrays and structures of fixed size, without a heap and without references.

```rust
struct Point { x: i64, y: i64 }

fn mirrored(p: Point) -> Point {
    return Point(x: -p.x, y: p.y)
}

fn main() {
    let mut composite = [1000 of false]
    let mut count = 0
    let mut i = 2
    while i < composite.len {
        if !composite[i] {
            count = count + 1
            let mut k = i * i
            while k < composite.len {
                composite[k] = true
                k = k + i
            }
        }
        i = i + 1
    }
    print(count)

    let corners = [Point(x: 0, y: 0), Point(x: 3, y: 4)]
    print(mirrored(corners[1]).x)
}
```

This prints `168` and `-3`.

### Syntax

| | |
| --- | --- |
| `[8 of i64]` | The type: eight `i64` values. The length is a positive integer literal |
| `[1, 2, 3]` | An array with these elements. All have the same type |
| `[8 of 0]` | An array with eight copies of one value |
| `a[i]`, `a[i] = 5` | Read, and write if `a` is `let mut`. `i` is an `i64` |
| `a.len` | The length, known when compiling |
| `struct Point { x: i64, y: i64 }` | A structure, declared next to functions. `struct` becomes a reserved word |
| `Point(x: 1, y: 2)` | A value. Every field once, by name, in any order. Evaluated in the order written |
| `p.x`, `p.x = 5` | Read, and write if `p` is `let mut` |

They can be nested: `game.players[2].score = 10`. A structure cannot contain itself. A structure and a function cannot share a name.

*Added while building it:* in `a[f()].x = g()`, the place comes first with its index checks, then the value. A type takes at most 256 MiB and 128 levels, so that a few short lines cannot describe something larger than the computer.

`[8 of i64]` is not `[i64; 8]` as in Rust, because Mend has no semicolons and explains so when you type one. `Point(x: 1)` is not `Point { x: 1 }`, because `if p == Point { ...` would be ambiguous.

### Values

An array or structure is a value like `i64`. `let b = a` makes `b` independent of `a`. Two names never refer to the same data, so there is nothing to track and nothing can dangle.

**Passing to a function never copies.** Parameters cannot be assigned and there are no references, so the function cannot change the value and nobody else can change it during the call. The compiler passes an address, and no program can tell.

`==`, `!=` and `print` do not take arrays or structures at first.

### Outside the array

An index below 0 or not below the length stops the program, in every build:

```text
trap: index out of range at 4:11
```

If the index is a literal, it is an error when compiling:

```text
E0305  index 3 is outside an array of 3
```

### Copies are an effect

Some copies remain: `let b = a`, `b = a`, `game.board = board`, `[8 of p]` or `Pair(a: p, b: p)` for an existing `p`, and `return` of a value that has a name. They are easy to write without noticing. So `copy` joins the effects of [RFC 0001](0001-resource-contracts.md):

```rust
@deny(copy)
fn step(board: [4096 of i64]) -> i64 { ... }
```

A function has the effect if it, or anything it calls, copies an existing array or structure. `anvil effects` also shows the size: `copy of 32768 bytes at 7:13`. Creating a value, passing it and reading one `i64` out of it are not copies.

*Changed while building it:* `a = f(a)` also copies. The new value is finished elsewhere, because `f` still reads the old one. This proposal did not list that copy, and leaving it out would make the promise untrue. So it counts, and the error gives the reason. `a = f(b)` makes the value directly in `a` and copies nothing.

The rule describes the source, not what the optimizer makes of it. That matches decision 004: a promise should not depend on the optimization level.

### Layout

Elements lie next to each other in order. Fields lie in the order written, aligned as in C. The compiler never reorders them. This lets a programmer reason about memory now, and lets structures cross the C boundary later.

### Large values

A named value lives on the stack. A million `i64` values need 8 MB, which is often the whole stack. Anvil knows how much each function needs, so its check before a call has to include that amount, also for functions that call nothing, and for `main`. Such a program then stops with a message instead of crashing.

*Changed while building it:* the message is `arrays do not fit on the stack`. The existing one, `too many nested calls`, would be wrong for a program without any. The check leaves out functions that call nothing and have less than 1024 bytes of arrays.

## Errors

| Program | Result |
| --- | --- |
| `[1, true]` | E0300, type mismatch |
| `let a: [3 of i64] = [1, 2]` | E0300, the length is part of the type |
| `a[0] = 1` where `a` is not `let mut` | E0302 |
| `[1, 2, 3][3]` | E0305, new: a literal index outside the array |
| `Point(x: 1)` | E0301, a field is missing |
| `p.z` | E0207, new: unknown field |
| `struct A { a: A }` | E0208, new: contains itself |

## Costs

- **Time for index checks:** too small to see in [experiment 003](../../experiments/003). In a sieve the C compiler removed all of them. The run was on one busy machine, so this rules out a large cost, not a few percent.
- **Time for copies:** about 0.1 µs for 8,000 bytes in the same experiment. In a function that reads one number, that was nearly all of the time.
- **Compile time:** not measured.
- **Readers** learn one keyword, two kinds of brackets and one rule: `=` copies, a call does not.
- **Programs that use `struct` as a name** stop compiling.

## What is left out

Lengths chosen while running, slices, a heap, methods, generics, enumerations, and functions that work for arrays of any length. The last one hurts: a sort must name its length. It should come with slices.

A function also cannot change an array in place. It returns a new one, which costs a copy. See question 1.

## Alternatives

- **Do nothing.** Every project we would like to write in Mend needs this first.
- **References from the start.** More powerful, but it needs ownership rules to be safe. Those need [their own RFC](../ROADMAP.md).
- **Copy at every call,** as C does for structures. Simple to explain, slow without a warning.
- **No check on the index,** as in C. Reading other memory is undefined behaviour, and Mend has none.
- **Wrap around or return a default.** Hides the mistake.

## Open questions

1. **Changing in place.** A later step could be `fn sort(mut a: [100 of i64])`, called as `sort(mut table)`. The caller lends the variable and cannot use it twice in the same call. Is that enough until there is ownership? An in-place sort and a matrix product would show it. *Continued in [RFC 0003](0003-changing-in-place.md).*
2. **Should an index check be an effect,** like `arithmetic`? Almost every function with an array would have it, so denying it is only useful once checks can be proven unnecessary.
3. **Is `copy` too strict for small structures?** Copying a `Point` costs as much as two numbers. A size limit would help, but it adds a number that people must know.
4. **`[8 of i64]` or something more familiar?** A [usability session](../../usability) could compare both.

## Order of work

Each step lands in both Anvil versions with corpus programs and generated tests.

1. Arrays of `i64` and `bool`, index checks, passing by address, and the larger stack check. *Done, also for `str`*
2. Structures and nesting. *Done*
3. The `copy` effect. *Done*
4. The sieve in Mend Bench, against C with and without checks. *Done early, see the [scorecard](../SCORECARD.md#speed)*
