---
url: /changelog/
title: Changelog
description: Changes to Mend and Anvil. There are no numbered releases yet.
kind: document
---
# Changelog

Neither project has a release yet. Dates refer to changes on the main branch.

## 27 December 2026

**Mend**

- Draft [specification 0.1](/mend/docs/) and an RFC process
- Mend Bench, with a first comparison against C
- Experiment 002 on hidden allocations
- VS Code syntax highlighting
- This website and the playground

**Anvil** · [pull request 2](https://github.com/medevilunknown/ANVIL/pull/2)

- A type checker in Rust, tested against the Python version. It does not build programs yet
- A new README with a diagram of the compiler

**Anvil** · [pull request 1](https://github.com/medevilunknown/ANVIL/pull/1)

- Functions, recursion, conditions, loops and `let mut`
- `i64` and `bool`, with arithmetic that traps on overflow
- A typed representation, a validator and a reference interpreter
- Errors with codes and source excerpts, also as JSON
- A lexer and parser in Rust, tested against the Python version
- Breaking: `mut`, `if`, `else`, `while`, `return`, `true` and `false` are now reserved words

**Earlier the same day**

- First Anvil bootstrap: one `main` function, fixed strings and `print`
- Mend and Anvil identities, 42 interface icons
- Experiment 001 on temporary arrays
