---
number: 005
topic: Compiler
date: 2026-12-27
title: Two checkers, one answer
description: We rewrote Anvil’s type checker in Rust. The hard part was knowing that it was the same checker.
---
This program has two mistakes. Which one should the compiler mention?

```mend-part
fn main() {
    let total = 1
    total = count
}
```

`total` was not declared with `mut`, so it cannot change. And nothing called `count` exists. Anvil reports one error at a time, and it picks the first:

```text
total.mend:3:5: error[E0302]: cannot assign to immutable binding total
  3 |     total = count
    |     ^^^^^
total.mend:2:9: note: declare it with let mut to allow assignment
  2 |     let total = 1
    |         ^^^^^
```

A checker that complained about `count` would not be wrong. It would be different, though, and that matters when you are replacing one checker with another.

## Why have two

Anvil started in Python because Python is quick to change and already on many machines. We want the lasting version in Rust. Moving a whole compiler at once means a long time with nothing to test, so we move one stage at a time. The lexer and parser went first. The type checker is the third piece.

The Python version still builds every program. The Rust version runs beside it, and the tests ask both the same questions.

## What has to match

For a program with a mistake, everything in the report: the code, the wording, the exact position and any notes.

For a correct program, silence would be weak evidence. A checker that accepts everything is silent too. So the Rust version prints what it worked out: the type of every expression, and for every name, where that name was declared. Python’s answers must be identical.

## Where the programs come from

The test suite has examples of each kind of error, but people write tidy examples. We also generate programs. A generator writes a correct one, then a second step swaps a token or two: a type for another type, a name for another name, `mut` for nothing. Most results still look like a program, and most of them are wrong in some way.

The regular tests compare 1,500 of these. We also ran 15,000 more once. The two checkers agreed on all of them.

## Testing the test

Agreement is only interesting if disagreement would show. So we broke the Rust checker on purpose, eight times, one bug at a time. We let functions change their parameters. We dropped a note. We allowed `==` on strings. The comparison caught all eight.

## The bug we did not plant

The port did break something, in the parser, which we had not meant to touch.

Error reports gained room for notes, so each one became larger. The parser calls itself for every nested parenthesis, and in Rust each of those calls reserves space for the error it might return. A test that feeds it 100,000 open parentheses ran out of stack before it reached the limit of 128 levels.

Now an error is stored elsewhere and each call keeps only a pointer to it. The debug build needs less stack than it did before the port.

## Is it faster?

Time to check a whole file, including starting the process, on an Apple M2:

| Lines | Python | Rust |
| ---: | ---: | ---: |
| 252 | 48.8 ms | 2.7 ms |
| 2,502 | 67.7 ms | 4.4 ms |
| 10,002 | 136.5 ms | 9.9 ms |

These are medians of five runs on one laptop, with generated code that repeats itself. On the small file, most of Python’s time is Python starting up. You will not notice any of this yet, because the Rust version cannot build a program.

## Try it

You need Rust and Python installed. This compares the two on every test:

```sh
git clone https://github.com/medevilunknown/ANVIL.git
cd ANVIL
python3 -m unittest tests.test_differential -v
```

The typed representation is next, and then C output. After that the Rust compiler can build its first program.

**Update, later the same day:** it can. [What happened when we tried `build`](/killed-program.html) And Anvil no longer stops at the first error. [What it leaves out](/one-typo.html)

[The Rust checker](https://github.com/medevilunknown/ANVIL/blob/60034c058273f7ea553025722dc0cbcf0cfed55fbe4a58f52ac02598286e3d51/crates/anvil-syntax/src/checker.rs) · [The Python checker](https://github.com/medevilunknown/ANVIL/blob/60034c058273f7ea553025722dc0cbcf0cfed55fbe4a58f52ac02598286e3d51/compiler/checker.py) · [Method and limits](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)
