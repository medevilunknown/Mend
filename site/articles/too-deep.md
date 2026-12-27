---
number: 008
topic: Compiler
date: 2026-12-27
title: How deep is too deep?
description: A function that never stops calling itself used to crash without a word. Now it says where.
---
This program counts to a hundred million by calling itself:

```mend-part
fn count(n: i64) -> i64 {
    if n == 0 {
        return 0
    }
    return 1 + count(n - 1)
}

fn main() {
    print("counting")
    print(count(100000000))
}
```

Every call that has not finished needs a little memory, on a part of memory called the stack. The stack has a fixed size, often 8 MB. This program needs far more.

Mend used to crash here. No message, only status 139, which means that the system ended the program. If you sent the output to a file, even `counting` was missing, because it was still waiting to be written.

Now it stops in an orderly way:

```text
counting
trap: too many nested calls at 5:16
```

## Why not count the calls?

The obvious fix is a fixed limit. Our test interpreter has one, 1,000 calls.

But calls differ in size. A function with two variables needs a few dozen bytes for each call. One with thousands of variables needs many kilobytes. A limit that is safe for the second is needlessly strict for the first. The same function also needs a different amount after the C compiler has optimized it.

So Mend measures. When a program starts, it asks the system how large the stack is. Before a call, it compares its current position with that. If less than a quarter is left, it stops.

On our laptop, `count(300000)` works. Give the program a larger stack, and it can go deeper.

## Which calls are checked

A function that calls nothing cannot start a long chain. It uses some of the free quarter, and then it is done. Calls to such functions are not checked. If your program has no other kind, none of this code is in it.

## What it costs

Time on an Apple M2, median of 15 runs each, taking turns:

| Program | Before | After |
| --- | ---: | ---: |
| fib | 378.4 ms | 377.0 ms |
| primes | 60.3 ms | 60.2 ms |
| collatz | 171.7 ms | 173.3 ms |
| Ackermann, almost only calls | 870.8 ms | 884.8 ms |

The differences are about as large as those between two runs of the same program. We expected to see something in `fib`, which is made of calls, and did not.

## What can still go wrong

A single function whose variables fill more than a quarter of the stack can still crash the program. So can starting it with several megabytes of environment variables. We have only tested macOS and Linux. Elsewhere the program assumes a stack of 1 MB.

[The change](https://github.com/medevilunknown/ANVIL/pull/15) · [The issue](https://github.com/medevilunknown/ANVIL/issues/6) · [Known gaps](https://github.com/medevilunknown/ANVIL/blob/main/docs/architecture.md#known-gaps)
