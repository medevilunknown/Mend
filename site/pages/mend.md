---
url: /mend/
title: The Mend language
description: What Mend is for, what works today and what does not exist yet.
---
# Mend

<p class="lead">A frame update should not quietly start allocating memory because a helper three calls away changed. Mend’s goal is a language where the compiler can tell you that it did, and where.</p>

That goal is ahead of us. This page separates what you can use from what we are still working out.

## Works today

- Functions, recursion, `if`, `while` and `return`
- `let` for values that stay fixed, `let mut` for values that change
- Four basic types with no implicit conversion: `i64`, `u8`, `bool` and `str`
- [Arrays](/mend/docs/#arrays) of a fixed size and [structures](/mend/docs/#structures), inside each other as you like
- Overflow, division by zero, an index outside an array and recursion that is too deep stop the program and give the source position
- `@deny`, a promise about what a function never does, checked through every call
- Native executables on macOS and Linux
- Syntax highlighting for VS Code, installed from the repository

```mend
fn gcd(a: i64, b: i64) -> i64 {
    if b == 0 {
        return a
    }
    return gcd(b, a % b)
}

fn main() {
    print(gcd(1071, 462))
}
```

```output
21
```

## Promises

```mend
@deny(io)
fn area(width: i64, height: i64) -> i64 {
    return width * height
}

fn main() {
    print(area(12, 5))
}
```

`@deny(io)` says that `area` never prints, neither itself nor through anything it calls. If someone adds a `print` three calls away, the program no longer compiles, and the error lists the calls that lead to it. You can also deny `arithmetic`, the operators that can stop a program, `recursion`, and `copy`, the [hidden copies](/one-line.html) of arrays and structures. [An example that goes wrong](/promises.html)

Mend can also [call C functions](/mend/docs/#calling-c) with numbers. The compiler cannot look into them, so a promise that depends on one needs your word for it: `@assume(no io)`. A test build stops the program if that turns out to be false. This is experimental.

[Install Mend](/mend/install/) · [Learn the basics](/mend/learn/) · [Read the specification](/mend/docs/) · [Open the playground](/playground/)

## Proposed

The same promise for allocation: a function that never allocates. Mend has no heap yet, so there is nothing to check. We tested the idea on C code in [experiment 002](/hidden-allocation.html).

## Does not exist yet

Floats, enumerations, modules, packages, a standard library, heap allocation, ownership, concurrency and calls to languages other than C.
