# 002 · The hidden allocation

Can a tool find an allocation added deep inside a helper, and name the calls that lead to it?

This is a research prototype that reads C. It is not part of Anvil, and Mend's own contracts do not cover allocation yet. The findings feed [RFC 0001](../../docs/rfcs/0001-resource-contracts.md).

## Reproduce

Needs Python 3.9 and clang on macOS or Linux.

```sh
cd experiments/002
python3 effects.py                  # update.c alone; exits 1 because contracts fail
python3 effects.py --with-vendor    # also read the dependency
python3 -m unittest -v
python3 effects.py --compare --out my-results.csv
```

## Method

[update.c](update.c) has eight particle updates that promise not to allocate. [effects.py](effects.py) reads the call graph from clang's LLVM IR and searches it breadth first from each function. It reports `VIOLATED` with the shortest call chain, `UNKNOWN` when it reaches a function pointer or a function it cannot read, `TRUSTED` when it relied on a model of a library function, and `VERIFIED` otherwise.

```text
VIOLATED  update_smooth
  update.c:52 calls smooth
    update.c:20 calls scratch
      update.c:16 calls malloc
```

Two comparisons check the verdicts. Clang's own `-Wfunction-effects` reads the same file with its `nonallocating` attribute. A preloaded library counts the allocations each function really makes.

## Results

Apple M2, macOS, Apple clang 21. [Data](results.csv). Counts are allocations in one call.

| Function | Prototype, `update.c` only | With dependency source | Clang | Counted at `-O0` | Counted at `-O2` |
| --- | --- | --- | --- | ---: | ---: |
| update_in_place | verified | verified | no warning | 0 | 0 |
| update_recursive | verified | verified | no warning | 0 | 0 |
| update_direct | violated | violated | warning | 1 | 1 |
| update_smooth | violated | violated | warning | 1 | 1 |
| update_wind | unknown | violated | warning | 1 | 1 |
| update_clamp | unknown | verified | warning | 0 | 0 |
| update_dead_buffer | violated | violated | warning | 1 | **0** |
| update_callback, target that does not allocate | unknown | unknown | warning | 0 | 0 |
| update_callback, target that allocates | unknown | unknown | warning | 1 | 1 |

1. **Clang already finds every violation here.** For C and C++, use it. The prototype's additions are the separate unknown result, the full chain, and reading across files. Clang's note for `update_smooth` stops at `smooth`, and names `free` rather than `malloc`.
2. **The answer can depend on the optimizer.** At `-O2` clang removes the unused buffer in `update_dead_buffer`. The prototype then says verified, and the count agrees. A language rule should not change with a compiler flag, so RFC 0001 checks before optimization.
3. **Unknown is not a violation.** `update_wind` and `update_clamp` look the same from outside. Only one allocates.

## Limits

- Eight small functions written for this experiment. This says nothing about false alarms in real code.
- It reads LLVM's text format with regular expressions and handles C only. Static functions with the same name in two files would be merged. Inline assembly is not understood.
- The list of allocating functions is short and incomplete. A missing name gives unknown, not verified.
- Reachable does not mean executed. A call behind a false condition counts as a violation.
- The counting library covers `malloc`, `calloc` and `realloc`, and one call with one input.
