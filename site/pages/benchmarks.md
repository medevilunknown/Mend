---
url: /benchmarks/
title: Benchmarks
description: Mend compared with the same programs in C, Rust and Python, with every run published.
---
# Benchmarks

<p class="lead">The same five algorithms, written in Mend, C and Rust. How much does Mend add, and how much do its overflow checks cost?</p>

{{benchmark}}

**Mend** stops on overflow and on a wrong index. **C, checked** does the same with compiler builtins. **C, unchecked** is ordinary C. All use the same C compiler and `-O2`. **Rust, checked** has overflow checks turned on. Rust checks every array index in both versions.

On this M2 the Clang results depend on the workload. For particles the CPU time in Mend was about 56% higher than in plain C. Changing the checks can also change compiler optimisations. [See the experiment](/overflow.html).

`sieve` is odd. Mend looks faster than C, but it is not a better language for sieves. Clang rearranges the C loop in a way that happens to be slower here. With gcc, [the three medians range from 48.9 to 50.3 ms](/scorecard/#speed). In return, `fib` with gcc takes three times as long in Mend as in plain C.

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
