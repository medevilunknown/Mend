# wc in Mend

Counts the lines, words and bytes of its input, like the `wc` that comes with macOS and Linux. It is the first program in Mend that does something useful with data from outside.

```sh
python3 compiler/anvil.py build apps/wc/wc.mend --with apps/wc/input.c
./build/wc < README.md
```

It prints three numbers, one on each line. Run this from the main folder of the repository. You need Python 3.9 and a C compiler on macOS or Linux.

## What Mend checks here

```rust
@deny(io, recursion, copy)
fn count(block: [65536 of i64], size: i64, mut total: Counts) {
```

`count` cannot print, call itself or copy the 512 KB block. If someone adds a `print` to it, the program is rejected. In C, Rust, Go and Python nothing in the function's declaration says this.

Mend cannot read files or input itself. [`input.c`](input.c) does that, and the program relies on a claim that it prints nothing. `--test-claims` checks that claim while the program runs.

## Compared with other languages

The [same program](others) in C, Rust and Go uses the same steps and a block of the same size. The Python version uses `count` and `split`, as a Python programmer would. Input: 64 MB of made-up words. Apple M2, median processor time of 11 runs, taking turns.

| Program | Compiler | Time | Peak memory |
| --- | --- | ---: | ---: |
| C | clang 21 | 33 ms | 1.4 MB |
| Rust | rustc 1.100 | 108 ms | 1.5 MB |
| C | gcc 15.2 | 120 ms | 1.4 MB |
| Go | go 1.26.1 | 139 ms | 3.9 MB |
| **Mend** | gcc 15.2 | 143 ms | 1.9 MB |
| **Mend** | clang 21 | 157 ms | 1.9 MB |
| Python | 3.12.2 | 293 ms | 10.2 MB |

**With clang, Mend takes almost five times as long as C. With gcc it takes 1.2 times as long.** Two more programs show why:

| Program | clang | gcc |
| --- | ---: | ---: |
| Mend, with the overflow and index checks taken out by hand | 102 ms | 130 ms |
| C, when the compiler may not handle several bytes at once | 59 ms | 123 ms |

- The checks cost about a third of the time with clang and a tenth with gcc.
- Clang makes the C version fast by handling many bytes in one step. It did not do that for Mend, even without the checks.
- Mend has no byte type yet, so every byte takes the space of a 64-bit number.

Every run: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv). To repeat it, about 20 seconds for each compiler:

```sh
cd apps/wc
CC=gcc-15 python3 run.py my-results.csv
```

## Limits

- One machine that was not idle, and one kind of input.
- Rust and Go check overflow or an index in fewer places than Mend. Rust built with `-O` does not check overflow, and Go never does.
- Words are separated by the six ASCII space characters. The `wc` of your system can count differently for other languages.
- An AI agent wrote all of these programs. We did not measure how much work each of them took, so this says nothing about that.
