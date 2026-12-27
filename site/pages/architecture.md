---
url: /anvil/architecture/
title: How Anvil works
description: Follow one function through the stages of the Anvil compiler.
kind: document
---
# How Anvil works

We will follow one function through the compiler. It doubles a number and adds one.

```mend
fn next(n: i64) -> i64 {
    return n * 2 + 1
}

fn main() {
    print(next(3))
}
```

```output
7
```

## 1. Words

The **lexer** groups characters into tokens: `return`, `n`, `*`, `2`, `+`, `1`. It drops spaces and comments. Each token remembers where it started and ended, and that position survives to the last stage. It is how an error can point at the right column.

## 2. Structure

The **parser** decides what belongs to what. Multiplication binds tighter than addition, so the tree has an addition at the top and the multiplication below it on the left.

```text
        +
       / \
      *   1
     / \
    n   2
```

## 3. Meaning

The **checker** connects each name to its definition and gives every expression a type. `n` is an `i64` because the parameter says so. Changing `1` to `true` stops here, with an error at that exact spot.

## 4. Small steps

**Lowering** flattens the tree into instructions that do one thing each. This is Anvil’s intermediate representation:

```text
fn next($0 n: i64) -> i64 {
  b0:
    %0: i64 = load $0                    ; 2:12
    %1: i64 = const 2                    ; 2:16
    %2: i64 = mul %0, %1                 ; 2:12 effects: trap
    %3: i64 = const 1                    ; 2:20
    %4: i64 = add %2, %3                 ; 2:12 effects: trap
    return %4                            ; 2:5
}
```

`$0` is a slot, a place that holds a named value. `%0` is a register, a result written once. The numbers on the right are the line and column. `trap` marks a step that can stop the program.

An `if` or `while` splits a function into several blocks with jumps between them. A **validator** then checks the result, including that every register has a value on every path that reads it.

## 5. C

The **emitter** writes one C statement for each step. Multiplication and addition call small helpers that check for overflow first. The system C compiler does the rest, and usually merges all of these steps back into a few machine instructions.

## Why not go straight to machine code?

C reaches many processors with a compiler you already have, and it gives us a reference to compare a future backend against. The cost is compile time. For 10,000 lines of generated Mend on an Apple M2, all of Anvil’s stages took about 142 ms and `cc -O2` took 556 ms. [Method and data](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)

[Try your own program](/playground/#ir) and switch between the stages.
