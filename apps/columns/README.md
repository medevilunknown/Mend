# Some columns of a CSV file, in Mend

Writes the columns that you name, in that order:

```sh
./mendlang build apps/columns/columns.mend
./build/columns people.csv height name
```

Run this from the main folder of the repository. The result is CSV too. A line with fewer cells than the first one gets empty cells, and a line with more is an error. If several columns have the name, it takes the first.

It reads 64 KB at a time and keeps one line in memory. Reading and writing cells is the package [`csv`](../../shared), which [`summary`](../summary) uses too. The tests compare the result with Python's `csv` module. Its speed was not measured.

An AI agent wrote this program.
