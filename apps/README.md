# Programs in Mend

| Program | What it does |
| --- | --- |
| [`wc`](wc) | Counts the lines, words and bytes of its input |
| [`sort`](sort) | Sorts the lines of its input |
| [`summary`](summary) | Describes each column of a CSV file |
| [`columns`](columns) | Writes some columns of a CSV file |
| [`unpack`](unpack) | Unpacks a gzip file |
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

## With names for states

The reader in `csv` kept where it is as a number from 0 to 4. Since 31 December 2026 it uses an [enumeration](../docs/SPEC.md#enumerations). Median processor time, measured in the same way against commit `5d05f4de04de`:

| Program | clang 21 before | after | gcc 15.2 before | after |
| --- | ---: | ---: | ---: | ---: |
| `summary` | 142.8 ms | 146.0 ms (+2.2%) | 148.9 ms | 148.2 ms (-0.4%) |
| `wc`, not changed | 144.6 ms | 144.3 ms (-0.2%) | 120.1 ms | 120.0 ms (-0.1%) |
| `sort`, not changed | 190.2 ms | 178.3 ms (-6.2%) | 185.5 ms | 186.2 ms (+0.4%) |

The machine was not idle. `sort` did not change and still differs by 6.2% in one run, so the 2.2% of `summary` says nothing.

The first version was 15% slower with both compilers. Its `match` added a plain byte to the cell in two places, through a function. The old steps with only the numbers replaced took as long as before, and so does the `match` that adds the byte in one place. So the order of the steps had cost the time, not the enumeration.

Every run: [clang](results-m2-clang-state.csv), [gcc](results-m2-gcc-state.csv). The slower version: [clang](results-m2-clang-state-first.csv), [gcc](results-m2-gcc-state-first.csv).

## With a number or nothing

`read_number` in the [library](../lib) gave a structure with `good` and `value`. Since 31 December 2026 it gives `number(value)` or `nothing`, and `summary` has to `match` it for every cell. Median processor time, measured in the same way against commit `52025ed6624c`, clang twice:

| Program | clang 21, first | clang 21, again | gcc 15.2 |
| --- | ---: | ---: | ---: |
| `summary` | 146.5 to 145.9 ms (-0.4%) | 145.0 to 144.7 ms (-0.3%) | 147.7 to 148.4 ms (+0.5%) |
| `wc`, not changed | 153.6 to 153.8 ms (+0.1%) | 151.2 to 150.7 ms (-0.3%) | 122.2 to 121.6 ms (-0.5%) |
| `sort`, not changed | 207.4 to 230.9 ms (+11.3%) | 168.3 to 165.9 ms (-1.5%) | 175.7 to 174.2 ms (-0.9%) |

So `summary` takes as long as before. The 11.3% of `sort` are noise: Anvil writes the same C for it, byte for byte, and the second run does not show a difference. A single run on this machine can be that wrong.

Every run: [clang](results-m2-clang-fields.csv), [clang again](results-m2-clang-fields-again.csv), [gcc](results-m2-gcc-fields.csv).
