---
number: 012
topic: Contracts
date: 2026-12-28
title: What does one innocent line cost?
description: Naming a row of a table made a program 20 times slower, but only with one compiler. Now Mend can rule it out.
---
This function adds up every fiftieth number in one row of a table:

```mend-part
fn row_sum(table: [200 of [500 of i64]], y: i64) -> i64 {
    let row = table[y]
    let mut total = 0
    let mut x = 0
    while x < row.len {
        total = total + row[x]
        x = x + 50
    }
    return total
}
```

It reads ten numbers. The first line also copies five hundred, because `row` is a new array that nobody else can change. You asked for a shorter name and got 4,000 bytes moved.

Does it matter? We called such a function a million times, with that line and without it:

| C compiler | Without | With |
| --- | ---: | ---: |
| Apple clang 21 | 2.4 ms | 3.0 ms |
| gcc 15.2 | 4.5 ms | 90.5 ms |

Clang noticed that nobody needs the copy and left it out. Gcc kept it, and the program took 20 times as long. Same source, same answer, same laptop.

If you had measured this with clang, you would have found nothing. The person who builds your program with gcc finds out for you.

## Say it, and the compiler checks it

A function in Mend can now promise that it does not copy:

```mend-part
@deny(copy)
fn row_sum(table: [200 of [500 of i64]], y: i64) -> i64 {
    let row = table[y]
```

The program no longer compiles:

```text
table.mend:1:7: error[E0400]: row_sum denies copy but can reach it
  1 | @deny(copy)
    |       ^^^^
table.mend:3:15: note: row_sum copies 4000 bytes
  3 |     let row = table[y]
    |               ^^^^^^^^
```

This version keeps the promise:

```mend
@deny(copy)
fn row_sum(table: [200 of [500 of i64]], y: i64) -> i64 {
    let mut total = 0
    let mut x = 0
    while x < table[y].len {
        total = total + table[y][x]
        x = x + 50
    }
    return total
}

fn main() {
    print(row_sum([200 of [500 of 1]], 3))
}
```

```output
10
```

The call passes 800,000 bytes and copies none of them. A function cannot change what it is given, so the compiler hands over the address.

As with [other promises](/promises.html), it covers everything the function calls. A copy three calls away gives the same error, with the way there.

## A copy we had forgotten

Our plan listed what counts as a copy: `let b = a`, `[a, a]`, handing back a value that has a name. While building it we found one more:

```text
flip.mend:7:7: error[E0400]: main denies copy but can reach it
  7 | @deny(copy)
    |       ^^^^
flip.mend:10:5: note: main copies 16 bytes, because the new value uses the old one
 10 |     p = flipped(p)
    |     ^^^^^^^^^^^^^^
```

`flipped` still reads the old point while it makes the new one. So the new one is made somewhere else first and then copied over. Nothing in the source looks like a copy.

We could have called this an internal detail. But then `@deny(copy)` would have been a promise with a secret exception, and this is the copy you are least likely to find yourself. So it counts, and the error says where it comes from.

`p = flipped(q)` needs no such detour. The compiler used to make one anyway. Now it writes the result directly into `p`.

## What it does not promise

It is about the source, not about the machine. If you deny copies, no array or structure that exists already is copied, whichever C compiler comes next. If you do not, there may be fewer than `anvil effects` shows, because the C compiler can remove some.

It is also strict. Copying two numbers counts like copying a million, and the error only tells you the size. Whether small copies should be allowed is an [open question](/research/arrays-and-structures/#open-questions).

And sometimes there is no way around the copy. A function that changes a large board has to return a new one. Changing it in place was next on the roadmap when we wrote this. *Update, the same day:* a function can now [change what its caller lends](/mend/docs/#lending).

## How we tested it

- The interpreter does not know what the compiler claims. It writes down every copy it really makes. In all test programs and 400 generated ones, it never copied where the compiler had claimed nothing.
- We put nine mistakes into the new code. The tests caught eight. The ninth forgot to look for the old value inside an index, as in `a = [0, b[a[0]]]`. A new test program now catches it.
- The times are the middle of 15 runs on one M2 laptop that was not idle, with a program made to show the effect. In a function that does more work, the same copy may disappear in the noise. [Programs and every run](https://github.com/medevilunknown/Mend/tree/main/experiments/004)

[The rules](/mend/docs/#contracts) · [The change](https://github.com/medevilunknown/ANVIL/pull/22) · [Try it in the playground](/playground/)
