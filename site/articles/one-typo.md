---
number: 007
topic: Compiler
date: 2026-12-27
title: One typo, one error
description: Anvil now reports all the name and type errors in a program. The work was in what it leaves out.
---
This program has three mistakes:

```mend-part
fn area(width: i64, height: i64) -> i64 {
    return width * hieght
}

fn main() {
    let total = area(3, 4)
    total = total + 1
    print("total: " + total)
}
```

Until now Anvil would tell you about `hieght` and stop. You fixed it, ran it again and heard about the next one. Now you get all three:

```text
area.mend:2:20: error[E0200]: unknown binding hieght
  2 |     return width * hieght
    |                    ^^^^^^

area.mend:7:5: error[E0302]: cannot assign to immutable binding total
  7 |     total = total + 1
    |     ^^^^^
area.mend:6:9: note: declare it with let mut to allow assignment
  6 |     let total = area(3, 4)
    |         ^^^^^

area.mend:8:11: error[E0300]: expected i64, found str
  8 |     print("total: " + total)
    |           ^^^^^^^^^
```

## Not stopping is the easy part

Here the only mistake is the spelling of `width`, the same way three times:

```mend-part
fn main() {
    let width = 4
    let size = widht
    print(size + 1)
    print(widht > 10)
    print(widht * 2)
}
```

A checker that simply carried on could complain about every line after the first. What is `size`? What is `widht`, the second time and the third? You would have to work out that all of it is one typo.

Anvil says one thing:

```text
size.mend:3:16: error[E0200]: unknown binding widht
  3 |     let size = widht
    |                ^^^^^
```

When it cannot know a type, it writes down “unknown” and never complains about that value again. It mentions a missing name once per function, and a missing `mut` once per variable.

## One we did not think of

We had a list of expected errors for every broken program in the tests. As soon as the new checker ran, one of them, `true < false`, gave two errors: the left side is not a number, and neither is the right.

Both are correct. But think of someone who expects `+` to join text, which Mend cannot do yet:

```mend-part
fn main() {
    print("Hello, " + "Mend")
}
```

That is one misunderstanding, so it should be one error. If both sides have the same wrong type, Anvil now mentions the left one.

## When you still get many

Change a parameter from `i64` to `bool`, and every call that passes a number is an error. We left that alone. The compiler cannot tell whether the calls are wrong or the parameter is, and the list shows you what the change affects. The terminal shows the first 20 and counts the rest.

A syntax error still stops everything. After a missing brace, the compiler can only guess where the next function starts, and a wrong guess produces errors that are not there.

## How we checked it

Anvil exists in Python and in Rust, and [both must say the same thing](/two-checkers.html). We gave them 18,000 generated programs, most of them changed in several places to break them, and found no difference. The old checker’s single error was always still in the new list.

We also broke the Rust version on purpose, in 11 ways. The tests noticed ten. The one they missed was about using the result of a function that returns nothing, so there is a test for that now.

Try it in the [playground](/playground/): misspell something, twice.

[The change](https://github.com/medevilunknown/ANVIL/pull/14) · [The issue](https://github.com/medevilunknown/ANVIL/issues/7)
