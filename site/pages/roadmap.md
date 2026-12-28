---
url: /roadmap/
title: Roadmap
description: What comes next for the Mend language and the Anvil compiler.
---
# Roadmap

<p class="lead">In order, without dates. Nothing on this page works yet.</p>

## Mend

1. Ruling out [hidden copies](/research/arrays-and-structures/#copies-are-an-effect) of arrays and structures with a contract
2. Calling C functions, with test builds that check what you assumed about them
3. Leaving out overflow and index checks that are proven unnecessary
4. A `mend` command and a language server
5. Ownership and heap allocation, with allocation as something a contract can rule out
6. Modules and packages

## Anvil

1. Offer the Rust version as a download, so that you do not need Rust to use it
2. Compare an LLVM backend with the C one

## Help with it

Known problems and open questions are on GitHub, for [Mend](https://github.com/medevilunknown/Mend/issues) and [Anvil](https://github.com/medevilunknown/ANVIL/issues). Two places to start:

- [Try Anvil on Windows](https://github.com/medevilunknown/ANVIL/issues/11), where nobody has run it yet
- [Run the benchmarks on Linux x86-64](https://github.com/medevilunknown/Mend/issues/5)

Neither needs any knowledge of compilers.

Both projects are open source under the [MIT License](https://github.com/medevilunknown/Mend/blob/main/LICENSE-MIT) or the [Apache License 2.0](https://github.com/medevilunknown/Mend/blob/main/LICENSE) with the [LLVM exception](https://github.com/medevilunknown/Mend/blob/main/EXCEPTION.txt), so you can ship what you compile.

The order follows from a [study of the Blood language](../../docs/BLOOD-STUDY.md), which looks at what other languages do well and what is still open.

The working documents are [Mend’s roadmap](../../docs/ROADMAP.md) and [Anvil’s roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). For what already works, see [Mend](/mend/) and [Anvil](/anvil/).
