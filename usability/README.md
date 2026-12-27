# Usability tasks

Six tasks for someone who has never used Mend. They take about half an hour. We want to find where Mend is confusing, not test the person.

You need Python 3.9 or newer, a C compiler and this repository. Run programs with `python3 compiler/anvil.py run FILE.mend` from the main folder. Use the [specification](../docs/SPEC.md) as much as you like.

| | Task | Finished when |
| --- | --- | --- |
| 1 | Follow the quick start in the [README](../README.md) | You see `Hello, Mend!` |
| 2 | Write a program that prints the sum of all numbers from 1 to 100 that divide by 3 | It prints `1683` |
| 3 | Make [fix-names.mend](fix-names.mend) run. Read only the errors, not the specification | It prints `30` |
| 4 | Make [fix-types.mend](fix-types.mend) run, in the same way | It prints `true` |
| 5 | [stops.mend](stops.mend) stops with a message. Say why, then make it finish | It prints `24` |
| 6 | [finds.mend](finds.mend) prints a line it should not. Find the function that does it and remove the line | It prints only `10` |

## Report

Copy this into a [new issue](https://github.com/medevilunknown/Mend/issues/new). Leave out your name if you like, and any private paths.

```text
Languages I use most:
System and C compiler:

Task | minutes | runs of the compiler | finished without help? | what was confusing
1    |         |                      |                        |
2    |         |                      |                        |
3    |         |                      |                        |
4    |         |                      |                        |
5    |         |                      |                        |
6    |         |                      |                        |

The most annoying thing:
Something you expected to exist:
```

One session is an anecdote. We publish results after five, including the bad ones.
