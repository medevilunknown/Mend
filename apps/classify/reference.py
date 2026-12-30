"""The same network in Python, with slopes from automatic differentiation instead of formulas.

Prints what classify.mend should print, up to the number of rounds given (10), and two simple guesses."""
import math
import sys


class Number:
    """A value that remembers how it was calculated."""
    def __init__(self, value, *parents):
        self.value, self.parents, self.slope = value, parents, 0.0  # parents: (number, slope towards it)

    def __add__(self, other):
        return Number(self.value + other.value, (self, 1.0), (other, 1.0))

    def __mul__(self, other):
        return Number(self.value * other.value, (self, other.value), (other, self.value))

    def apply(self, function, slope):
        return Number(function(self.value), (self, slope(self.value)))


def slopes(result, weights):
    order, seen, todo = [], set(), [(result, False)]
    while todo:
        node, done = todo.pop()
        if done:
            order.append(node)
        elif id(node) not in seen:
            seen.add(id(node))
            todo.append((node, True))
            todo.extend((parent, False) for parent, _ in node.parents)
    result.slope = 1.0
    for node in reversed(order):
        for parent, slope in node.parents:
            parent.slope += node.slope * slope
    return [w.slope for w in weights]


class Random:
    seed = 2026

    def next(self):
        self.seed = self.seed * 48271 % 2147483647
        return self.seed / 2147483647 * 2 - 1


UNITS = 12


def start():
    random = Random()

    def points(count):
        out = []
        for _ in range(count):
            x, y = random.next(), random.next()
            distance = math.hypot(x, y)
            out.append((x, y, (distance > 0.5) + (distance > 0.8)))
        return out
    training, unseen = points(300), points(2000)
    return training, unseen, [random.next() for _ in range(3 * UNITS + (UNITS + 1) * 3)]


def mean_loss(weights, points):
    total = Number(0.0)
    for x, y, ring in points:
        hidden = [(weights[k] * Number(x) + weights[UNITS + k] * Number(y) + weights[2 * UNITS + k]).apply(math.tanh, lambda v: 1 / math.cosh(v) ** 2)
                  for k in range(UNITS)] + [Number(1.0)]
        scores = [sum((h * weights[3 * UNITS + 3 * k + c] for k, h in enumerate(hidden)), Number(0.0)) for c in range(3)]
        most = Number(-max(s.value for s in scores))
        all_chances = sum(((s + most).apply(math.exp, math.exp) for s in scores), Number(0.0))
        total += all_chances.apply(math.log, lambda v: 1 / v) + (scores[ring] + most) * Number(-1.0)
    return total * Number(1 / len(points))


def results(rounds=10):
    training, unseen, weights = start()
    out = {'loss before': mean_loss([Number(w) for w in weights], training).value}
    for _ in range(rounds):
        numbers = [Number(w) for w in weights]
        weights = [w - s for w, s in zip(weights, slopes(mean_loss(numbers, training), numbers))]
    out[f'loss after {rounds} rounds'] = mean_loss([Number(w) for w in weights], training).value
    return out


if __name__ == '__main__':
    for name, value in results(int(sys.argv[1]) if len(sys.argv) > 1 else 10).items():
        print(name, value, sep='\n')
    rings = [ring for *_, ring in start()[1]]
    print('unseen points in each ring', [rings.count(ring) for ring in range(3)])
