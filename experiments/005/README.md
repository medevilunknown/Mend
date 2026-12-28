# 005 · Lend it or return it

What does it save to change an array in place instead of returning a changed copy?

[`lent.mend`](lent.mend) and [`returned.mend`](returned.mend) print the same number. Both call a function a million times that adds 1 to one number of a board with 1,000 numbers. One gets the board lent and changes it. The other makes a new board and returns it.

```rust
add_one(mut board, i % 1000)          // lent
board = add_one(board, i % 1000)      // returned
```

## Reproduce

Needs Python 3.9 and a C compiler on macOS or Linux. Name one or more compilers. It takes about 20 seconds.

```sh
cd experiments/005
python3 run.py my-results.csv cc gcc-15
```

## Result

Apple M2, `-O2`. Median CPU time of 15 runs each, taking turns. [Every run](results-m2.csv)

| C compiler | Lent | Returned |
| --- | ---: | ---: |
| Apple clang 21 | 1.4 ms | 326.6 ms |
| gcc 15.2 | 1.8 ms | 309.4 ms |

**Neither compiler removes the copies.** The machine code of `returned.mend` has three calls to `memcpy`, and that of `lent.mend` has none. One changed number costs about 0.3 µs when the board is returned, nearly all of it for moving the other 999.

In [experiment 004](../004) clang removed a copy that nobody needed. Here it does not.

## Limits

- One machine that was not idle, two compilers, one program made to show the effect. A function that changes the whole board would gain much less.
- The times include starting the program. For the lent version that is probably most of the time, so do not read the numbers as "200 times faster" for anything else.
- The lent version was only compared with a copy, not with the same loop written without a function.
