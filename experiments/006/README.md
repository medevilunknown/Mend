# 006 · A language model that counts

Can Mend learn from text and predict what comes next? And can a mixture of two simple models be as good as the better one, without knowing which that is?

[`model.mend`](model.mend) counts which byte follows which. That is a statistical model from long before neural networks, and not a neural network itself. This is an independent reproduction of an experiment from 29 December 2026 (`H-007` in the [registry](../registry.json)), whose code and data we do not have.

## How it works

The program reads its training text in blocks of 64 KB. For each of the 256 byte values it counts what came next, in a table of 256 by 256 numbers (512 KB). Then it reads a second text and predicts each byte of it in several ways:

- **Single bytes:** how common a byte is, whatever came before.
- **Pairs:** how often it came after the previous byte. Every count gets one added, so nothing is impossible.
- **Fixed 90/10:** nine parts pairs, one part single bytes.
- **Adaptive:** the parts change after every byte, in favour of the model that predicted it better. A small share always goes back to both, so neither is ever ruled out.

The score is in bits per byte: how much it would take to store the text with these predictions. Less is better, and 8 is no prediction at all.

Mend has no fractions yet. `1.5` is a syntax error (E0100) and `f32` an unknown type (E0205). So the program works with whole numbers and finds logarithms by repeated squaring. [`reference.py`](reference.py) does the same with ordinary fractions, and every run is compared with it.

## Reproduce

Needs Python 3.9 and a C compiler on macOS or Linux. It takes about 10 seconds.

```sh
cd experiments/006
python3 run.py my-results.json cc
```

## Result

Trained on 30,000 made-up lines such as `job 15 on node 1 reports idle`, 988,956 bytes. *Jobs* are later lines of the same kind. *Events* are about video and audio. *Settings* are lines such as `timeout = 512;`. Bits per byte:

| Text | Single bytes | Pairs | Fixed 90/10 | Adaptive | Best guess right |
| --- | ---: | ---: | ---: | ---: | ---: |
| Jobs | 4.2376 | **1.8509** | 1.9623 | 1.9416 | 49.99% |
| Events | 6.9962 | 11.6896 | 7.8994 | **6.8105** | 8.45% |
| Settings | 9.1412 | 10.2089 | 8.3727 | **8.2395** | 5.93% |

**The adaptive mixture was better than the fixed one on all three texts.** On both unfamiliar ones it also beat each single model. On familiar text it was 5% worse than pairs alone, which is the price of staying ready to change.

**On settings every model was worse than no prediction at all,** which costs 8 bits. Counting pairs learns one kind of text, not language.

How fast the mixture adapts was chosen on separate jobs and events, by the lowest sum of both. Settings played no part in that. Results with [clang](results-m2-clang.json) and [gcc](results-m2-gcc.json) are the same on an Apple M2.

All 12 comparisons with the reference agree: every count and prediction exactly, and every score within 0.0001 bits. They include an empty input, one byte, all 256 values, pairs across two blocks, and random bytes.

## Next to the historical run

| | Reported | Here |
| --- | ---: | ---: |
| Training bytes | 988,917 | 988,956 |
| Best guess right, familiar text | 50.05% | 49.99% |
| Single bytes, pairs, 90/10 | 4.2402, 1.8522, 1.9635 | 4.2376, 1.8509, 1.9623 |
| Unfamiliar text | 6.3703, 12.7851, 7.9447 | 6.9962, 11.6896, 7.8994 |

The familiar numbers agree closely, although the random choices differ. The unfamiliar text was not kept, so ours is another one and those numbers cannot be compared.

## Limits

- All text is made up and very regular. Real text would be harder, and we have not tried it.
- The mixture learns while it is tested, from bytes that it has already predicted. The fixed ones do not.
- The adaptive mixture was chosen with events in the validation data, so only settings tests a kind of text that nobody had looked at.
- Nothing here measures speed.
