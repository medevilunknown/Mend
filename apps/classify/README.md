# Learning to classify in Mend

A small neural network learns in which of three rings around the centre a point lies. It has 12 units with `tanh`, 75 weights, and uses `softmax` and the tables from [`lib/numbers.mend`](../../lib).

```sh
mkdir -p build
cat lib/numbers.mend apps/classify/classify.mend > build/classify.mend
python3 compiler/anvil.py run build/classify.mend
```

Run this from the main folder of the repository. It takes about half a second after compiling.

| | Before | After 3,000 rounds |
| --- | ---: | ---: |
| Mean loss for the 300 training points | 1.277 | 0.066 |
| Right for the 300 training points | | 300 |
| Right for 2,000 points it has not seen | 660 | 1,915 |

Always answering with the outer ring would be right for 1,015 of the 2,000.

## How we know that it is right

- The slopes come from formulas. The program changes each weight a little, measures the loss and compares. The largest difference is 0.00000000002.
- [`reference.py`](reference.py) does the same training in Python with automatic differentiation, which needs no formulas. After 10 rounds both losses agree to 15 digits.
- The final loss is `0.06625863477003327` with clang and gcc. [The test](../../tests/test_apps.py) expects exactly these digits on every computer.
- With a deliberate mistake in a formula, the test has to notice it.

## What was missing

- **Two parts of one structure in one call.** `multiply(work.hidden, weights, mut work.scores)` is rejected, although the two tables are different. The program returns new tables instead, which Mend frees by itself.
- **Modules.** The library has to be put in front of the program.
- **Slopes by themselves.** `find_slopes` is written by hand.
