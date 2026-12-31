# Functions for fractions and text

[`numbers.mend`](numbers.mend) has the functions that a program with fractions usually needs. They are written in Mend and use only `+`, `-`, `*` and `/`, which, like `sqrt(x)` in the language itself, give the same result on every computer. So these functions do too.

A program names the functions that it uses, and then calls them like its own:

```rust
import exp, sum from numbers

fn main() {
    print(sum([exp(0.5), exp(1.5)]))
}
```

The compiler finds the library in this folder, wherever your program is. What you do not use is checked but not built, so importing both files adds [32 ms to a build](results-m2-clang-build-time-tests.csv), on an Apple M2 with clang. It was [23 ms](../docs/rfcs/0008-modules.md#what-an-unused-import-costs) before the files had tests, which are checked too. The [specification](../docs/SPEC.md#modules) has the rules for imports.

| Function | Result |
| --- | --- |
| `exp(x)`, `ln(x)` | e to the power of `x`, and the logarithm to the base e |
| `tanh(x)` | From -1 to 1, steepest at 0 |
| `sum(list)` | The sum, with the digits that each step rounds away added at the end |
| `dot(a, b)`, `largest(list)` | The sum of products, and the largest number |
| `softmax(mut scores)` | Turns scores into chances that add up to 1 |
| `loss(scores, wanted)` | How surprising the right answer is, known as cross-entropy |
| `matrix(rows, columns)`, `transposed(a)`, `multiply(a, b, mut out)` | Tables of numbers, each a `Matrix` |
| `size(x)`, `infinity()`, `not_a_number()`, `power_of_two(n)` | A number without its sign, two special values, and 2 to the power of `n` |

Impossible inputs give `nan`, also one `nan` anywhere in a list, and results that are too large give `inf`, as in C. Lists or tables whose sizes do not fit stop the program.

## What they can do

[`numbers.effects`](numbers.effects) and [`text.effects`](text.effects) list for each function whether it can print, allocate, free, copy, call itself or stop because of a calculation, also through what it calls. The compiler writes them, and [a test](../tests/test_project.py) fails when a change to the library adds or removes something. After an intended change:

```sh
python3 compiler/anvil.py effects --public lib/numbers.mend > lib/numbers.effects
```

Some functions also have `@deny`, such as `@deny(alloc, copy)` on `sum`. There the compiler itself rejects the change.

## How exact they are

One step is the distance between a fraction and the next one that `f64` has. No function can promise better than half a step. [The tests](../tests/test_numbers.py) compare thousands of inputs with 60-digit arithmetic and fail if a result is further away than this:

| Function | Allowed | Largest found with 9,000 other inputs |
| --- | ---: | ---: |
| `sqrt`, in the language | 0.5 steps | 0.50 |
| `exp` | 1 step | 0.79 |
| `ln` | 1 step | 0.74 |
| `tanh` | 3 steps | 2.67 |

`tanh(-x)` is exactly `-tanh(x)`. Because its last digits are not exact, `tanh` can be one step lower for the next larger input.

Other rules hold for all values, such as "a fraction is read as it was written" or "chances add up to 1". They stand as tests at the end of both files, and `mendlang test lib/numbers.mend lib/text.mend` tries each with 1,000 chosen values. When they were written, on 30 December 2026, they found three mistakes that the older tests had missed:

| Rule | Broken by | Before |
| --- | --- | --- |
| `size` has no sign | `size(-0.0)` | `-0.0` |
| `largest` does not depend on the order | `[0.0, nan]` | `0.0`, but `nan` for `[nan, 0.0]` |
| `tanh` is symmetric | `0.1` | `tanh(-0.1)` and `-tanh(0.1)` had other last digits |

These are tests, not proofs. The tests also compare every digit of a sample between the interpreter, a build without optimization and builds with it.

## How fast they are

Nanoseconds for one call, and for `multiply` for one multiplication and addition with tables of 200 by 200. Apple M2, median processor time of 7 runs. The C functions come from the library of macOS.

| Function | Mend, clang | C, clang | Mend, gcc | C, gcc |
| --- | ---: | ---: | ---: | ---: |
| `sqrt` | under 0.1 | under 0.1 | under 0.1 | under 0.1 |
| `exp` | 14.5 | 1.4 | 19.8 | 1.4 |
| `ln` | 49.1 | 1.7 | 54.9 | 1.8 |
| `tanh` | 14.8 | 2.9 | 17.4 | 3.2 |
| `multiply` | 0.15 | 0.15 | 0.44 | 0.16 |

`sqrt` is one instruction of the processor. In this test it runs while the addition around it waits, so its own time does not show. The functions written in Mend are 5 to 31 times slower than C's. Mend has no way to read the exponent of a fraction, so `ln` searches for it. If speed matters more than equal digits, call C with `extern "math.h"`.

`multiply` tests once before its innermost loop that both rows are inside their tables. So Anvil leaves the index checks in the loop out. With gcc that took it from 0.99 to 0.44 ns.

`python3 lib/measure.py` repeats the measurement. All numbers: [clang](results-m2-clang-symmetric.csv), [gcc](results-m2-gcc-symmetric.csv). Before `tanh` was symmetric: [clang](results-m2-clang-relations.csv), [gcc](results-m2-gcc-relations.csv). Before the test in `multiply`: [clang](results-m2-clang-sqrt.csv), [gcc](results-m2-gcc-sqrt.csv). Before `sqrt` was part of the language, the library had a square root written in Mend. It gave the same digits and took 56 ns with [clang](results-m2-clang.csv) and 59 ns with [gcc](results-m2-gcc.csv).

[A program that learns to classify points](../apps/classify) uses most of these functions.

## Text

[`text.mend`](text.mend) has text that grows, and turns numbers into text and back. `import add_fraction, empty_text from text` takes two of its functions.

| Function | Result |
| --- | --- |
| `is_blank(byte)` | Whether a byte is a space or a tab |
| `empty_text()`, `make_room(mut text, more)` | A `Text` with its `bytes`, of which the first `used` count |
| `add_byte(mut text, byte)`, `add_bytes(mut text, bytes, from, end)` | Adds at the end |
| `add_integer(mut text, n)`, `add_fraction(mut text, x)` | Adds a number with the digits of `print`, but a whole one without `.0` |
| `read_number(bytes, from, end)` | A `Parsed`, which is `number(value)` with the nearest `f64`, or `nothing` if the text is no number |

`read_number` takes any number of digits and never allocates. [The tests](../tests/test_text.py) compare it with Python for almost 10,000 texts, among them the hardest ones: numbers in the middle between two fractions, or as close to it as 18 digits allow, and some with hundreds of digits.

A price such as `1234.56` takes less than 0.1 microseconds. Numbers with more than 18 digits, or with 17 or 18 and a power of ten outside the usual range, need long arithmetic and take 1 microsecond or more.

[A summary of CSV files](../apps/summary) uses all of this.
