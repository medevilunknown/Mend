"""The same model in Python, written separately with ordinary fractions. It checks what the Mend program prints."""
import math
from collections import Counter

SHARES = (16, 64, 256, 1024, 4096)
NAMES = ('single bytes', 'pairs', 'fixed 90/10', *(f'adaptive 1/{n}' for n in SHARES))


def results(training, tested):
    follows = Counter(zip(training, training[1:]))
    before, count = Counter(training[:-1]), Counter(training)
    best = [max(range(256), key=lambda b: (follows[a, b], -b)) for a in range(256)]
    losses, weights = [0.0] * len(NAMES), [0.5] * len(SHARES)
    right = 0
    for a, b in zip(tested, tested[1:]):
        right += best[a] == b
        one = (count[b] + 1) / (len(training) + 256)
        two = (follows[a, b] + 1) / (before[a] + 256)
        for n, p in enumerate((one, two, .9 * two + .1 * one, *(w * two + (1 - w) * one for w in weights))):
            losses[n] -= math.log2(p)
        for n, share in enumerate(SHARES):
            w = weights[n] * two / (weights[n] * two + (1 - weights[n]) * one)
            weights[n] = w + (1 - 2 * w) / share
    pairs = max(len(tested) - 1, 0)
    return {'pairs': pairs, 'right': right, 'bits': [x / max(pairs, 1) for x in losses], 'total': len(training),
            'best': best, 'follows': [follows[a, b] for a in range(256) for b in range(256)]}
