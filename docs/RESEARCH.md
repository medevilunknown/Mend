# Research index

Only sources that were read are listed, with the date. Where only a search summary was read, the entry says so. A topic without an entry has not been studied.

| Source | Read | What it says | What we took from it |
| --- | --- | --- | --- |
| [Clang Function Effect Analysis](https://clang.llvm.org/docs/FunctionEffectAnalysis.html) | 2026-12-27 | `nonallocating` and `nonblocking` are checked at compile time. Effects are inferred only within a translation unit. Calls through pointers are rejected unless the pointer type is annotated | Much of RFC 0001 already exists for C and C++. Mend must add whole-program inference, separate unknown from violated, and give full call paths |
| [Clang RealtimeSanitizer](https://clang.llvm.org/docs/RealtimeSanitizer.html) | 2026-12-27 | Detects calls such as `malloc` in `nonblocking` functions at run time | Complements static checks. Apple clang 21 rejects the flag for arm64 macOS, so it was not tested |
| [Rust reference, operators](https://doc.rust-lang.org/reference/expressions/operator-expr.html) | 2026-12-27 | Integer operators panic on overflow in debug builds. A flag controls the check | Mend traps in every build |
| [Blood](https://github.com/anomalyco/blood), documentation and selected issues at `51440c9` | 2026-12-27 | Ownership without lifetimes, effects in signatures, replayable tests. Allocation limits are checked at run time | [A separate study](BLOOD-STUDY.md) with techniques to try. Reordered the roadmap |
| [Swift performance annotations](https://forums.swift.org/t/performance-annotations/54441), search summary only | 2026-12-27 | A function can be checked at compile time not to allocate or lock, including its calls | Static checks of this kind exist. They are not new in Mend |
| [Effect systems against supply chain attacks](https://2026.splashcon.org/details/oopsla-2026/120/Fighting-Supply-Chain-Attacks-with-Effect-Systems), search summary only | 2026-12-27 | Flix extended with lock files for effects | Recording effects at a boundary is not new either |

## Proposals

Each one says what problem it solves, what it costs and what is still open.

- [0001 · Resource contracts](rfcs/0001-resource-contracts.md), implemented in part
- [0002 · Arrays and structures](rfcs/0002-arrays-and-structures.md), implemented
- [0003 · Changing in place](rfcs/0003-changing-in-place.md), implemented
- [0004 · Calling C](rfcs/0004-calling-c.md), implemented
- [0005 · Bytes](rfcs/0005-bytes.md), not implemented

## Open questions

- What does whole-program effect inference cost to compile, compared with annotations at module boundaries?
- Koka tracks effects in types. Does it treat allocation as one? Its documentation has not been read far enough to say.
- How do Zig's explicit allocators work out in large programs?
- Overflow checks on loop counters can be removed with range analysis, and Anvil does. Can that also work for numbers that count something inside a loop, such as the lines in [`wc`](../apps/wc)?

The wider survey in the project plan, covering about forty languages, has not been done.
