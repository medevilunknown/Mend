"""The same network in Python, written separately. It has no formulas for the slopes.

Every calculation is recorded, and the slopes follow from walking back through the record (automatic differentiation).
So a mistake in the formulas of the Mend program cannot be repeated here.
"""


class Record:
    """Values, and for each one which others it was made from and how much it grows with them."""

    def __init__(self, weights):
        self.values, self.sources = list(weights), [()] * len(weights)

    def add(self, value, *sources):
        self.values.append(value)
        self.sources.append(sources)
        return len(self.values) - 1

    def weighted(self, pairs, always):
        """The sum of weight * input, where an input is a number, plus one more weight."""
        return self.add(sum(self.values[w] * x for w, x in pairs) + self.values[always], *pairs, (always, 1.0))

    def times(self, a, b):
        return self.add(self.values[a] * self.values[b], (a, self.values[b]), (b, self.values[a]))

    def squash(self, a):
        """x / (1 + |x|), which grows by 1 / (1 + |x|)^2."""
        below = 1.0 + abs(self.values[a])
        return self.add(self.values[a] / below, (a, 1.0 / below ** 2))

    def total(self, parts):
        return self.add(sum(self.values[p] for p in parts), *((p, 1.0) for p in parts))

    def slopes(self, count):
        grows = [0.0] * len(self.values)
        grows[-1] = 1.0
        for n in range(len(self.values) - 1, count - 1, -1):
            for source, by in self.sources[n]:
                grows[source] += grows[n] * by
        return grows[:count]


def random_numbers(seed):
    while True:
        seed = seed * 48271 % (2 ** 31 - 1)
        yield seed / (2 ** 31 - 1) * 2 - 1


def points(numbers, count):
    made = [(next(numbers), next(numbers)) for _ in range(count)]
    return [(x, y, 1.0 if x * x + y * y < 0.5 else -1.0) for x, y in made]


def network(weights, x, y):
    """Weights 0 to 23 belong to the hidden layer, three for each unit, and 24 to 32 to the output."""
    r = Record(weights)
    units = [r.squash(r.weighted([(3 * k, x), (3 * k + 1, y)], 3 * k + 2)) for k in range(8)]
    r.total([r.times(24 + k, unit) for k, unit in enumerate(units)] + [32])
    return r


def straight_line(weights, x, y):
    """What is left without a hidden layer."""
    r = Record(weights)
    r.weighted([(0, x), (1, y)], 2)
    return r


def slopes(model, weights, point):
    x, y, wanted = point
    r = model(weights, x, y)
    off = r.values[-1] - wanted
    r.add(off * off, (len(r.values) - 1, 2 * off))
    return r.slopes(len(weights))


def output(model, weights, point):
    return model(weights, *point[:2]).values[-1]


def mean_error(model, weights, some):
    return sum((output(model, weights, p) - p[2]) ** 2 for p in some) / len(some)


def right(model, weights, some):
    return sum((output(model, weights, p) > 0) == (p[2] > 0) for p in some)


def train(model, weights, some, rounds, rate=0.05):
    for _ in range(rounds):
        for p in some:
            weights = [w - rate * s for w, s in zip(weights, slopes(model, weights, p))]
    return weights


def start():
    numbers = random_numbers(2026)
    training, unseen = points(numbers, 400), points(numbers, 2000)
    hidden, out = [], []
    for _ in range(8):
        hidden += [next(numbers) for _ in range(3)]
        out.append(next(numbers))
    return training, unseen, hidden + out + [0.0]


def results():
    """In the form in which run.py reads the output of the Mend program, without the comparison with small changes."""
    training, unseen, weights = start()
    found = {'slopes': slopes(network, weights, training[0]), 'right before': right(network, weights, unseen),
             'errors': [mean_error(network, weights, training)]}
    for _ in range(5):
        weights = train(network, weights, training, 20)
        found['errors'].append(mean_error(network, weights, training))
    return {**found, 'right in training': right(network, weights, training), 'right': right(network, weights, unseen), 'weights': weights}


def baselines():
    training, unseen, _ = start()
    line = train(straight_line, [0.0] * 3, training, 100)
    return {'always outside': sum(p[2] < 0 for p in unseen), 'straight line': right(straight_line, line, unseen)}
