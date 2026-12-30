---
number: 009
topic: Language
date: 2026-12-27
title: Can a function promise not to print?
description: One line says what a function must never do. The compiler checks everything it calls.
---
This program works out a score. The function `score` should only calculate, so its first line makes a promise: `@deny(io)`, no printing.

```mend-part
@deny(io)
fn score(hits: i64, misses: i64) -> i64 {
    return clamp(hits * 10 - misses)
}

fn clamp(n: i64) -> i64 {
    if n > 1000000 {
        return capped()
    }
    return n
}

fn capped() -> i64 {
    print("score capped")
    return 1000000
}

fn main() {
    print(score(12, 7))
}
```

The promise is broken, two calls away. Someone left a message in `capped`. The message appears only for scores above a million, so a test with normal scores would never show it. Without the first line, the program prints `113` and looks fine.

With it, the program does not compile:

```text
score.mend:1:7: error[E0400]: score denies io but can reach it
  1 | @deny(io)
    |       ^^
score.mend:3:12: note: score calls clamp
  3 |     return clamp(hits * 10 - misses)
    |            ^^^^^^^^^^^^^^^^^^^^^^^^^
score.mend:8:16: note: clamp calls capped
  8 |         return capped()
    |                ^^^^^^^^
score.mend:14:5: note: capped prints
 14 |     print("score capped")
    |     ^^^^^^^^^^^^^^^^^^^^^
```

Read it from top to bottom and you have the whole way from the promise to the cause.

## Three things to rule out

| Name | The function never |
| --- | --- |
| `io` | prints |
| `arithmetic` | uses an operator that can stop the program, such as `+` or `/` |
| `recursion` | starts a chain of calls that can come back to a function already in it |

*Update, 28 December:* there is a fourth, [`copy`](/one-line.html).

*Update, 30 December:* `alloc` and `free` rule out making and freeing [arrays whose length is chosen while the program runs](/mend/docs/#memory-and-owners).

You can list several: `@deny(io, recursion)`.

## How it knows

The compiler notes what each function does itself. Then it passes that on to the callers, and to their callers, until nothing changes. It never runs your program or guesses which way an `if` will go.

To see the result without making a promise, ask for it. For the same program without its first line:

```text
$ python3 compiler/anvil.py effects score.mend
score
  io          clamp at 2:12, capped at 7:16, print at 13:5
  arithmetic  * at 2:18
clamp
  io          capped at 7:16, print at 13:5
capped
  io          print at 13:5
main
  io          print at 18:5
  arithmetic  score at 18:11, * at 2:18
```

## What it costs

Nothing when the program runs. We removed the message, then compared the C code with and without the promise. Only the line numbers differed, because the promise takes up a line.

The compiler has more to do. Checking 8,764 generated lines used to take 229 ms with the Python version on an Apple M2 and now takes 294 ms, promises or not. The Rust version needs 21 ms.

## Where it is too strict

The compiler looks at what could happen, not at what does. It refuses `score` even in a program that never gets near a million points. `n + 1` counts as arithmetic that can stop the program, even where `n` is always small. When the compiler accepts a promise, it means every run.

## Do we believe it?

We test the claims against real runs. The interpreter records what each function in our test programs actually does, and a test fails if one did more than the compiler said. We also put nine faults into the new code on purpose. The tests caught all nine.

That is evidence, not proof. The test programs are small, and so is the language.

## What is missing

The promise we want most is “this never allocates memory”. Mend cannot allocate yet, so it cannot be broken either. We tried the idea on C code in [an earlier note](/hidden-allocation.html). Calls to C code will need a third answer besides yes and no: “I cannot tell”.

The idea is not new. Swift, Clang and SPARK can check promises of this kind, each in its own way. We want it to be an ordinary part of the language, with an error that shows the way.

[The rules](/mend/docs/#contracts) · [The change](https://github.com/medevilunknown/ANVIL/pull/18) · [The draft for memory](/research/resource-contracts/) · [Try it in the playground](/playground/)
