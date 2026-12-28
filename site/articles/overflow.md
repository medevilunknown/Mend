---
number: 004
topic: Compiler
date: 2026-12-27
title: What does an overflow check cost?
description: Mend stops when a number gets too large. We measured the price, and in one program it was nothing.
---
Add one to the largest 64-bit integer and ask a few languages for the result. C says anything may happen. Rust stops in a debug build, and a flag decides for other builds. Mend always stops:

```mend
fn main() {
    let biggest = 9223372036854775807
    print(biggest + 1)
}
```

```output
trap: integer overflow at 3:11
```

A wrong number that keeps going can end up in a file, a price or an array index. Stopping is easier to live with. But every `+` now has to ask a question first, so what does that cost?

## What the check looks like

Anvil turns each addition into a call to a small C function.

```c
int64_t r;
if (__builtin_add_overflow(a, b, &r))
  anvil_trap("integer overflow", line, column);
return r;
```

The processor notices overflow as a side effect of adding. The extra work is a branch that is almost never taken. That sounds close to free.

## Three programs

We wrote the same programs in Mend, in C with these checks, and in ordinary C. All three go through the same C compiler at `-O2`.

{{overflow_benchmark}}

Mend and checked C are the same within 1%. So Mend adds nothing measurable here beyond the checks themselves.

The checks are the interesting part. On `collatz` they cost 31%. On `fib` they cost 30%. On `primes`, nothing: the checked version was even 2% faster, which is small enough to be an accident of how the code was laid out.

## Why so uneven?

`primes` spends its time on this line:

```mend-part
if n % divisor == 0 { return false }
```

Division is one of the slowest things a processor does with integers. A cheap check beside an expensive division disappears.

`collatz` does a few quick operations per step, so a check on each one is a real share of the work. `fib` is almost only small additions and calls.

This is our reading of the programs, not a measurement. We did not have access to instruction counters. A profile of the generated machine code would settle it.

## Can we get it back?

Look at a loop counter:

```mend-part
while n < 1000000 {
    n = n + 1
}
```

Inside the loop `n` is below a million, so `n + 1` cannot overflow. A compiler that tracks the possible range of each value could drop that check and keep the guarantee. Anvil does not do this yet. Now we have numbers to compare against when it does.

We kept the checks on in every build. If they were on only while testing, the program you ship would follow different rules from the one you tested.

## Run it

```sh
git clone https://github.com/medevilunknown/Mend.git
cd Mend
python3 bench/mendbench.py --out bench/results/my-machine
```

If you write your own benchmark, watch the first launch. On our Mac, a newly built program took about half a second to start the first time and about 6 ms after that. This script launches each program once without recording it. Otherwise we would have measured the operating system.

[Method and limits](../../docs/BENCHMARKS.md) · [Every run](../../bench/results/2026-12-27-m2.csv) · [Compiler at this revision](https://github.com/medevilunknown/ANVIL/tree/110d575c2c2a8d3c2b7067729d7e81e18eca123dcbed632d02f0a843dbf1e270) · [Rust’s overflow rules](https://doc.rust-lang.org/reference/expressions/operator-expr.html)
