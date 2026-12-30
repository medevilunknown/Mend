# Programs in Mend

| Program | What it does |
| --- | --- |
| [`wc`](wc) | Counts the lines, words and bytes of its input |
| [`sort`](sort) | Sorts the lines of its input |
| [`summary`](summary) | Describes each column of a CSV file |
| [`columns`](columns) | Writes some columns of a CSV file |
| [`classify`](classify) | Trains a small network |
| [`zlib`](zlib) | Compresses bytes with a library in C |

## Without C

Until 30 December 2026, `wc`, `sort` and `summary` each needed a C file to read and write. Now they use [`system`](../docs/SPEC.md#standard-input-and-output), which checks every range. The goal was at most 3% more time. Median processor time of 31 runs, taking turns, on an Apple M2:

| Program | Compiler | With C | Without | Change |
| --- | --- | ---: | ---: | ---: |
| `wc` | clang 21 | 148.3 ms | 148.2 ms | 0.0% |
| `wc` | gcc 15.2 | 119.5 ms | 118.1 ms | -1.2% |
| `sort` | clang 21 | 184.0 ms | 182.5 ms | -0.8% |
| `sort` | gcc 15.2 | 176.9 ms | 176.4 ms | -0.3% |
| `summary` | clang 21 | 143.7 ms | 142.2 ms | -1.1% |
| `summary` | gcc 15.2 | 182.8 ms | 185.1 ms | +1.2% |

Differences this small can be chance. The machine was not idle, and there is one kind of input for each program.

Every run: [clang](results-m2-clang-system.csv), [gcc](results-m2-gcc-system.csv). To repeat it, about a minute for each compiler:

```sh
CC=gcc-15 python3 apps/compare.py 2bba1d595e54 my-results.csv
```

## With a package

`summary` had its own code for CSV. On 31 December 2026 that became the package [`csv`](../shared), and `columns` uses it too. Median processor time of `summary`, measured in the same way:

| Compiler | Own code | Package | Change |
| --- | ---: | ---: | ---: |
| clang 21 | 139.5 ms | 140.5 ms | +0.7% |
| gcc 15.2 | 186.7 ms | 147.7 ms | -20.9% |

The gain with gcc is not a property of packages. The loop over the bytes was written anew, because the package gives back one cell at a time, and gcc makes faster code from it. `wc` and `sort` did not change, and differ by up to 1.1%.

Every run: [clang](results-m2-clang-package.csv), [gcc](results-m2-gcc-package.csv).
