# Packages in this repository

| Package | What it does | Used by |
| --- | --- | --- |
| [`csv`](csv/csv.mend) | Reads a CSV table cell by cell, in pieces of any size, and writes cells | [`summary`](../apps/summary), [`columns`](../apps/columns) |

To use one, go to the folder of your program and [add it](../docs/SPEC.md#packages):

```sh
mendlang add --folder shared/csv csv https://github.com/medevilunknown/Mend
```

If you have this repository on your computer, `mendlang add csv path/to/Mend/shared/csv` does the same without a network.

The top of the file says how to call it. Its tests run with `./mendlang test shared/csv/csv.mend`. The programs here have copies of their own, so a change has to be added to each of them, and [`tests/test_apps.py`](../tests/test_apps.py) notices if one was forgotten.
