# wc in Mend

Counts the lines, words and bytes of its input, like the `wc` that comes with macOS and Linux. It is the first program in Mend that does something useful with data from outside.

```sh
python3 compiler/anvil.py build apps/wc/wc.mend
./build/wc < README.md
```

It prints three numbers, one on each line. Run this from the main folder of the repository. You need Python 3.9 and a C compiler on macOS or Linux.

## What Mend checks here

```rust
@deny(io, recursion, copy)
fn count(block: [65536 of u8], size: i64, mut total: Counts) {
```

`count` cannot print, call itself or copy the 64 KB block. If someone adds a `print` to it, the program is rejected. In C, Rust, Go and Python nothing in the function's declaration says this.

The program is all Mend. `read` is [part of the compiler](../../docs/SPEC.md#standard-input-and-output) and never writes outside the block. Until 30 December 2026 a C file did the reading, and the promise not to print depended on a claim about it. The times below were measured with that version. [Both versions take the same time](../README.md).

## Compared with other languages

The [same program](others) in C, Rust and Go uses the same steps and a block of the same size. The Python version uses `count` and `split`, as a Python programmer would. Input: 64 MB of made-up words. Apple M2, median processor time of 11 runs, taking turns.

| Program | Compiler | Time | Peak memory |
| --- | --- | ---: | ---: |
| C | clang 21 | 32 ms | 1.4 MB |
| Rust | rustc 1.100 | 112 ms | 1.5 MB |
| C | gcc 15.2 | 127 ms | 1.4 MB |
| **Mend** | gcc 15.2 | 129 ms | 1.4 MB |
| Go | go 1.26.1 | 147 ms | 3.9 MB |
| **Mend** | clang 21 | 156 ms | 1.4 MB |
| Python | 3.12.2 | 292 ms | 10.1 MB |

**With gcc, Mend takes about as long as C. With clang it takes almost five times as long.** Two more programs show where the time goes:

| Program | clang | gcc |
| --- | ---: | ---: |
| Mend, with the overflow and index checks taken out by hand | 139 ms | 116 ms |
| C, when the compiler may not handle several bytes at once | 59 ms | 129 ms |

- The checks cost about a tenth of the time with either compiler.
- Clang makes the C version fast by handling many bytes in one step. It did not do that for Mend, even without the checks. Mend is also much slower than C one byte at a time, and we have not found out why.

## Before Mend had bytes

The first version kept every byte in a 64-bit number, because Mend had no `u8`. It was measured the same way, earlier on the same day.

| Mend | clang | gcc | Peak memory |
| --- | ---: | ---: | ---: |
| Numbers | 157 ms | 143 ms | 1.9 MB |
| Bytes | 156 ms | 129 ms | 1.4 MB |
| Numbers, checks taken out | 102 ms | 130 ms | |
| Bytes, checks taken out | 139 ms | 116 ms | |

Bytes save memory, and time only with gcc. In the same two gcc sessions C went from 120 to 127 ms, so small differences mean little. With clang and no checks, bytes were slower than numbers.

Every run: [clang](results-m2-clang-bytes.csv), [gcc](results-m2-gcc-bytes.csv). With numbers: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv). To repeat it, about 20 seconds for each compiler:

```sh
cd apps/wc
CC=gcc-15 python3 run.py my-results.csv
```

## Limits

- One machine that was not idle, and one kind of input.
- Rust and Go check overflow or an index in fewer places than Mend. Rust built with `-O` does not check overflow, and Go never does.
- Words are separated by the six ASCII space characters. The `wc` of your system can count differently for other languages.
- An AI agent wrote all of these programs. We did not measure how much work each of them took, so this says nothing about that.
