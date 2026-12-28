# Mend benchmarks

[Mend Bench](../bench) runs the same algorithm written in Mend, C, Rust and Python. The [scorecard](SCORECARD.md) explains the newest results. Compiler speed is measured [in Anvil](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md).

```sh
python3 bench/mendbench.py --out bench/results/NAME
```

- **mend** traps on overflow and on an index outside an array.
- **c-checked** stops at the same mistakes, so it does the same work as Mend.
- **c** has no checks.
- **rust-checked** has overflow checks turned on. **rust** does not, like a default release build. Both check every index.
- **python** is the interpreter that runs the script. It is so slow here that it runs three times instead of ten.

The first three use the same C compiler with `-std=c11 -O2`. Rust uses `opt-level=2`. Each run must print the expected answer. One unrecorded launch comes first, because macOS spent about 500 ms on the first launch of a new executable. Variants then alternate.

To run some of the programs, name them: `--only particles`.

## 2026-12-28, Apple M2, four languages

See the [scorecard](SCORECARD.md#speed). Raw runs with [clang, Rust and Python](../bench/results/2026-12-28-m2-languages.csv) and with [gcc 15](../bench/results/2026-12-28-m2-gcc.csv). `particles` was recorded later the same day, also with [clang, Rust and Python](../bench/results/2026-12-28-m2-particles.csv) and with [gcc 15](../bench/results/2026-12-28-m2-particles-gcc.csv).

Two results need care. On `sieve`, Mend took 51.6 ms and plain C 62.9 ms with clang, and all versions 49 to 50 ms with gcc. In the unchecked C version, clang turned the inner loop into four writes per step with a division to count them. That is the likely reason, though we did not isolate it. On `fib` with gcc, Mend took 386.5 ms and plain C 124.4 ms, the largest gap so far.

## 2026-12-27, Apple M2, Apple clang 21

Median CPU time in milliseconds over 10 runs. [Every run](../bench/results/2026-12-27-m2.csv) · [host and settings](../bench/results/2026-12-27-m2.json)

| Workload | Mend | C, checked | C | Cost of checks in C |
| --- | ---: | ---: | ---: | ---: |
| [primes](../bench/workloads/primes.mend) | 59.3 | 59.2 | 60.5 | -2% |
| [collatz](../bench/workloads/collatz.mend) | 171.5 | 171.6 | 130.5 | +31% |
| [fib](../bench/workloads/fib.mend) | 370.7 | 371.0 | 285.9 | +30% |

Mend matches checked C to within 1% here, which is expected: Anvil emits similar C and clang does the optimization. The difference between the C columns is the price of the checks. On `primes` the checks cost nothing measurable, probably because division dominates.

Peak memory was about 1.3 MiB for every program. Mend executables were about 300 bytes larger than checked C.

## Limits

One laptop, not isolated, two C compilers, five small loops. These say nothing about strings, input and output, or real applications. Instruction counts, cache misses and energy were not measured and are recorded as null.
