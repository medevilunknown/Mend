"""Find the checks that can never fail, from the smallest and largest value each number can have.

This follows the control flow graph of one function at a time. A state gives the range of each i64 slot at one
point. A slot that is missing can have any value, and so can parameters, results of calls and what is read from
arrays and structures. Only a store changes an i64 slot, because nothing can refer to one.

A branch on a comparison narrows the ranges on both sides. At the start of a loop, a range that grows moves to
the next number that the function mentions, so that the analysis ends.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right

from .ir import ARITHMETIC
from .layout import split_array, target

LOW, HIGH = -2 ** 63, 2 ** 63 - 1
ANY = (LOW, HIGH)
# After this many changes at the start of a loop, a range that still grows can have any value on that side.
PATIENCE = 16
# A function with more blocks times i64 slots, or one that takes more steps per block, keeps its checks.
LARGEST, STEPS = 100_000, 100
NEGATED = {'lt': 'ge', 'ge': 'lt', 'gt': 'le', 'le': 'gt', 'eq': 'ne', 'ne': 'eq'}


def unneeded(function):
    """The registers of the instructions whose check never fails."""
    numbers = sum(slot.ty == 'i64' for slot in function.slots)
    if numbers * len(function.blocks) > LARGEST:
        return set()
    types = {i.dst: i.ty for b in function.blocks for i in b.instructions if i.dst is not None}
    mentioned = {0}
    for block in function.blocks:
        for item in block.instructions:
            if item.op == 'const' and item.ty == 'i64':
                mentioned |= {item.imm - 1, item.imm, item.imm + 1}
    mentioned = sorted({LOW, HIGH, *(n for n in mentioned if LOW < n < HIGH)})
    states, changes = [None] * len(function.blocks), [0] * len(function.blocks)
    states[0], waiting = {}, {0}
    for _ in range(STEPS * len(function.blocks)):
        if not waiting:
            break
        n = min(waiting)
        waiting.remove(n)
        for to, state in _Block(function, types, states[n]).run(function.blocks[n]):
            if states[to] is None:
                states[to] = state
                waiting.add(to)
                continue
            joined = {}
            for slot, (low, high) in states[to].items():
                if slot not in state:
                    continue
                other = state[slot]
                if to <= n:  # every loop has such an edge
                    if other[0] < low:
                        low = LOW if changes[to] >= PATIENCE else mentioned[bisect_right(mentioned, other[0]) - 1]
                    if other[1] > high:
                        high = HIGH if changes[to] >= PATIENCE else mentioned[bisect_left(mentioned, other[1])]
                else:
                    low, high = min(low, other[0]), max(high, other[1])
                if (low, high) != ANY:
                    joined[slot] = (low, high)
            if joined != states[to]:
                states[to] = joined
                changes[to] += to <= n
                waiting.add(to)
    if waiting:
        return set()
    found = set()
    for block, state in zip(function.blocks, states):
        if state is not None:
            run = _Block(function, types, state)
            run.run(block)
            found |= run.unneeded
    return found


class _Block:
    """Follow the instructions of one block."""

    def __init__(self, function, types, state):
        self.function, self.types, self.state = function, types, dict(state)
        self.ranges = {}        # of i64 registers, and of u8 registers made from one
        self.stores = {}        # how often each slot was changed
        self.holds = {}         # the slot that had the value of a register, after that many changes
        self.conditions = {}    # the comparison that a bool register is the result of
        self.unneeded = set()

    def range(self, register):
        return self.ranges.get(register, ANY)

    def narrow(self, register, low, high):
        """Use that a register is between two numbers. False if it cannot be."""
        old = self.range(register)
        new = self.ranges[register] = max(low, old[0]), min(high, old[1])
        slot, stores = self.holds.get(register, (None, 0))
        if slot is not None and stores == self.stores.get(slot, 0) and new != ANY:
            old = self.state.get(slot, ANY)
            self.state[slot] = max(new[0], old[0]), min(new[1], old[1])
        return new[0] <= new[1]

    def run(self, block):
        """The state for each block that can come next."""
        for item in block.instructions:
            if not self.instruction(item):
                return []
        end = block.terminator
        if end.kind != 'branch' or end.args[0] not in self.conditions:
            return [(to, self.state) for to in end.targets]
        op, left, right = self.conditions[end.args[0]]
        before, ranges, after = self.state, self.ranges, []
        for to, known in zip(end.targets, (op, NEGATED[op])):
            self.state, self.ranges = dict(before), dict(ranges)
            if self.compare(known, left, right):
                after.append((to, self.state))
        return after

    def compare(self, op, left, right):
        """Use that a comparison holds. False if it cannot."""
        if op in ('gt', 'ge'):
            op, left, right = 'lt' if op == 'gt' else 'le', right, left
        a, b = self.range(left), self.range(right)
        if op in ('lt', 'le'):
            gap = op == 'lt'
            return self.narrow(left, LOW, b[1] - gap) and self.narrow(right, a[0] + gap, HIGH)
        if op == 'eq':
            return self.narrow(left, *b) and self.narrow(right, *a)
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
        elif op == 'load' and item.ty == 'i64':
            self.ranges[dst] = self.state.get(item.imm, ANY)
            self.holds[dst] = item.imm, self.stores.get(item.imm, 0)
        elif op == 'store' and self.types[item.args[0]] == 'i64':
            value, slot = item.args[0], item.imm
            self.stores[slot] = self.stores.get(slot, 0) + 1
            self.holds[value] = slot, self.stores[slot]
            self.state.pop(slot, None)
            if self.range(value) != ANY:
                self.state[slot] = self.range(value)
        elif op in NEGATED and self.types[item.args[0]] == 'i64':
            self.conditions[dst] = op, *item.args
        elif op == 'not' and item.args[0] in self.conditions:
            known, left, right = self.conditions[item.args[0]]
            self.conditions[dst] = NEGATED[known], left, right
        elif op == 'index':
            # The length of an array that can have any is at most the largest number.
            length = (split_array(target(self.types[item.args[0]])) or (None,))[0]
            low, high = self.range(item.args[1])
            if length and 0 <= low and high < length:
                self.unneeded.add(dst)
            return self.narrow(item.args[1], 0, (length or HIGH) - 1)
        elif op == 'length':
            self.ranges[dst] = 0, HIGH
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
            return low <= high
        return True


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
