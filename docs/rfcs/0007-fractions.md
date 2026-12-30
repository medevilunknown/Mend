# RFC 0007 · Fractions

Status: Draft · Date: 2026-12-30

Anvil implements this since [33db108](https://github.com/medevilunknown/ANVIL/commit/33db1089db69962bd9699b4cfc1919e8b8484ac4cc846adc9e96c0d3ca989d44), and the [specification](../SPEC.md#fractions) has the rules. The author of this proposal made the choices below to get a first version. They can still change.

## Problem

Mend had only whole numbers. An average, a measurement or a probability needs a fraction. The language model in [experiment 006](../../experiments/006) had to scale every probability to a whole number and find logarithms by squaring over and over. A neural network cannot be written that way with reasonable effort.

Fractions are also where languages differ quietly. The same C program can print different digits after a change of compiler or settings. We saw it on an Apple M2: `a * a - b` gave `0.0`, and with the default settings of gcc 15 it gave `4.930380657631324e-32`, because gcc joined the two steps into one that is rounded only once.

## Proposal

A new type `f64` holds a fraction in 64 bits, as IEEE 754 defines it:

```rust
fn mean(a: [f64]) -> f64 {
    let mut total = 0.0
    let mut i = 0
    while i < a.len {
        total = total + a[i]
        i = i + 1
    }
    return total / f64(a.len)
}

fn main() {
    print(mean([1.0, 2.0, 4.0]))
}
```

This prints `2.3333333333333335`.

- **A literal has digits on both sides of the point:** `0.5`, `100.0` or `1.5e-7`. So `1` is always a whole number and `1.0` never is.
- **`+`, `-`, `*`, `/` and comparisons** take two fractions. A fraction and a whole number cannot be mixed.
- **Arithmetic never stops the program.** `1.0 / 0.0` is `inf`, and `0.0 / 0.0` is `nan`, which is not equal to anything, itself included.
- **`f64(n)` makes a fraction from an `i64`** and rounds to the nearest one. Above 2^53 not every whole number has its own.
- **`i64(x)` cuts off everything after the point.** If the result does not fit, the program stops with `trap: number does not fit in i64 at LINE:COLUMN`.
- **`print` shows the fewest digits that give the same number when read back,** and always a point or an exponent, so that `3.0` does not look like `3`.
- **The same result on every computer.** Each step is rounded on its own. The generated C does not compile with `-ffast-math`.
- **In C it is `double`.** An array of `f64` is passed as `const double *`, or with `mut` as `double *`.

## Errors

| Program | Result |
| --- | --- |
| `let x: f64 = 1` | E0300: expected f64, found i64, convert it with f64(...) |
| `1.5 + n` | E0300: expected f64, found i64, convert it with f64(...) |
| `1.5 % 1.0` | E0300: expected i64, found f64, convert it with i64(...) |
| `1.5e` | E0003: invalid number literal, write it like 0.5 or 1.5e-7 |
| `1.0e999` | E0003: number literal does not fit in f64 |
| `i64(x)` where `x` is `1.0e30` | Stops with status 101 |

## Costs

- **Speed.** Without joined steps, some loops are slower than C allows them to be. We have not measured how much.
- **Printing takes work.** A million fractions take 0.73 s on an Apple M2 with clang, written to `/dev/null`. The first version, which asked the C library for every number of digits, took 3.36 s.
- **Surprises stay.** `0.1 + 0.2` prints `0.30000000000000004`. That is what this type gives in any language, and hiding it would make `==` harder to understand.
- **`nan` spreads silently.** Whole numbers stop the program at the mistake. With fractions, one wrong step can show up much later. See question 1.
- **Existing programs:** `f64` becomes a name that a function cannot have.

## Alternatives

- **Do nothing** and scale whole numbers. It worked for one small model, with most of the program about scaling.
- **`f32` first.** It takes half the memory and is usual for neural networks. But it has about 7 digits, which is too few for sums and money, and C calculates with `double` unless told otherwise. It can follow with the same rules.
- **Decimal fractions,** where `0.1 + 0.2` is `0.3`. Good for money, much slower, and few C libraries take them.
- **Stop the program at `nan` or `inf`,** as for whole numbers. It would find mistakes early. It also needs a check after every step, and stops programs that use `inf` on purpose, for example as the start of a search for the smallest number.
- **Convert whole numbers silently.** `x * 2` would work. Then `f(9007199254740993)` could pass a different number without a message.

## Open questions

1. **Should there be a way to ask for a stop at `nan`?** It could be a build option, like `--test-claims`, or part of a contract.
2. **Should a literal such as `2` become a fraction by itself?** This is question 1 of [RFC 0005](0005-bytes.md) again, and the answer should be the same for both.
3. **Square roots, logarithms and the like.** *Decided:* a [library in Mend](../../lib), because the last digit of C's functions can differ between systems. It gives the same digits everywhere and is much slower. C stays available through `extern "math.h"`. The square root is part of the language, as `sqrt(x)`: IEEE 754 defines its last digit, and processors have an instruction for it.

## Order of work

1. `f64` with literals, arithmetic, comparisons, conversions, `print`, arrays and calls to C, in both Anvil versions. *Done.*
2. A program that needs it: a small neural network whose training is compared with a separate implementation. *Done* in [experiment 007](../../experiments/007).
3. A library with `exp`, `ln`, `tanh`, `softmax` and tables, and a program that uses it. *Done:* [`lib`](../../lib) and [`classify`](../../apps/classify).
4. `sqrt`, as a name that no function can have. *Done.*
5. `f32`, when a program needs the memory.
