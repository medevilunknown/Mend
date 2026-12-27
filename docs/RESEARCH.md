# Research index

Only sources that were read are listed, with the date. A topic without an entry has not been studied.

| Source | Read | What it says | What we took from it |
| --- | --- | --- | --- |
| [Clang Function Effect Analysis](https://clang.llvm.org/docs/FunctionEffectAnalysis.html) | 2026-12-27 | `nonallocating` and `nonblocking` are checked at compile time. Effects are inferred only within a translation unit. Calls through pointers are rejected unless the pointer type is annotated | Much of RFC 0001 already exists for C and C++. Mend must add whole-program inference, separate unknown from violated, and give full call paths |
| [Clang RealtimeSanitizer](https://clang.llvm.org/docs/RealtimeSanitizer.html) | 2026-12-27 | Detects calls such as `malloc` in `nonblocking` functions at run time | Complements static checks. Apple clang 21 rejects the flag for arm64 macOS, so it was not tested |
| [Rust reference, operators](https://doc.rust-lang.org/reference/expressions/operator-expr.html) | 2026-12-27 | Integer operators panic on overflow in debug builds. A flag controls the check | Mend traps in every build |

## Open questions

- What does whole-program effect inference cost to compile, compared with annotations at module boundaries?
- Koka tracks effects in types. Does it treat allocation as one? Its documentation has not been read far enough to say.
- How do Zig's explicit allocators work out in large programs?
- Can overflow checks be removed with range analysis for loop counters like those in Mend Bench?

The wider survey in the project plan, covering about forty languages, has not been done.
