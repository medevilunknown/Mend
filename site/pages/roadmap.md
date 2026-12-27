---
url: /roadmap/
title: Roadmap
description: What comes next for the Mend language and the Anvil compiler.
---
# Roadmap

<p class="lead">In order, without dates. Nothing on this page works yet.</p>

## Mend

1. Settle the open questions about [resource contracts](/research/resource-contracts/)
2. Arrays and structures
3. Calling C functions
4. Allocation checks in the real compiler
5. A `mend` command and a language server
6. Ownership, heap allocation, modules and packages

## Anvil

1. Offer the Rust version as a download, so that you do not need Rust to use it
2. Report more than one error at a time
3. Track effects through calls
4. Compare an LLVM backend with the C one

## Help with it

Known problems and open questions are on GitHub, for [Mend](https://github.com/medevilunknown/Mend/issues) and [Anvil](https://github.com/medevilunknown/ANVIL/issues). Two places to start:

- [Explain semicolons in the error message](https://github.com/medevilunknown/ANVIL/issues/8), a small change to the compiler
- [Run the benchmarks on Linux x86-64](https://github.com/medevilunknown/Mend/issues/5), no compiler knowledge needed

Both projects are open source under the [Apache License 2.0](https://github.com/medevilunknown/Mend/blob/main/LICENSE) with the [LLVM exception](https://github.com/medevilunknown/Mend/blob/main/EXCEPTION.txt), so you can ship what you compile.

The working documents are [Mend’s roadmap](../../docs/ROADMAP.md) and [Anvil’s roadmap](https://github.com/medevilunknown/ANVIL/blob/main/docs/ROADMAP.md). For what already works, see [Mend](/mend/) and [Anvil](/anvil/).
