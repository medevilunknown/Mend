---
url: /benchmarks/
title: Benchmarks
description: Mend compared with equivalent C programs, with every run published.
---
# Benchmarks

<p class="lead">The same three algorithms, written in Mend and in C. How much does Mend add, and how much do its overflow checks cost?</p>

{{benchmark}}

**Mend** stops on overflow. **C, checked** does the same with compiler builtins. **C, unchecked** is ordinary C. All use the same C compiler and `-O2`.

Mend and checked C land within 1% of each other. That is the expected result, because Anvil hands similar C to the same optimizer. The gap to unchecked C is the price of the checks: about 30% on `collatz` and `fib`, and nothing measurable on `primes`. [What does an overflow check cost?](/overflow.html) looks at why.

## What this does not show

One laptop, three small integer loops. Nothing here covers memory-heavy code, text, input and output, or real applications. Instruction counts, cache misses and energy were not available to the script. We have not compared other languages.

## Run it yourself

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
python3 bench/mendbench.py --out bench/results/my-machine
```

[Method](../../docs/BENCHMARKS.md) · [Workload source](https://github.com/medevilunknown/Mend/tree/main/bench/workloads) · [Report your results](https://github.com/medevilunknown/Mend/issues/new?template=replication.md) · [How fast is the compiler?](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md)
