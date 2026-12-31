# unpack in Mend

Unpacks a gzip file, like `gunzip -c`:

```sh
./mendlang build apps/unpack/unpack.mend
./build/unpack file.gz > file
```

Run this from the main folder of the repository. You need Python 3.9 and a C compiler on macOS or Linux. Without a name, the program reads its input.

It is all Mend and uses no library for this. The file can have any size, because the program keeps only the last 64 KB of the result, as repeats can go back 32 KB.

## Damaged files

A damaged file ends with a message and exit status 1. What was unpacked before that is already written, as with `gunzip -c`.

The [tests](../../tests/test_apps.py) unpack what zlib packs, with all of its methods, and compare 400 damaged files with Python's `gzip` module: the program accepts those that Python accepts, and refuses the others. On 31 December 2026 we also tried 20,000 other files. One got a different answer. It had a bit set in its header that the [format](https://www.rfc-editor.org/rfc/rfc1952) reserves and tells programs to refuse. This program does, and Python does not.

Two more differences: zeros after the end of the file are refused, and the extra checksum that a header can have is read but not compared.

## Why cases that own arrays help

```rust
enum Table { codes(entries: [i64]), wrong }
```

A packed file describes its own codes, and a damaged one can describe codes that make no sense. `table` gives an array or `wrong`. The array cannot be reached without `match`, so no caller can forget the damaged file. The `match` copies nothing, and the compiler frees the array.

## What was missing in Mend

- **Operations for bits.** The checksum needs exclusive or. Mend has none, so the program looks up pairs of bytes in a table of 64 KB. It also divides by powers of two where others shift. The next section shows the price.
- **Changing two fields in one call.** `read(mut from.file, mut from.bytes, 0)` is refused, although the fields differ. The program reads into a new array and moves it into the structure, once for every 64 KB. This is an [open question](../../docs/rfcs/0003-changing-in-place.md#open-questions).
- **Another name for a field in `match`.** Two tables both have `entries`, and one name cannot be used twice. So each `match` has its own function.

## Compared with C

[The C version](others/unpack.c) takes the same steps. It is built twice: with bit operations, and with the ways around them that Mend needs. Input: 30.1 MB of made-up lines, packed to 9.3 MB. Apple M2, median processor time of 11 runs, taking turns.

| Program | clang 21 | gcc 15.2 | Peak memory |
| --- | ---: | ---: | ---: |
| **Mend** | 371 ms | 416 ms | 2.2 MB |
| Mend, checks removed | 317 ms | 372 ms | 2.2 MB |
| C, without bit operations | 318 ms | 368 ms | 1.8 MB |
| C | 184 ms | 200 ms | 1.8 MB |
| C with zlib | 37 ms | 38 ms | 1.5 MB |
| Python, which uses zlib | 96 ms | 97 ms | 12.1 MB |

- Mend takes 13% to 17% longer than C with the same steps. That is the price of its checks: without them, the times are within about 1%.
- **The missing bit operations cost more than the checks.** C takes 1.7 to 1.8 times as long without them.
- zlib is ten times as fast as this program. It is the work of many years, and this program was written to be read. To unpack files quickly, [call zlib](../zlib).

"Checks removed" is the C that Anvil writes, with the tests for overflow and indexes taken out. Mend does not offer it. This is one kind of text on one computer.

Every run: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv). To repeat it, half a minute for each compiler:

```sh
CC=gcc-15 python3 apps/unpack/run.py my-results.csv
```

An AI agent wrote this program.
