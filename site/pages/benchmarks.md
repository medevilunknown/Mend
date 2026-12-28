---
url: /benchmarks/
title: Benchmarks
description: Mend compared with the same programs in C, Rust and Python, with every run published.
---
# Benchmarks

<p class="lead">The same five algorithms, written in Mend, C and Rust. How much does Mend add, and how much do its overflow checks cost?</p>

{{benchmark}}

**Mend** stops on overflow and on a wrong index. **C, checked** does the same with compiler builtins. **C, unchecked** is ordinary C. All use the same C compiler and `-O2`. **Rust, checked** has overflow checks turned on. Rust checks every array index in both versions.

On all but `sieve`, Mend, checked C and checked Rust land within 5% of each other. That is the expected result, because all of them end up in similar optimizers. The gap to the unchecked versions is the price of the checks: about 30% on `collatz` and `fib`, 56% on `particles`, which does little but add, and nothing measurable on `primes`. [What does an overflow check cost?](/overflow.html) looks at why.

`sieve` is odd. Mend looks faster than C, but it is not a better language for sieves. Clang rearranges the C loop in a way that happens to be slower here. With gcc, [all versions take the same time](/scorecard/#speed). In return, `fib` with gcc takes three times as long in Mend as in plain C.

Python takes 27 to 136 times as long as Mend on these loops. The [scorecard](/scorecard/) has its numbers, and compares what the languages do with mistakes.

## What this does not show

One laptop, five small loops. Nothing here covers text, input and output, or real applications. Instruction counts, cache misses and energy were not available to the script.

## Run it yourself

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
python3 bench/mendbench.py --out bench/results/my-machine
```

[Method](../../docs/BENCHMARKS.md) · [Workload source](https://github.com/medevilunknown/Mend/tree/main/bench/workloads) · [Report your results](https://github.com/medevilunknown/Mend/issues/new?template=replication.md) · [How fast is the compiler?](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)
