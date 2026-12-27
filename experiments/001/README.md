# 001 · Where did 16 MiB go?

[Read the illustrated explanation](https://mend-build-notes.rohitkumargond129.chatgpt.site)

For 4,194,304 floats, compute twice the input plus one. The split version materializes the intermediate array. The fused version finishes each element in a single pass. Each 4-byte float array occupies 16 MiB. Zero-initialized static storage need not occupy an equivalent amount of disk space.

## Reproduce

Use Python 3 and GCC on Linux. In a fresh checkout run:

```sh
cd experiments/001
python3 bench.py
```

This overwrites results.csv locally. Preserve your run under a new name before restoring the original. The script prints medians in column order after the version name. Compare files with `git diff -- results.csv`. The benchmark uses GCC-specific attributes and Linux peak RSS units.

## Recorded medians

Linux x86-64 shared host, GCC 14.2.0. Flags are pinned in bench.py. Each executable links one variant using section garbage collection. Fifteen pairs alternate run order. Each new process initializes input, makes 5 warm-up and 100 additional calls, and validates the entire final array. All 30 passed. Wall time includes launch, warm-up, validation and exit.

| Variant | Wall ms | CPU ms | Peak KiB | Minor faults | Binary bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| split | 255.8871 | 255.591 | 49536 | 12445 | 15832 |
| fused | 132.1982 | 131.822 | 33152 | 8349 | 15800 |

These C results do not measure Mend, GPU work, power or physical memory traffic. CPU model, frequency and competing host load were uncontrolled. Timing differences will vary. An intermediate array cannot simply be discarded if another consumer needs it.
