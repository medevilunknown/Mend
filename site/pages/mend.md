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
- Three types with no implicit conversion: `i64`, `bool` and `str`
- Overflow, division by zero and recursion that is too deep stop the program and give the source position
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

[Learn the basics](/mend/learn/) · [Read the specification](/mend/docs/) · [Open the playground](/playground/)

## Proposed

[Resource contracts](/research/resource-contracts/) would let a function promise not to allocate, and have the compiler check everything it calls. This is a draft. We tested the idea on C code in [experiment 002](/hidden-allocation.html).

## Does not exist yet

Arrays, structures, floats, modules, packages, a standard library, heap allocation, ownership, concurrency and calls to other languages.
