# sort in Mend

Sorts the lines of its input by their bytes, like `LC_ALL=C sort`. The input can have any size that fits in memory. It is the first Mend program that does not have to guess how much data will come.

```sh
python3 compiler/anvil.py build apps/sort/sort.mend
./build/sort < README.md
```

Run this from the main folder of the repository. You need Python 3.9 and a C compiler on macOS or Linux.

## How it uses memory

```rust
struct Text { bytes: [u8], used: i64 }
```

`Text` owns its bytes. When they are full, `grow` makes an array twice as long, copies the bytes and writes `text.bytes = move more`. That frees the old array. Nothing in the program frees anything by hand, and there is no garbage collector.

The sort keeps the numbers of the lines in two arrays and merges from one to the other. After each round they change places with `move`, which copies nothing.

## What Mend checks here

```rust
@deny(io, alloc, free, recursion, copy)
fn merge(bytes: [u8], start: [i64], from: [i64], mut to: [i64], width: i64) {
```

`merge` and the comparison inside it never allocate, free, print or copy an array. If someone adds a `new` to the comparison, the program is rejected.

The program is all Mend. `read` and `write` are [part of the compiler](../../docs/SPEC.md#standard-input-and-output) and never leave the array. Until 30 December 2026 a C file did this, and the promises depended on claims about it. It also trusted the size that it was given. The times below were measured with that version. [Both versions take the same time](../README.md).

## Compared with other languages

The [C version](others/sort.c) takes the same steps. It enlarges its memory with `realloc`, and copies whole lines with `memcpy`. The Rust and Python versions use the sort of their library, as a programmer in those languages would. Input: 500,000 made-up lines, 15 MB. Apple M2, median processor time of 11 runs, taking turns.

| Program | Compiler | Time | Peak memory |
| --- | --- | ---: | ---: |
| Rust, library sort | rustc 1.100 | 72 ms | 47.7 MB |
| C | clang 21 | 135 ms | 43.6 MB |
| C | gcc 15.2 | 140 ms | 43.6 MB |
| **Mend** | clang 21 | 168 ms | 55.4 MB |
| **Mend** | gcc 15.2 | 181 ms | 53.8 MB |
| Python, library sort | 3.12.8 | 227 ms | 144.9 MB |

**Mend takes 1.2 to 1.3 times as long as C with the same steps, and needs about a quarter more memory.** Rust's library has a better sort and takes less than half as long as Mend.

With the overflow and index checks taken out by hand, Mend takes 141 ms with clang and 155 ms with gcc. So the checks are most of the difference with clang, and more than half of it with gcc.

It was 183 and 194 ms before two changes. Anvil learned that a number below the length of an array needs no index check. And `after` now tests the ends of both lines once, so its loop needs no checks. What is left are mostly places that are read from another array, which nothing in the program limits.

Every run: [clang](results-m2-clang-relations.csv), [gcc](results-m2-gcc-relations.csv). Before the changes: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv). To repeat it, about 15 seconds for each compiler:

```sh
cd apps/sort
CC=gcc-15 python3 run.py my-results.csv
```

## Limits

- One machine that was not idle, and one kind of input.
- All of the input is in memory, and all of the output too. The `sort` of your system can use files when memory runs out. If this one has no memory left, it stops.
- An AI agent wrote all of these programs.
