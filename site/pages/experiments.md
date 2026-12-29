---
url: /experiments/
title: Experiments
description: Reproducible experiments that shape the design of Mend.
---
# Experiments

<p class="lead">Small tests that decide what goes into the language. They test ideas and costs.</p>

| Experiment | What we asked | What we found |
| --- | --- | --- |
| [001 · Where did 16 MiB go?](/memory.html) | What does one temporary array cost? | 16 MiB of peak memory and about twice the time, in C on Linux |
| [002 · The hidden allocation](/hidden-allocation.html) | Can a tool find an allocation inside a dependency and name the path to it? | Yes when it can read the code. The answer can change with the optimizer |
| [003 · Index checks and copies](https://github.com/medevilunknown/Mend/tree/main/experiments/003) | What does it cost to check every array index, or to copy an array for a call? | Checks: too little to see. A copy of 8,000 bytes: about 0.1 µs |
| [004 · One hidden copy](/one-line.html) | What does one unnoticed copy cost, and does the C compiler remove it? | Clang removes it. With gcc the program takes 20 times as long |
| [005 · Lend it or return it](https://github.com/medevilunknown/Mend/tree/main/experiments/005) | What does it save to change an array in place? | 1.4 ms instead of 327 ms, in a program made to show it. Neither C compiler removes the copies |
| [006 · A language model that counts](https://github.com/medevilunknown/Mend/tree/main/experiments/006) | Can a mixture of two simple models be as good as the better one, without knowing which that is? | Better than both on unfamiliar text, 5% worse on familiar text. All made up, and not a neural network |
| [007 · A small neural network](https://github.com/medevilunknown/Mend/tree/main/experiments/007) | Can a Mend program train one correctly, and how would we know? | Yes, for 33 weights: 95.6% of unseen points right, and the same weights as a second implementation |

## Every record

The [registry](https://github.com/medevilunknown/Mend/blob/main/experiments/registry.json) has the method, data, failed cases and limits of each experiment. *Measured* means that the data is there and you can run it again. *Reported* results come from earlier work without data, so do not rely on them.

{{experiments}}

Source and data are in the [experiments folder](https://github.com/medevilunknown/Mend/tree/main/experiments). If you get a different result, [tell us](https://github.com/medevilunknown/Mend/issues/new?template=replication.md).
