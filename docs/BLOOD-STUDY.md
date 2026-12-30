# What Mend can learn from Blood

[Blood](https://github.com/anomalyco/blood) is a new systems language with a compiler written in itself. This is a study of its documentation, security policy, release notes and some of its issues at commit [`51440c9`](https://github.com/anomalyco/blood/tree/51440c950ecd5acdd104c749359f73211fd30185), read on 2026-12-27. We did not install or run it, so its speed claims are not repeated here. It is MIT licensed. Mend takes ideas from it, not code.

It is far larger than Mend, with a standard library, a package manager, WebAssembly and a UI toolkit. Mend has functions and three types. Copying its list of features would only give a smaller Blood. The useful question is what it does well, and what is still open.

## Worth taking

| Idea in Blood | For Mend |
| --- | --- |
| [Ownership without written lifetimes](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/features/ownership-spec.md). Sixteen numbered rules, each with an accepted or refused example | The starting point for the ownership RFC, and the way to write it: a rule without a corpus program is not a rule |
| A call conflicts only with what the function really changes | The same whole-program summaries that `anvil effects` computes can answer this |
| [`needs`](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/guide/effects.md): files, network and clock are named in the signature and replaced in tests | Fits Mend's effects. Later, with modules |
| [Tests with seeds, smaller failing inputs and a replay token](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/guide/testing.md) | For `mendlang test` |
| [Results that separate proved, bounded, sampled and unknown](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/guide/testing.md) | Agrees with RFC 0001, which already separates verified, trusted, unknown and violated |
| [The code generator accepts only code that a verifier has passed](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/compiler/prove/README.md) | Anvil validates its IR. Any future removal of a check should be verified the same way |
| [Fuzzing one backend against another, and an edited build against a fresh one](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/tools/diff-fuzz/README.md) | Anvil has the first. The second is needed on the day it caches anything |

## Still open there

These are the places where Mend can be better, not just different.

| Limit | Source | Mend's answer |
| --- | --- | --- |
| "This does not allocate" is checked while the program runs. A rare path that no test reaches is not found | [Guide](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/guide/perf.md), [issue 4041](https://github.com/anomalyco/blood/issues/4041) asks for a static check | [RFC 0001](rfcs/0001-resource-contracts.md): checked before running, with the full call path |
| That run-time count was wrong in one of its engines | [Issue 2358](https://github.com/anomalyco/blood/issues/2358) | Compare what the compiler claims with what runs do, all the time |
| `requires` and `ensures` are checked at run time and are not proofs | [Security policy](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/.github/SECURITY.md) | Say for each contract whether it was verified, trusted or unknown |
| Unbounded recursion can overflow the stack | [Traps reference](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/skills/blood/references/traps.md) | Mend already stops with a message and a position. A contract can rule recursion out |
| Changing the body of a function can break its callers, because its summary is inferred | [Ownership rules](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/docs/features/ownership-spec.md) | Infer inside a module, write it down at the boundary |
| Its compiler can only be built with an earlier Blood compiler | [Issue 277](https://github.com/anomalyco/blood/issues/277) | Mend has two compilers in two languages, and tests require identical C from both |
| The ownership checker still accepts some unsafe programs, as the project says itself | [Security policy](https://github.com/anomalyco/blood/blob/51440c950ecd5acdd104c749359f73211fd30185/.github/SECURITY.md) | Add ownership only with an independent check of its answers |

The Blood repository was created on 12 December 2026 and changes daily, so any of these may be fixed by the time you read this.

## Techniques to try

None of the parts below is new alone. What we did not find in a short search is a language that puts them together. That is not proof that none exists, and of the Swift, Flix, SPARK and call graph sources below only search summaries were read.

**1. Claims checked by running.** The compiler states what a function can do. An independent interpreter records what it did. A run that does more than was claimed is a bug in the compiler, and a test fails. Comparing [static call graphs with real runs](https://homes.cs.washington.edu/~mernst/pubs/callgraph-soundness-issta2024.pdf) is a known way to test analysis tools. Here it guards a language feature. The first version is in Anvil's `anvil effects`.

**2. Tested trust.** Foreign code cannot be analyzed, so someone has to write `@assume(no alloc)`. Test builds could watch that call and fail if the assumption is false. The report then says "trusted, held in 40,000 calls" instead of only "trusted". Clang has [static](https://clang.llvm.org/docs/FunctionEffectAnalysis.html) and [run-time](https://clang.llvm.org/docs/RealtimeSanitizer.html) checks as two separate tools.

**3. Removed checks stay under test.** Mend pays for overflow checks, [about 30% on two of its benchmarks](BENCHMARKS.md). Where the compiler can prove that a check never fires, it can leave it out. Test builds keep it, and if it fires there, the proof was wrong. [SPARK](https://docs.adacore.com/spark2014-docs/html/ug/en/source/silver_level.html) proves such things with more effort from the programmer.

**4. Effects recorded at the boundary.** A module's public effects are written down. If an edit adds one, the error is at that edit and not in somebody else's program. [Research on Flix](https://2026.splashcon.org/details/oopsla-2026/120/Fighting-Supply-Chain-Attacks-with-Effect-Systems) and [capcheck for Go](https://pkg.go.dev/github.com/git-pkgs/capcheck) already do this for packages.

## The best of other languages

A direction, not a claim about Mend today. Languages marked * have not been studied for this project yet, so their rows are general knowledge.

| Language | Keep | Avoid |
| --- | --- | --- |
| C | Runs everywhere, simple ABI | Undefined behaviour |
| Rust* | Memory safety without a garbage collector | Lifetimes written by hand, hidden panics |
| Zig* | Allocation is visible | Memory safety left to the programmer |
| Go* | Small language, fast builds | Garbage collector, unchecked nil |
| Swift | [Functions checked not to allocate or lock](https://forums.swift.org/t/performance-annotations/54441) | Hidden reference counting |
| Ada and SPARK | Proof that errors cannot happen | The amount of annotation |
| Blood | Inferred borrowing, replayable tests | Resource limits checked only at run time |

No language has every strength without a cost. Checks cost time, proofs reject some correct programs, and inference makes errors appear far from their cause. Mend's rule is that the cost is shown and measured.

A [scorecard](SCORECARD.md) compares Mend with C, Rust, Python and Blood today. The resulting milestones are in the [roadmap](ROADMAP.md).
