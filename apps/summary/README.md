# A summary of a CSV file in Mend

Reads a table and prints one line about each column: how many cells hold a number, are empty or hold something else, and the sum, average, smallest and largest number.

```sh
./mendlang build apps/summary/summary.mend
./build/summary my-table.csv
```

Without a name it reads standard input. Run this from the main folder of the repository. You need Python 3.9 and a C compiler on macOS or Linux. For this table

```text
name,age,height
Asha,31,1.62
"Rao, Vikram",45,
Meera,28,1.7
```

it prints

```text
column,numbers,empty,other,sum,average,smallest,largest
name,0,0,3,,,,
age,3,0,0,104,34.666666666666664,28,45
height,2,1,0,3.3200000000000003,1.6600000000000001,1.62,1.7
```

The result is CSV too.

## What it reads

- The first line has the names of the columns. A line with fewer cells than that counts the others as empty. A line with more is an error.
- Quoted cells can hold commas, line ends and doubled quotes. A quote that is never closed, or text after a closing quote, is an error. Errors name the line.
- Lines end with a line feed, or with a carriage return and a line feed as from Excel. Lines with nothing in them are left out.
- Numbers look like `12`, `-0.5` or `1.5e-7`, with spaces around them if you like. `1,5`, `nan` and numbers too large for `f64` count as something else.

## How it works

It reads 64 KB at a time and keeps only the cell it is in and a few numbers for each column. So the file can be larger than the memory of the computer: with a file of 25 MB the program uses 1.4 MB. A single cell has to fit in memory.

Finding the cells is the package [`csv`](../../shared), which [`columns`](../columns) uses too. The times below are from before it was one, and [with it](../README.md#with-a-package) gcc makes a faster program.

[`lib/text.mend`](../../lib) turns text into the nearest `f64` and back. It is written in Mend, so the digits do not depend on the C library. What each addition rounds away is kept and added at the end. For `1e100`, `1` and `-1e100` the sum is 1.

The average is never below the smallest or above the largest number. It was once: for `24.96` three times, all four versions gave `24.959999999999997`, because the sum is rounded before it is divided. Comparing them with each other could not show that. A [test in `summary.mend`](summary.mend) that tries chosen numbers did. If the sum is too large for `f64`, both are `inf`. Plain addition gives 0.

```rust
@deny(io, alloc, free, recursion)
fn add_cell(mut table: Table, column: i64, cell: Text) {
```

Counting a cell never allocates or prints, including all of the number reading inside it. A `print` there is a compile error. Reading, writing and reporting errors is Mend too, with [`system`](../../docs/SPEC.md#standard-input-and-output). Until 30 December 2026 a C file did that, and the times below were measured with it. [Both versions take the same time](../README.md).

## Compared with other languages

The [C](others/summary.c) and [Rust](others/summary.rs) versions take the same steps, but read and write numbers with their libraries. [Python](others/summary.py) uses its `csv` module. All of them must print the same table. Input: 500,000 made-up lines with six columns, 25.5 MB. Apple M2, median processor time of 11 runs, taking turns.

| Program | Compiler | Time | Peak memory |
| --- | --- | ---: | ---: |
| Rust | rustc 1.100 | 107 ms | 1.7 MB |
| C | clang 21 | 111 ms | 1.4 MB |
| C | gcc 15.2 | 132 ms | 1.4 MB |
| **Mend** | clang 21 | 142 ms | 1.4 MB |
| **Mend** | gcc 15.2 | 183 ms | 1.4 MB |
| Python, `csv` module | 3.12.8 | 1,296 ms | 14.2 MB |

**Mend takes 1.3 times as long as C with clang and 1.4 times with gcc.** Python takes seven to nine times as long as Mend.

With the checks for overflow in additions and for indexes taken out by hand, Mend takes 139 ms with clang and 126 ms with gcc. So with gcc they explain all of the difference to C, and with clang almost none of it.

Every run: [clang](results-m2-clang.csv), [gcc](results-m2-gcc.csv). To repeat it, about half a minute for each compiler:

```sh
cd apps/summary
CC=gcc-15 python3 run.py my-results.csv
```

## What Mend still lacks

Writing this showed what is missing most. The heading was a list of 56 byte values at first, so Mend now has [`text.bytes`](../../docs/SPEC.md#the-bytes-of-a-string). [Modules](../../docs/SPEC.md#modules), arguments and [files](../../docs/SPEC.md#files) followed, so three files no longer have to be joined by hand and no C is left. The states of the reader in `csv` were numbers with a comment, and are an [enumeration](../../docs/SPEC.md#enumerations) now. This is still missing:

- **An answer that is not there.** Reading a number gives a structure with a field `good`, and nothing makes a program look at it. Enumerations whose cases have fields are [planned](../../docs/rfcs/0012-enumerations.md).

## Limits

- One machine that was not idle, and one kind of input.
- Dates, currency signs and thousands separators are not understood. The separator is always a comma.
- An AI agent wrote all of these programs.
