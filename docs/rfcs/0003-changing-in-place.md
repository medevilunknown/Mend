# RFC 0003 · Changing in place

Status: Draft, implemented · Date: 2026-12-28

This answers question 1 of [RFC 0002](0002-arrays-and-structures.md#open-questions). Anvil implements it since [a313175](https://github.com/medevilunknown/ANVIL/commit/a3131759319947bea6c31b282c521bc129bbbd35bde6600722489fa7ed73c74d), and the [specification](../SPEC.md#lending) has the rules. The questions below stay open.

## Problem

A function cannot change an array that belongs to its caller. It has to return a new one:

```rust
board = step(board)
```

If the new board is made from the old one, this copies the whole board, even to change one number. Sorting, filling a table and updating a game all have this problem. `@deny(copy)` shows where it happens, but today the only way around it is to put everything in one function.

## Proposal

A parameter can be marked `mut`. The caller lends a variable to it, and says so too:

```rust
@deny(copy)
fn swap(mut a: [6 of i64], i: i64, k: i64) {
    let old = a[i]
    a[i] = a[k]
    a[k] = old
}

fn main() {
    let mut numbers = [5, 3, 9, -1, 3, 0]
    swap(mut numbers, 0, 5)
    print(numbers[0])
}
```

This prints `0`. Nothing is copied.

- **What can be lent:** a `let mut` variable, a `mut` parameter, or a part of one, such as `mut game.players[2]`. It must be an array or a structure. A function that computes a number returns it.
- **How long:** until the call returns. The function cannot keep it, because Mend has no references that could be stored.
- **What the function can do:** everything that is possible with a `let mut` variable, including `a = [6 of 0]` and lending it on to another function.
- **Both sides say `mut`.** Whoever reads `swap(mut numbers, 0, 5)` sees that `numbers` can change, without looking up `swap`.

### Not twice in one call

If a call lends a variable, no other argument can lend it or pass it, or a part of it, as an array or a structure:

```rust
merge(mut rows, rows)               // rejected
merge(mut rows[0], rows[1])         // rejected, although the parts differ
show(rows, sort(mut rows))          // rejected, sort changes rows before show gets it
set(mut rows[0], rows[1][0], 5)     // fine, rows[1][0] is a number and was read already
```

So a function never has two names for something that can change. A parameter without `mut` stays constant during the whole call, and passing it by address stays invisible. This is the reason for the rule, not a limit of the first version. The second example is such a limit, see question 1.

### Order

Arguments are still evaluated from left to right. A number that was read before a change keeps its value: `a[0] + bump(mut a)` uses the old `a[0]`. In `a[bump(mut a)]` the index comes first, and the element is read after the change.

`a = f(mut a)` finishes the result elsewhere and then copies it, like `a = f(a)`. It has the effect `copy`.

## Errors

| Program | Result |
| --- | --- |
| `swap(numbers, 0, 5)` | E0307, new: `swap changes this argument, write mut before it` |
| `swap([1, 2, 3, 4, 5, 6], 0, 5)` | E0307: it needs a variable |
| `print_all(mut numbers)` where the parameter has no `mut` | E0307: remove `mut` |
| `fn next(mut n: i64)` | E0307: return the new value instead |
| `swap(mut fixed, 0, 5)` where `fixed` is not `let mut` | E0302 |
| `merge(mut rows, rows)` | E0308, new: `rows is lent here and used by another argument` |

## Costs

- **Memory and time:** none at a call. It passes one address, as every array parameter does already. [Experiment 005](../../experiments/005) compares it with returning a copy.
- **Compile time:** a walk over the arguments of calls that lend something. Not measured.
- **Readers** learn that `mut` in a call means "this can change".
- **Existing programs** keep their meaning. `mut` is already reserved.
- **Effects:** a function that changes what it was lent has no effect for that. Its signature says so, and a caller cannot miss it.

## Alternatives

- **Do nothing.** Every program with a large value pays for a copy or becomes one long function.
- **Let the compiler remove the copy** when it can. Then a small edit brings the copy back and nobody is told. `@deny(copy)` would depend on the optimizer.
- **References as values,** as in Rust. They can also be stored and returned, and need lifetimes to be safe. That belongs with ownership.
- **`inout`, as in Swift.** Close to this proposal: the caller writes `&a`, and Swift [also forbids overlapping access](https://docs.swift.org/swift-book/documentation/the-swift-programming-language/memorysafety/). Mend uses the word it already has.
- **Pointers, as in C.** Two pointers can point to the same data, and nothing says so.

## Open questions

1. **Two different parts at once.** `merge(mut rows[0], rows[1])` is safe, because both indexes are literals and differ. Fields with different names are safe too. Should the compiler accept what it can see, or is one simple rule better? *Evidence from 31 December 2026:* [`unpack`](../../apps/unpack#what-was-missing-in-mend) keeps a file and its bytes in one structure, and `read(mut from.file, mut from.bytes, 0)` is refused. It needs an additional array for every 64 KB.
2. **Must the caller write `mut`?** It is more to type and makes the change visible. A [usability session](../../usability) could show whether people miss it or find it noisy.
3. **Can the C compiler use the rule?** No two parameters overlap if one can change, which is what `restrict` promises in C. That might make some loops faster and needs a measurement.

## Order of work

1. Done: both Anvil versions, with corpus programs, and generated programs that lend.
2. Done: a [comparison](../../experiments/005) with returning a copy, and an [in-place sort](https://github.com/medevilunknown/ANVIL/blob/main/tests/conformance/run/lend_sort.mend) that passes `@deny(copy)`.
3. Done: a program with structures in Mend Bench, [`particles`](../../bench/workloads/particles.mend).
