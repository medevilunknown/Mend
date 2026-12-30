# RFC 0006 · Memory that is asked for

Status: Draft · Date: 2026-12-28 · Decisions: 2026-12-28

**Parameters of type `[T]` work** since Anvil `e629299`, see the [specification](../SPEC.md#arrays-of-any-length), `print` allocates nothing since `03d8815`, [`new`, one owner and `move`](../SPEC.md#memory-and-owners) work since `93135b2`, [`@deny(alloc)`](../SPEC.md#contracts) works since `0574cb7`, and [structures that own arrays](../SPEC.md#structures-that-own-arrays) work since `8c245ea`. All five steps are built. This proposal covers the heap, who owns memory, and `@deny(alloc)`, the promise from [RFC 0001](0001-resource-contracts.md) that Mend is meant for.

## Problem

Every array in Mend has a length that is written in the program, and it lives on the stack.

- **Large data does not fit.** `let mut composite = [10000000 of false]` stops with `trap: arrays do not fit on the stack` on a Mac with its usual 8 MB.
- **The size of the data is not known.** A program that reads a file has to guess the largest one.
- **A function works for one length.** `fn sum(a: [3 of i64])` rejects four numbers. A sort has to be written again for each table.
- **The main promise is empty.** A Mend function cannot allocate, so `@deny(alloc)` would rule out nothing.

## Proposal in short

1. `[T]` is an array whose length is chosen while the program runs.
2. **`new` is the only thing in Mend that allocates.** Searching for that word finds every place.
3. Each array made with `new` has one owner. It is freed where the owner ends. There is no garbage collector, no reference counting and nothing to free by hand.
4. Functions can look at an array or change it for the time of a call, as today. Giving it away is written `move`.
5. `alloc` and `free` are effects, so `@deny` can rule them out.

## Making an array

```rust
fn main() {
    let n = 10000000
    let mut composite = new [n of false]
    composite[4] = true
    print(composite.len)
}
```

- `new [n of x]` makes an array of `n` elements, and `n` can be any `i64`. Zero is allowed. A negative number stops the program with `trap: negative array length`.
- `new a` makes a new array with the elements of `a`, which can have a fixed length or not. So does `new [3, 1, 2]`.
- Every element has a value from the start. There is no uninitialized memory.
- Indexes are checked as always, and `a.len` is an `i64`.
- If there is no memory, the program stops with `trap: not enough memory`. See [question 3](#open-questions).

An element can be a number, a `bool`, a `str`, or a structure or fixed array of these. It cannot contain another `[T]` in the first version, so there are no lists of lists and no trees yet. That keeps freeing simple: it never recurses, and the compiler knows how many arrays there are.

## Functions for every length

A parameter of type `[T]` accepts any array of `T`, on the stack or not:

```rust
@deny(alloc, copy)
fn sum(a: [i64]) -> i64 {
    let mut total = 0
    let mut i = 0
    while i < a.len {
        total = total + a[i]
        i = i + 1
    }
    return total
}

fn main() {
    print(sum([1, 2, 3]))
    print(sum(new [1000 of 1]))
}
```

The function gets the address and the length. It can only look at the array, and only until it returns.

With `mut` it can change the elements, as in [RFC 0003](0003-changing-in-place.md): `fn sort(mut a: [i64])`, called as `sort(mut table)`. It cannot replace the whole array, because the caller's array may have a fixed length.

**A look cannot be kept.** It cannot be returned, stored in a structure or given a name. That is why Mend needs no lifetimes, neither written nor inferred. The price is in [Costs](#costs).

## One owner

A variable or a field of type `[T]` owns its array.

```rust
fn squares(n: i64) -> [i64] {
    let mut a = new [n of 0]
    let mut i = 0
    while i < n { a[i] = i * i i = i + 1 }
    return a
}
```

`return a` gives the array to the caller. Everywhere else, giving it away is written out:

```rust
let a = squares(10)
let b = a            // error: write `move a` to give it away or `new a` to copy it
let c = move a       // c owns it now
print(a[0])          // error: a was given away
```

A function that takes an array for good says so, like `mut` on both sides: `fn keep(move a: [i64])`, called as `keep(move table)`.

**When it is freed:**

- At the end of the block in which its owner was declared, or at a `return` that leaves it.
- When its owner gets a new value, after the new value is finished.
- An array without a name, as in `sum(new [1000 of 1])`, is freed after the statement or condition that made it.
- If it is given away in one branch of an `if`, it is freed at the end of the other branch, and the name cannot be used afterwards. So the compiler always knows the place, and the program carries no flag for it. [Rust keeps such a flag](https://doc.rust-lang.org/nomicon/drop-flags.html) when a variable is only sometimes initialized.

A `trap` ends the program without freeing anything. The system takes the memory back.

**What cannot be given away:** a parameter without `move`, a part of something such as `text.bytes`, and a variable from outside a loop, unless the loop gives it a new value first.

**In one call,** `move` counts as lending. `f(a, move a)` is E0308, like `f(a, mut a)`.

**In an assignment to an element,** the value cannot lend or give away the variable that owns the array:

```rust
text.bytes[0] = f(mut text)     // error
```

Mend finds the place first and then computes the value. `f` could give `text.bytes` a new array, and the old place would be freed memory. With a fixed array the same line is safe and stays allowed.

### Structures

A structure can have a field of type `[T]`. Then it has an owner too, and `let b = a` is an error for it. Assigning to the field frees the old array. That is enough for a text that grows:

```rust
struct Text { bytes: [u8], used: i64 }

fn add(mut text: Text, byte: u8) {
    if text.used == text.bytes.len {
        let mut more = new [2 * text.used + 16 of u8(0)]
        let mut i = 0
        while i < text.used { more[i] = text.bytes[i] i = i + 1 }
        text.bytes = move more
    }
    text.bytes[text.used] = byte
    text.used = text.used + 1
}
```

There is no built-in `push`. It would allocate on some calls and not on others, and the reader would not see it. A library can offer `add` as above, and `anvil effects` shows that it allocates.

## The promise

```rust
fn smooth(mut x: [i64]) {
    let old = new x
    let mut i = 1
    while i < x.len {
        x[i] = (old[i - 1] + old[i]) / 2
        i = i + 1
    }
}

@deny(alloc)
fn update(mut x: [i64]) {
    smooth(mut x)
}
```

This is the hidden allocation from [experiment 002](../../experiments/002). The compiler would say:

```text
update.mend:10:7: error[E0400]: update denies alloc but can reach it
note: update calls smooth
note: smooth makes a new array
```

The fix is to bring the memory along: `fn smooth(mut x: [i64], mut old: [i64])`. The caller makes `old` once and uses it for every frame.

- **`alloc`** is the effect of `new`, also if the length is zero or the C compiler removes the array later.
- **`free`** is the effect of every place where an owner can end, including the closing brace of a function and an assignment. The note names the variable and the place. `@deny(alloc)` alone allows it, `@deny(alloc, free)` rules out both.
- **`copy`** is an effect of `new a` as well.
- **C functions** are unknown for both, and need `@assume(no alloc)` or `@assume(no free)`. Existing programs do not change, because no contract denies these effects yet.

### Memory that Mend's own code asks for

The promise has to hold for the whole program, so we counted. On macOS, the first `print` of a program makes the C library allocate 64 KB for its output. After that, a thousand more calls allocate nothing.

So `print` allocated when this was written. Before `@deny(alloc)` can be called verified, a Mend program must give the C library a fixed buffer when it starts, and a test must count that `print` then allocates nothing, on macOS and Linux. If that fails, `print` gets the effect `alloc`.

*After building it:* the count is zero. For whole numbers and text the buffer was enough. For fractions the C library allocates its own memory, so Anvil now finds the digits itself.

What the system allocates before `main` is outside the promise. The stack is too: `alloc` is about the heap.

## C functions

An array of type `[u8]` or `[i64]` goes to C like one with a fixed length: as an address, `const` unless it is lent with `mut`. The length is not passed along. So `fn read_input(mut bytes: [u8], room: i64) -> i64` works for every size.

C cannot take an array for good, and cannot return one. Memory that a C library allocates stays in C, behind functions of its own. `move` in an `extern` is an error.

## Errors

| Program | Result |
| --- | --- |
| `let b = a`, where `a` owns an array | E0312: write `move a` or `new a` |
| Using `a` after `move a` | E0313: `a` was given away here, with the place |
| `move` of a parameter, a part, or a variable from outside the loop | E0314, with the reason |
| `f(a, move a)`, `text.bytes[0] = f(mut text)` | E0308 |
| `keep(table)` where the parameter says `move` | E0307: write `move` before it |
| `let v = [n of 0]` where `n` is not a literal | E0100: write `new` before it |
| `[[i64]]`, or an array of structures with a `[T]` | E0311: not supported yet |
| `move text.bytes`, a part of an owner | E0314: it cannot be given away without `text` |
| A structure that owns more than 256 arrays | E0306 |

## Costs

- **Readers** learn two words, `new` and `move`, and that `[i64]` owns in a `let`, a field or a result, and only looks in a parameter.
- **Existing programs** cannot use `new` and `move` as names any more.
- **Memory:** an owner takes 16 bytes for address and length, plus what the allocator of the system adds.
- **Time:** filling every new array. `new [n of 0]` can ask the system for zeros. `sum` for every length cannot use a known length to drop index checks, and Anvil keeps every index check on such an array: `ranges.py` understands `i < a.len` only if the length is known. Neither is measured. *Since then:* it understands it for every length.
- **What cannot be written:** a function that returns a view of a part, an iterator that holds its array, a structure that refers to another one, a list, a tree, a graph with pointers. Programs use indexes into one array instead. That is a real limit, and we do not know how much it hurts.

## How we would check it

A mistake here is a memory error, which Mend promises not to have. So the compiler's answer is checked by something else, in four ways:

1. **On the IR.** The place of each `free` is written into the IR. A separate step then follows every path and requires that each array is freed exactly once and not used afterwards.
2. **While running.** The interpreter marks freed arrays, stops at any use, and compares the number of `new` and `free` when `main` returns.
3. **In native code.** Generated programs run with [AddressSanitizer](https://clang.llvm.org/docs/AddressSanitizer.html), which finds the same mistakes in C.
4. **The promise.** The allocator of the system reports the allocations of real runs, as in experiment 002, and the C compiler reports which functions are running. A function that denies `alloc` and allocates is a bug in Anvil.

## Alternatives

- **Do nothing,** and allocate in C. Then the memory is outside everything Mend checks.
- **Garbage collection or reference counting.** Easier to write. When memory is freed, and what an assignment costs, is no longer visible in the program. That is the opposite of the goal.
- **References as values, as in Rust.** They allow everything that is missing above. They need lifetimes, and mistakes in such rules are easy to make: Blood's authors [list unsafe programs](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/.github/SECURITY.md) that theirs still accepts. The step from this proposal to references stays open. The other way would break programs.
- **Parameters that look, change or take.** [Hylo](https://docs.hylo-lang.org/language-tour/functions-and-methods) has `let`, `inout` and `sink`, and [Swift](https://github.com/swiftlang/swift-evolution/blob/main/proposals/0377-parameter-ownership-modifiers.md) has `borrowing`, `inout` and `consuming`. This proposal is closest to those. Hylo's examples do not mark a value that is given away at the call. Mend would.
- **Freeing by hand, with a check that nobody forgets.** In [Austral](https://austral-lang.org/linear-types) a value of such a type must be used exactly once. Every `free` is then visible, and there is more to write. In Mend the effect `free` shows the places instead.
- **Allocators as parameters.** A function without one cannot allocate through it. The contract gives the same answer without the extra parameter. Other allocators, and arenas that free many arrays at once, could come later. Passing in a buffer covers the common case.

## Open questions

1. **Should `move` be written?** The compiler knows it anyway, and could give away `a` in `let b = a`. Written, a reader sees where a name ends. **Decided: written, like `mut`.** A [usability session](../../usability) could compare them.
2. **Is one type for owning and looking confusing?** `[i64]` in a parameter only looks. A second spelling would be clearer and is one more thing to learn. **Decided: one type.**
3. **What happens when there is no memory?** Stopping is simple, and wrong for a server or an editor. A result that can be missing needs a type that Mend does not have. **Decided: stop for now, add a second way later.** On Linux the program may not find out: in its [default mode](https://www.kernel.org/doc/html/latest/mm/overcommit-accounting.html) the kernel refuses only requests that are obviously too large. It can then stop the program later, when the memory is used.
4. **Parts of an array.** `sum(a[2..5])` would fit the same rules, since a part is an address and a length too. It should follow soon, but not in the first step.
5. **Lists of lists and trees.** They need a way to free many arrays without filling the stack. Which program needs them first?
6. **Text.** A `str` is a constant. Is text that grows a structure like `Text`, or part of the language? That needs its own proposal.

## Order of work

1. Parameters of type `[T]` for arrays that exist today, with and without `mut`. No heap yet. *Finished when* one sort works for two lengths. **Done.**
2. The fixed output buffer, and the test that counts what `print` allocates. **Done.**
3. `new`, one owner, `move` and freeing, with the first three checks above. **Done.** Two rules were added while building it. `move` is also rejected after `&&` and `||`, because that part does not always run. And the C compiler can remove an array that nothing uses, so a program that asks for too much memory does not always stop.
4. `alloc` and `free` as effects, `@assume` for both, and `--test-claims` for `no alloc`. **Done.** The compiler rejects `update` above with the error shown and accepts the fixed version, and [a count of real allocations](https://github.com/medevilunknown/ANVIL/blob/main/tests/test_effects.py) agrees. It showed one thing: clang can move the `free` of a caller into a function that it puts inside the caller. The promise is about the program, not about the exact moment.
5. Fields of type `[T]`, and one application that reads input of any size. **Done.** [`sort`](../../apps/sort) reads all of its input into a growing `Text`. Two rules became clear while building it. A part of a structure cannot be given away, because a function that is lent the rest would find a hole. And the rule for `text.bytes[0] = f(mut text)` also covers an index, as in `text.bytes[f(mut text)]`.
