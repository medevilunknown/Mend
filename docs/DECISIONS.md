# Decisions

**001 · `let mut` marks change.** Most bindings never change, so change is what gets marked.

**002 · Overflow is a trap in every build.** Measured on an Apple M2 with Apple clang 21, trapping costs about 31% on the Collatz workload, 30% on recursive Fibonacci and nothing measurable on trial division. See [BENCHMARKS.md](BENCHMARKS.md). Correct results come first. Removing checks that can be proven unnecessary is future compiler work.

**003 · The specification describes only what works.** Ideas belong in [rfcs](rfcs).

**004 · Contracts are checked before optimization.** Proposed in [RFC 0001](rfcs/0001-resource-contracts.md), based on experiment 002. `@deny` works this way: Anvil checks it before it writes any C.

**005 · The website is static and its output is committed.** Vercel needs no build step and a preview is a folder. The playground downloads Python and runs the real compiler only when someone presses Run, so there is no third implementation to maintain.

**006 · Apache License 2.0 with the LLVM exception.** It is permissive and includes a patent grant. Anvil puts its own runtime code into the C it generates, so the exception matters: people can ship compiled programs without carrying our notices. Mend and Anvil use the same terms, because Mend includes a copy of the compiler.

**007 · Two licenses, one choice.** This replaces decision 006. The license is now MIT or Apache 2.0 with the LLVM exception, and each user chooses. MIT is short and widely known. The Apache option keeps the patent grant, and lets people ship compiled programs without our notices. Copies that were published under Apache 2.0 stay available under it.. The logos are not included.
