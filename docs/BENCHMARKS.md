# Mend benchmarks

[Mend Bench](../bench) runs the same algorithm written in Mend and in C. Compiler speed is measured [in Anvil](https://github.com/medevilunknown/ANVIL/blob/main/docs/BENCHMARKS.md).

```sh
python3 bench/mendbench.py --out bench/results/NAME
```

- **mend** traps on overflow.
- **c-checked** uses compiler builtins to stop on overflow, so it does the same work as Mend.
- **c** has no overflow checks.

All three use the same C compiler with `-std=c11 -O2`. Each run must print the expected answer. One unrecorded launch comes first, because macOS spent about 500 ms on the first launch of a new executable. Variants then alternate.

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

One laptop, not isolated, one compiler, three small integer loops. These say nothing about memory use, strings, input and output, or real applications. Instruction counts, cache misses and energy were not measured and are recorded as null.
