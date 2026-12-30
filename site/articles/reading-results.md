---
number: 013
topic: Benchmarks
date: 2026-12-30
title: What can five loops tell us?
description: How to check a reported median and the limits of a safety example.
---
The [scorecard](/scorecard/) shows 101.5 ms for Mend particles and 64.9 ms for plain C. Change the comparison to checked C and its median becomes 102.8 ms. All three measurements came from the same laptop. Which C program would your application need?

From the Mend root, check the recorded tables and the ownership example with this command.

```sh
python3 -m unittest discover -s tests -p test_evidence.py
```

All four tests should pass. One checks the sieve memory and executable sizes against the raw samples. The runner test checks warm-ups and missing toolchains. One recomputes the CPU medians from the [recorded runs](/scorecard/#run-it-yourself). The other checks that the compiler rejects a specific use after a move and accepts its corrected version. It uses the pinned compiler from Mend revision 7dd0b26.

The test cannot tell whether an algorithm was a better choice. If one implementation gets a better algorithm, try the same change in the others. Measure checking an edit separately from building an executable and running it. Keep slow runs visible.

An ownership example gives us a regression test. It cannot establish memory safety across every control flow path or a foreign call.
