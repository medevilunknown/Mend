# Functions for fractions

[`numbers.mend`](numbers.mend) has the functions that a program with fractions usually needs. They are written in Mend and use only `+`, `-`, `*` and `/`, which give the same result on every computer. So these functions do too.

Mend has no modules yet. Put the file in front of your program:

```sh
mkdir -p build
cat lib/numbers.mend my-program.mend > build/program.mend
python3 compiler/anvil.py run build/program.mend
```

| Function | Result |
| --- | --- |
| `root(x)` | The square root |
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
| `root` | 0.5 steps | 0.50 |
| `exp` | 1 step | 0.79 |
| `ln` | 1 step | 0.74 |
| `tanh` | 3 steps | 2.67 |

These are tests, not proofs. The tests also compare every digit of a sample between the interpreter, a build without optimization and builds with it.

## How fast they are

Nanoseconds for one call, and for `multiply` for one multiplication and addition with tables of 200 by 200. Apple M2, median processor time of 7 runs. The C functions come from the library of macOS.

| Function | Mend, clang | C, clang | Mend, gcc | C, gcc |
| --- | ---: | ---: | ---: | ---: |
| `root` | 55.8 | under 0.1 | 59.4 | under 0.1 |
| `exp` | 14.9 | 1.4 | 20.1 | 1.4 |
| `ln` | 49.8 | 1.7 | 55.2 | 1.8 |
| `tanh` | 17.6 | 2.9 | 18.2 | 3.2 |
| `multiply` | 0.15 | 0.15 | 0.99 | 0.16 |

Mend's functions are 6 to 31 times slower than C's, and `root` far more than that. Processors have an instruction for the square root, and Mend cannot use it yet. Mend also has no way to read the exponent of a fraction, so `root` and `ln` search for it. If speed matters more than equal digits, call C with `extern "math.h"`.

`python3 lib/measure.py` repeats the measurement. All numbers: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv).

[A program that learns to classify points](../apps/classify) uses most of these functions.
