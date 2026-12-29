# 007 · A small neural network, trained in Mend

Can a Mend program train a neural network correctly? And how do we know that it is correct, and not just a program whose numbers go down?

[`network.mend`](network.mend) learns which points of a square lie inside a circle. It has 2 inputs, 8 units in a hidden layer, 1 output and 33 weights. There is no library: the calculation, the slopes for training and the weight changes are all written out in Mend. This became possible with [`f64`](../../docs/rfcs/0007-fractions.md).

## Result

Trained on 400 points, 100 times over, and tested on 2,000 points that it had not seen:

| | Right, of 2,000 |
| --- | ---: |
| Before training | 1,088 |
| Always answering "outside" | 1,215 |
| The same training without a hidden layer, which can only draw a straight line | 1,215 |
| **After training** | **1,911 (95.6%)** |

The mean error on the training points went from 1.240 to 0.210.

## How we checked it

A wrong slope often still makes the error smaller, so learning proves little. There are four checks:

1. **Small changes.** The program changes every weight a little in both directions, for 100 points, and measures how the error changes. The largest difference from the calculated slope is 0.0000000004.
2. **A second implementation.** [`reference.py`](reference.py) has no formulas for the slopes. It records each calculation and walks back through the record (automatic differentiation). After 40,000 training steps, no weight differs by more than 0.00000000000002.
3. **A deliberate mistake.** A test puts a wrong formula into the Mend program and requires that both checks above notice it.
4. **Different compilers.** clang, gcc and Anvil's interpreter print the same digits, all 76 lines.

## Reproduce

Needs Python 3.9 and a C compiler on macOS or Linux. It takes about 10 seconds.

```sh
cd experiments/007
python3 run.py my-results.json cc
```

Results with [clang](results-m2-clang.json) and [gcc](results-m2-gcc.json) on an Apple M2 are the same.

## Limits

- This is a toy: 33 weights and a made-up problem with a known answer. It says nothing about large networks.
- One starting point and one set of data. Others can do better or worse, and we did not try any.
- The size, the learning rate and the number of rounds were chosen once and not tuned.
- The formulas are written by hand. Mend cannot derive them.
- The network has a fixed size, because Mend has no heap yet.
- Both implementations were written for this experiment by the same author. A misunderstanding of the task could be in both.
- Nothing here measures speed.
