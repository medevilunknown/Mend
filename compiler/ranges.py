"""Find the checks that can never fail, from what is known about the numbers at each point.

This follows the control flow graph of one function at a time. A state has two parts. The ranges give the smallest
and largest value of each i64 slot. The bounds say how far one number can be above another: bounds[x, y] = c means
that x - y is at most c. So i < list.len is the bound -1 between i and the length of list.

The numbers are the i64 slots, given by their index, and the lengths of arrays and str, given by the slot and the fields that
lead to the array. A number that is missing can have any value, and so can parameters, results of calls and what is
read from arrays and structures. Only a store changes an i64 slot, because nothing can refer to one. A length changes
when the array is replaced, and maybe when its structure is lent to a call.

A branch on a comparison narrows the state on both sides. For a && b, the value of a goes through a slot and one more
block before the program branches on it. Such a block only passes bools on, so both ways are followed through it. At the start of a loop, a range that grows moves to the next
number that the function mentions and a bound that grows is dropped, so that the analysis ends.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right

from .ir import ARITHMETIC
from .layout import MOST_READ, any_length, split_array, target

LOW, HIGH = -2 ** 63, 2 ** 63 - 1
ANY = (LOW, HIGH)
# After this many changes at the start of a loop, a range that still grows can have any value on that side.
PATIENCE = 16
# A state has at most this many bounds, and following them takes at most this many steps from one number to another.
MOST_BOUNDS, FAR = 200, 8
# So many blocks in a row that only pass bools on are followed.
THROUGH = 8
# A function with more blocks times i64 slots, or one that takes more steps per block, keeps its checks.
LARGEST, STEPS = 100_000, 100
NEGATED = {'lt': 'ge', 'ge': 'lt', 'gt': 'le', 'le': 'gt', 'eq': 'ne', 'ne': 'eq'}


def unneeded(function):
    """The registers of the instructions whose check never fails."""
    numbers = sum(slot.ty == 'i64' for slot in function.slots)
    if numbers * len(function.blocks) > LARGEST:
        return set()
    found = _unneeded(function, True)
    return (_unneeded(function, False) if found is None else found) or set()


def _unneeded(function, related):
    """The same, or None if this takes too long. Bounds are used only if related is true."""
    types = {i.dst: i.ty for b in function.blocks for i in b.instructions if i.dst is not None}
    mentioned = {0}
    for block in function.blocks:
        for item in block.instructions:
            if item.op == 'const' and item.ty == 'i64':
                mentioned |= {item.imm - 1, item.imm, item.imm + 1}
    mentioned = sorted({LOW, HIGH, *(n for n in mentioned if LOW < n < HIGH)})
    passes = [all(i.op in ('load', 'store', 'not', 'const') and (i.ty or types[i.args[0]]) == 'bool' for i in b.instructions)
              for b in function.blocks]
    states, changes = [None] * len(function.blocks), [0] * len(function.blocks)
    states[0], waiting = _State({}, {}), {0}
    for _ in range(STEPS * len(function.blocks)):
        if not waiting:
            break
        n = min(waiting)
        waiting.remove(n)
        for to, loop, state in _Block(function, types, states[n], related, passes).run(n):
            if states[to] is None:
                states[to] = state
                waiting.add(to)
                continue
            joined = _join(states[to], state, mentioned, loop, changes[to])
            if joined != states[to]:
                states[to] = joined
                changes[to] += loop
                waiting.add(to)
    if waiting:
        return None
    found = set()
    for n, state in enumerate(states):
        if state is not None:
            run = _Block(function, types, state, related, passes)
            run.run(n)
            found |= run.unneeded
    return found


def _any(number):
    return ANY if isinstance(number, int) else (0, HIGH)


class _State:
    def __init__(self, ranges, bounds):
        self.ranges, self.bounds = ranges, bounds
        self.paths = {}         # what above found, until a bound changes

    def __eq__(self, other):
        return (self.ranges, self.bounds) == (other.ranges, other.bounds)

    def copy(self):
        new = _State(dict(self.ranges), dict(self.bounds))
        new.paths = dict(self.paths)
        return new

    def set(self, number, low, high):
        if (low, high) == _any(number):
            self.ranges.pop(number, None)
        else:
            self.ranges[number] = low, high

    def above(self, start, back=False):
        """How far start can be above other numbers, or with back, how far those can be above start."""
        if (start, back) in self.paths:
            return self.paths[start, back]
        if back not in self.paths:
            self.paths[back] = {}
            for (x, y), most in self.bounds.items():
                self.paths[back].setdefault(y if back else x, []).append((x if back else y, most))
        edges = self.paths[back]
        found = {start: 0}
        for _ in range(FAR if start in edges else 0):
            new = dict(found)
            for number, so_far in found.items():
                for to, most in edges.get(number, ()):
                    if to not in new or so_far + most < new[to]:
                        new[to] = so_far + most
            if new == found:
                break
            found = new
        self.paths[start, back] = found
        return found

    def range(self, number):
        def own(n):
            return self.ranges.get(n) or _any(n)
        return (max(own(n)[0] - far for n, far in self.above(number, back=True).items()),
                min(own(n)[1] + far for n, far in self.above(number).items()))

    def bound(self, x, y):
        """The smallest known c for which x - y is at most c."""
        from_ranges = self.range(x)[1] - self.range(y)[0]
        return min(from_ranges, self.above(x).get(y, from_ranges))

    def add(self, x, y, most):
        """Use that x - y is at most this number."""
        if x != y and most < self.bounds.get((x, y), most + 1) and ((x, y) in self.bounds or len(self.bounds) < MOST_BOUNDS):
            self.bounds[x, y] = most
            self.paths = {}

    def forget(self, number):
        """The number changes. What it said about two others stays."""
        self.ranges.pop(number, None)
        below = [(x, c) for (x, y), c in self.bounds.items() if y == number]
        above = [(y, c) for (x, y), c in self.bounds.items() if x == number]
        kept = {pair: c for pair, c in self.bounds.items() if number not in pair}
        more = dict(kept)
        for x, c in below:
            for y, d in above:
                if x != y:
                    more[x, y] = min(more.get((x, y), c + d), c + d)
        self.bounds, self.paths = more if len(more) <= MOST_BOUNDS else kept, {}

    def shift(self, number, by):
        """The number grows by this much."""
        self.bounds = {(x, y): c + by * ((x == number) - (y == number)) for (x, y), c in self.bounds.items()}
        self.paths = {}


def _join(old, new, mentioned, loop, changes):
    """What holds in both states."""
    ranges = _State({}, {})
    for number, (low, high) in old.ranges.items():
        other = new.ranges.get(number) or _any(number)
        if loop:
            if other[0] < low:
                low = LOW if changes >= PATIENCE else mentioned[bisect_right(mentioned, other[0]) - 1]
            if other[1] > high:
                high = HIGH if changes >= PATIENCE else mentioned[bisect_left(mentioned, other[1])]
        else:
            low, high = min(low, other[0]), max(high, other[1])
        ranges.set(number, max(low, _any(number)[0]), high)
    pairs = set(old.bounds)
    if changes < PATIENCE:
        pairs |= set(new.bounds)
    if loop and not changes:
        # Numbers that start with a known value may grow together.
        known = [n for n, (low, high) in old.ranges.items() if low == high]
        if len(known) ** 2 <= MOST_BOUNDS:
            pairs |= {(x, y) for x in known for y in known if x != y}
    bounds = {}
    for x, y in pairs:
        before, after = old.bound(x, y), new.bound(x, y)
        if after <= before or not loop:
            bounds[x, y] = max(before, after)
    if len(bounds) > MOST_BOUNDS:
        bounds = {pair: c for pair, c in bounds.items() if pair in old.bounds}
    return _State(ranges.ranges, bounds)


class _Block:
    """Follow the instructions of one block."""

    def __init__(self, function, types, state, related, passes):
        self.function, self.types, self.state, self.related, self.passes = function, types, state.copy(), related, passes
        self.ranges = {}        # of i64 registers, and of u8 registers made from one
        self.changes = {}       # how often each number was changed
        self.equals = {}        # a number, how often it was changed, and how far above it an i64 register is
        self.sizes = {}         # the same for the length of the array or str that a register is or refers to
        self.places = {}        # the slot and fields that a reference leads to, and None after an index
        self.conditions = {}    # the comparison that a bool register is the result of
        self.origins = {}       # the register that a bool register was made from, and whether it is equal
        self.bools = {}         # the same for the bool slots
        self.known = {}         # the value of a bool register that the program branched on
        self.unneeded = set()

    def range(self, register):
        return self.ranges.get(register, ANY)

    def current(self, equal):
        """The number and the distance, if the number did not change since."""
        if equal and equal[1] == self.changes.get(equal[0], 0):
            return equal[0], equal[2]
        return None

    def same(self, number, more=0):
        return number, self.changes.get(number, 0), more

    def forget(self, number):
        self.changes[number] = self.changes.get(number, 0) + 1
        self.state.forget(number)

    def narrow(self, register, low, high):
        """Use that a register is between two numbers. False if it cannot be."""
        old = self.range(register)
        low, high = self.ranges[register] = max(low, old[0]), min(high, old[1])
        equal = self.current(self.equals.get(register))
        if equal and (low, high) != ANY:
            number, more = equal
            old = self.state.ranges.get(number) or _any(number)
            self.state.set(number, max(low - more, old[0]), min(high - more, old[1]))
        return low <= high

    def relate(self, left, right, most):
        """Use that left - right is at most this, both given like the values of equals."""
        left, right = self.current(left), self.current(right)
        if self.related and left and right:
            self.state.add(left[0], right[0], most - left[1] + right[1])

    def most_above(self, left, right):
        """How far left can be above right, or None if nothing relates them."""
        left, right = self.current(left), self.current(right)
        if self.related and left and right:
            far = self.state.above(left[0]).get(right[0])
            return None if far is None else far + left[1] - right[1]
        return None

    def lengths_change(self, slot):
        """An array in this slot may be another one now, or any array if the slot is None."""
        known = {n for n in self.state.ranges if not isinstance(n, int)} | {
            n for pair in self.state.bounds for n in pair if not isinstance(n, int)}
        known |= {e[0] for e in [*self.equals.values(), *self.sizes.values()] if e and not isinstance(e[0], int)}
        for number in sorted(known):
            if slot is None or number[0] == slot:
                self.forget(number)

    def set_length(self, place, size, length):
        """The array at a place is new. Its length is that of size, and in the range length."""
        if place is None:
            return
        self.state.set(place, max(length[0], 0), length[1])
        self.relate(self.same(place), size, 0)
        self.relate(size, self.same(place), 0)

    def run(self, n, through=0):
        """The state for each block that can come next, and whether a loop starts there again."""
        block = self.function.blocks[n]
        for item in block.instructions:
            if not self.instruction(item):
                return []
        end, after = block.terminator, []
        if end.kind != 'branch':
            for to in end.targets:
                after += self.go(n, to, through)
            return after
        origin, equal = self.origins.get(end.args[0], (end.args[0], True))
        before = self.state, self.ranges, self.known, self.bools
        for to, value in zip(end.targets, (equal, not equal)):
            if before[2].get(origin, value) != value:
                continue
            self.state, self.ranges, self.known, self.bools = before[0].copy(), dict(before[1]), {**before[2], origin: value}, dict(before[3])
            if origin in self.conditions:
                op, left, right = self.conditions[origin]
                if not self.compare(op if value else NEGATED[op], left, right):
                    continue
            after += self.go(n, to, through)
        return after

    def go(self, n, to, through):
        loop = to <= n  # every loop has such an edge
        if self.passes[to] and not loop and through < THROUGH:
            return self.run(to, through + 1)
        return [(to, loop, self.state.copy())]

    def compare(self, op, left, right):
        """Use that a comparison holds. False if it cannot."""
        if op in ('gt', 'ge'):
            op, left, right = 'lt' if op == 'gt' else 'le', right, left
        a, b = self.range(left), self.range(right)
        if op in ('lt', 'le'):
            gap = op == 'lt'
            self.relate(self.equals.get(left), self.equals.get(right), -gap)
            return self.narrow(left, LOW, b[1] - gap) and self.narrow(right, a[0] + gap, HIGH)
        if op == 'eq':
            self.relate(self.equals.get(left), self.equals.get(right), 0)
            self.relate(self.equals.get(right), self.equals.get(left), 0)
            return self.narrow(left, *b) and self.narrow(right, *a)
        for x, y in (left, right), (right, left):
            if self.most_above(self.equals.get(x), self.equals.get(y)) == 0:
                self.relate(self.equals.get(x), self.equals.get(y), -1)
        return self.differ(left, a, b) and self.differ(right, b, a)

    def differ(self, register, own, other):
        if other[0] != other[1]:
            return True
        return self.narrow(register, own[0] + (own[0] == other[0]), own[1] - (own[1] == other[0]))

    def instruction(self, item):
        """False if the program always stops here."""
        op, dst = item.op, item.dst
        if op == 'const' and item.ty == 'i64':
            self.ranges[dst] = item.imm, item.imm
        elif op == 'const' and item.ty == 'bool':
            self.known[dst] = item.imm
        elif op == 'const' and item.ty == 'str':
            size = len(item.imm.encode('utf8'))
            self.sizes[dst], self.ranges[dst] = None, (size, size)
        elif op == 'load' and item.ty == 'str':
            self.sizes[dst], self.ranges[dst] = self.same((item.imm,)), self.state.range((item.imm,))
        elif op == 'bytes':
            self.sizes[dst], self.ranges[dst] = self.size(item.args[0])
        elif op == 'load' and item.ty == 'i64':
            self.ranges[dst] = self.state.range(item.imm)
            self.equals[dst] = self.same(item.imm)
        elif op == 'store' and self.types[item.args[0]] == 'i64':
            self.store(item.args[0], item.imm)
        elif op == 'store' and self.types[item.args[0]] == 'bool':
            self.bools[item.imm] = self.origins.get(item.args[0], (item.args[0], True))
        elif op in ('take', 'free') or op == 'store' and (any_length(self.types[item.args[0]]) or self.types[item.args[0]] == 'str'):
            # Before the slot changes, the number that the length of the new array equals.
            size, length = self.size(item.args[0]) if op == 'store' else (None, ANY)
            self.lengths_change(item.imm)
            if op == 'store':
                self.set_length((item.imm,), size, length)
        elif op == 'address':
            self.places[dst] = (item.imm,)
        elif op == 'part':
            place = self.places.get(item.args[0])
            self.places[dst] = place and (*place, item.imm)
        elif op == 'new':
            self.sizes[dst], self.ranges[dst] = self.equals.get(item.args[0]), self.range(item.args[0])
        elif op == 'put':
            size, length = self.size(item.args[1])
            place = self.places.get(item.args[0])
            self.lengths_change(place and place[0])
            self.set_length(place and (*place, item.imm), size, length)
        elif op in ('drop', 'get', 'empty', 'move', 'call', 'foreign'):
            for arg in item.args:
                ty = target(self.types[arg])
                if ty and not any_length(ty):
                    place = self.places.get(arg)
                    self.lengths_change(place and place[0])
        elif op in NEGATED and self.types[item.args[0]] == 'i64':
            self.conditions[dst] = op, *item.args
        elif op == 'not':
            origin, equal = self.origins.get(item.args[0], (item.args[0], True))
            self.origins[dst] = origin, not equal
        elif op == 'load' and item.ty == 'bool':
            self.origins[dst] = self.bools.setdefault(item.imm, (dst, True))
        elif op == 'index':
            array, at = item.args
            length = (split_array(target(self.types[array])) or (None,))[0]
            size, (least, most) = (None, (length, length)) if length else self.size(array)
            low, high = self.range(at)
            above = self.most_above(self.equals.get(at), size)
            if low >= 0 and (high < least or above is not None and above < 0):
                self.unneeded.add(dst)
            self.relate(self.equals.get(at), size, -1)
            return self.narrow(at, 0, most - 1)
        elif op == 'read_file':
            self.ranges[dst] = 0, min(self.size(item.args[1])[1][1], MOST_READ)
        elif op == 'length':
            self.equals[dst], self.ranges[dst] = self.size(item.args[0])
        elif op == 'narrow':
            low, high = self.range(item.args[0])
            if 0 <= low and high <= 255:
                self.unneeded.add(dst)
            self.ranges[dst] = max(low, 0), min(high, 255)
            return self.narrow(item.args[0], 0, 255)
        elif op == 'widen':
            low, high = self.range(item.args[0])
            self.ranges[dst] = max(low, 0), min(high, 255)
        elif op in ARITHMETIC or op == 'neg':
            low, high, safe = _result(op, *(self.range(a) for a in item.args))
            if safe and LOW <= low and high <= HIGH:
                self.unneeded.add(dst)
            self.ranges[dst] = low, high = max(low, LOW), min(high, HIGH)
            if op in ('add', 'sub'):
                a, b = item.args
                if op == 'add' and self.range(b)[0] != self.range(b)[1]:
                    a, b = b, a
                least, most = self.range(b)
                equal = self.equals.get(a)
                if least == most and equal:
                    self.equals[dst] = *equal[:2], equal[2] + (most if op == 'add' else -most)
            return low <= high
        return True

    def size(self, array):
        """What the length of an array equals, and its range."""
        if array in self.sizes:
            return self.sizes[array], self.ranges[array]
        place = self.places.get(array)
        if place is None or not any_length(target(self.types[array]) or self.types[array]):
            return None, (0, HIGH)
        return self.same(place), self.state.range(place)

    def store(self, value, slot):
        equal = self.current(self.equals.get(value))
        if equal and equal[0] == slot:
            self.state.shift(slot, equal[1])
            self.changes[slot] = self.changes.get(slot, 0) + 1
        else:
            self.forget(slot)
            if equal:
                self.relate(self.same(slot), self.equals[value], 0)
                self.relate(self.equals[value], self.same(slot), 0)
        self.state.set(slot, *self.range(value))
        if not equal or equal[0] == slot:
            self.equals[value] = self.same(slot)


def _result(op, a, b=None):
    """The range of the exact result, and whether the operation is safe if the result fits in 64 bits."""
    if op == 'neg':
        return -a[1], -a[0], True
    if op == 'add':
        return a[0] + b[0], a[1] + b[1], True
    if op == 'sub':
        return a[0] - b[1], a[1] - b[0], True
    if op == 'mul':
        corners = [x * y for x in a for y in b]
        return min(corners), max(corners), True
    if b == (0, 0):
        return 1, 0, False  # no result
    divides = b[0] > 0 or b[1] < 0
    if op == 'div':
        if divides:
            corners = [abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1) for x in a for y in b]
            return min(corners), max(corners), True
        most = max(-a[0], a[1])
        return -most, most, False
    most = max(-b[0], b[1]) - 1
    # C has no remainder where the quotient does not fit.
    safe = divides and not (a[0] == LOW and b[0] <= -1 <= b[1])
    return max(min(a[0], 0), -most), min(max(a[1], 0), most), safe
