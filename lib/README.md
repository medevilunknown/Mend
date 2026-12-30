# Functions for fractions

[`numbers.mend`](numbers.mend) has the functions that a program with fractions usually needs. They are written in Mend and use only `+`, `-`, `*` and `/`, which, like `sqrt(x)` in the language itself, give the same result on every computer. So these functions do too.

Mend has no modules yet. Put the file in front of your program:

```sh
mkdir -p build
cat lib/numbers.mend my-program.mend > build/program.mend
python3 compiler/anvil.py run build/program.mend
```

| Function | Result |
| --- | --- |
| `exp(x)`, `ln(x)` | e to the power of `x`, and the logarithm to the base e |
| `tanh(x)` | From -1 to 1, steepest at 0 |
| `sum(list)` | The sum, with the digits that each step rounds away added at the end |
| `dot(a, b)`, `largest(list)` | The sum of products, and the largest number |
| `softmax(mut scores)` | Turns scores into chances that add up to 1 |
| `loss(scores, wanted)` | How surprising the right answer is, known as cross-entropy |
| `matrix(rows, columns)`, `transposed(a)`, `multiply(a, b, mut out)` | Tables of numbers |

Impossible inputs give `nan`, and results that are too large give `inf`, as in C. Lists or tables whose sizes do not fit stop the program.

## How exact they are

One step is the distance between a fraction and the next one that `f64` has. No function can promise better than half a step. [The tests](../tests/test_numbers.py) compare thousands of inputs with 60-digit arithmetic and fail if a result is further away than this:

| Function | Allowed | Largest found with 9,000 other inputs |
| --- | ---: | ---: |
| `sqrt`, in the language | 0.5 steps | 0.50 |
| `exp` | 1 step | 0.79 |
| `ln` | 1 step | 0.74 |
| `tanh` | 3 steps | 2.67 |

These are tests, not proofs. The tests also compare every digit of a sample between the interpreter, a build without optimization and builds with it.

## How fast they are

Nanoseconds for one call, and for `multiply` for one multiplication and addition with tables of 200 by 200. Apple M2, median processor time of 7 runs. The C functions come from the library of macOS.

| Function | Mend, clang | C, clang | Mend, gcc | C, gcc |
| --- | ---: | ---: | ---: | ---: |
| `sqrt` | under 0.1 | under 0.1 | under 0.1 | under 0.1 |
| `exp` | 14.8 | 1.4 | 19.7 | 1.4 |
| `ln` | 49.7 | 1.7 | 55.0 | 1.8 |
| `tanh` | 17.6 | 2.9 | 18.1 | 3.2 |
| `multiply` | 0.15 | 0.15 | 0.44 | 0.16 |

`sqrt` is one instruction of the processor. In this test it runs while the addition around it waits, so its own time does not show. The functions written in Mend are 6 to 31 times slower than C's. Mend has no way to read the exponent of a fraction, so `ln` searches for it. If speed matters more than equal digits, call C with `extern "math.h"`.

`multiply` tests once before its innermost loop that both rows are inside their tables. So Anvil leaves the index checks in the loop out. With gcc that took it from 0.99 to 0.44 ns.

`python3 lib/measure.py` repeats the measurement. All numbers: [clang](results-m2-clang-relations.csv), [gcc](results-m2-gcc-relations.csv). Before the test in `multiply`: [clang](results-m2-clang-sqrt.csv), [gcc](results-m2-gcc-sqrt.csv). Before `sqrt` was part of the language, the library had a square root written in Mend. It gave the same digits and took 56 ns with [clang](results-m2-clang.csv) and 59 ns with [gcc](results-m2-gcc.csv).

[A program that learns to classify points](../apps/classify) uses most of these functions.
