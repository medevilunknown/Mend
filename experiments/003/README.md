# 003 · Index checks and copies

What would it cost if Mend stopped a program that reads outside an array? And what does it cost to copy an array for a function call, instead of passing its address?

This is C, because Mend had no arrays when we ran it. The findings feed [RFC 0002](../../docs/rfcs/0002-arrays-and-structures.md).

## Reproduce

Needs Python 3.9 and a C compiler on macOS or Linux. It takes under a minute.

```sh
cd experiments/003
python3 run.py my-results.csv
```

## Result

Apple M2, Apple clang 21, `-O2`. Median CPU time of 15 runs each, taking turns. [Every run](results-m2.csv)

| Program | Without | With | Difference |
| --- | ---: | ---: | ---: |
| sieve: find primes, checks on each access | 84.1 ms | 86.6 ms | +2.9% |
| walk: each index is read from the array | 135.8 ms | 133.6 ms | -1.6% |
| sort: insertion sort | 95.8 ms | 89.5 ms | -6.6% |
| pass: a million calls, copying 8,000 bytes each | 1.7 ms | 104.6 ms | about 0.1 µs per call |

**The checks cost less than we can measure here.** In the sieve the compiler proved every check unnecessary and removed it, so both versions are the same 277 instructions. They still differ by 2.9%, which shows how much of these numbers is noise. In the walk and the sort the checks are in the program.

**The copy is visible.** The function reads one number. Copying the array first takes almost all the time.

## Limits

- One machine, and it was busy with other work during the run. Use the table to see that there is no large cost, not to compare a few percent.
- Three small loops. A check can also stop the compiler from using vector instructions, which none of these tests on purpose.
- In C the compiler may assume that `i * i` does not overflow. Mend checks it, so it may keep more index checks than C does.
- The copy is forced, to stand for a language that always copies. A C compiler often avoids it.
