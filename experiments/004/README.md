# 004 · One hidden copy

What does one unnoticed copy cost in Mend, and does the C compiler remove it?

[`copied.mend`](copied.mend) and [`direct.mend`](direct.mend) print the same number. A function gets a table of 200 rows with 500 numbers each, and adds up ten numbers of one row. It is called a million times. The only difference is that one version first gives the row a name:

```rust
let row = table[y]
```

That line copies 4,000 bytes.

## Reproduce

Needs Python 3.9 and a C compiler on macOS or Linux. Name one or more compilers. It takes a few seconds.

```sh
cd experiments/004
python3 run.py my-results.csv cc gcc-15
```

## Result

Apple M2, `-O2`. Median CPU time of 15 runs each, taking turns. [Every run](results-m2.csv)

| C compiler | Without the copy | With the copy |
| --- | ---: | ---: |
| Apple clang 21 | 2.4 ms | 3.0 ms |
| gcc 15.2 | 4.5 ms | 90.5 ms |

**Clang removes the copy, gcc does not.** In clang's output the function has no call to `memcpy`. In gcc's it has one, and the program takes 20 times as long. That is about 0.09 µs for each call.

So the source does not tell you what you pay, and neither does a test with one compiler. This is why `@deny(copy)` counts copies in the source ([RFC 0002](../../docs/rfcs/0002-arrays-and-structures.md)), whatever an optimizer may do about them later.

## Limits

- One machine that was not idle, two compilers, one program made to show the effect. A function that does more work with the row would hide it.
- The clang difference of 0.6 ms was not looked into.
