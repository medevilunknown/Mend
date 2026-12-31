"""Check on the IR that every array made with new is freed exactly once and never used afterwards.

Lowering decides where each array is freed. This does not trust it: it follows every path through the control flow
graph and knows nothing about scopes, branches or loops. A mistake it finds is a compiler bug, never one in the source.

At each point it knows which places hold an array, which registers do, and which registers refer into an array that is
gone. A place is a slot, or the result of the function, together with the way to a field, because a structure can own
several arrays. A File counts as an array here: it is closed exactly once. Where paths meet, they must agree about the places and the registers that own one.
"""
from __future__ import annotations

from .layout import any_length, in_place, owned_parts, target

RESULT = 'result'


def owns(function, slot, structs):
    """Whether a slot is for something that it owns: an array of any length, or a structure with one."""
    return bool(owned_parts(function.slots[slot].ty, structs)) and (slot >= function.params or function.takes[slot])


class _Problem(Exception):
    pass


def problem(function, functions, structs):
    """What is wrong with how a function owns arrays, or None. The types have been checked.

    functions has every function by name, and structs the ways to the arrays that each structure owns.
    """
    roots = {slot: s.ty for slot, s in enumerate(function.slots)}
    if in_place(function.result):
        roots[RESULT] = function.result
    places = {root: frozenset((root, way) for way in owned_parts(ty, structs)) for root, ty in roots.items()}
    items = [item for block in function.blocks for item in block.instructions]
    owned = {item.dst for item in items if any_length(item.ty)}
    if not any(places.values()) and not owned:
        return None
    # What the caller lends is full at the start and has to be at the end. The rest starts empty and ends empty.
    lent = frozenset().union(*(places[slot] for slot in range(function.params) if not function.takes[slot]))
    taken = frozenset().union(*(places[slot] for slot in range(function.params) if function.takes[slot]))
    checker = _Checker(functions, structs, places, owned, _origins(function, items), lent | places.get(RESULT, frozenset()))
    states, work = {0: (lent | taken, frozenset(), frozenset())}, [0]
    while work:
        n = work.pop()
        try:
            leaving = checker.follow(function.blocks[n], states[n])
        except _Problem as error:
            return f'b{n}: {error}'
        for block in function.blocks[n].terminator.targets:
            known = states.get(block)
            if known and known[:2] != leaving[:2]:
                return f'b{block}: the paths into it disagree about who owns an array'
            merged = (*leaving[:2], leaving[2] | known[2] if known else leaving[2])
            if merged != known:
                states[block] = merged
                work.append(block)
    return None


def _origins(function, items):
    """For each reference, the root it was made from, the way to the part, and the place of the array it needs, if any."""
    found, more = {}, True
    # A reference is made from another one, which is defined before it.
    while more:
        more = False
        for item in items:
            if item.dst in found or not target(item.ty):
                continue
            if item.op in ('address', 'result'):
                root = item.imm if item.op == 'address' else RESULT
                found[item.dst] = root, (), (root, ()) if any_length(target(item.ty)) else None
            elif item.args and item.args[0] in found:
                root, way, array = found[item.args[0]]
                way = (*way, item.imm) if item.op == 'part' else way
                if item.op == 'part' and any_length(target(item.ty)):
                    array = root, way
                found[item.dst] = root, way, array
            else:
                continue
            more = True
    return found


class _Checker:
    def __init__(self, functions, structs, places, owned, origins, filled):
        self.functions, self.structs, self.places = functions, structs, places
        self.owned, self.origins, self.filled = owned, origins, filled

    def inside(self, register):
        """The places in what a reference refers to."""
        root, way, array = self.origins[register]
        return {array} if array else {place for place in self.places[root] if place[1][:len(way)] == way}

    def follow(self, block, state):
        """The state after a block: the places and registers that hold an array, and the registers that refer to a gone one."""
        self.full, self.held, self.gone = map(set, state)
        for item in block.instructions:
            self.use(item.args)
            self.step(item)
            if item.dst in self.owned:
                if item.dst in self.held:
                    raise _Problem(f'%{item.dst} is lost')
                self.held.add(item.dst)
            self.gone.discard(item.dst)
        self.use(block.terminator.args)
        if block.terminator.kind == 'return':
            left = [_name(place) for place in sorted(self.full - self.filled, key=str)]
            left += [f'%{register}' for register in sorted(self.held)]
            if left:
                raise _Problem(f'{", ".join(left)} is never freed')
            self.need(self.filled, 'return')
        return frozenset(self.full), frozenset(self.held), frozenset(self.gone)

    def use(self, args):
        for arg in args:
            if arg in self.gone:
                raise _Problem(f'%{arg} refers to an array that is gone')
            if arg in self.owned:
                if arg not in self.held:
                    raise _Problem(f'%{arg} was given away')
                self.held.remove(arg)

    def need(self, places, what):
        for place in sorted(places - self.full, key=str):
            raise _Problem(f'{what} of {_name(place)}, which is empty')

    def empty(self, places, what):
        """What was in these places belongs to someone else now, or is freed."""
        self.need(places, what)
        self.full -= places
        self.stale(places)

    def stale(self, places):
        self.gone.update(register for register, (_, _, array) in self.origins.items() if array in places)

    def put(self, places, what):
        for place in sorted(places & self.full, key=str):
            raise _Problem(f'{what} to {_name(place)}, which has an array')
        self.full |= places

    def read(self, register, what):
        """A structure is read only while it is whole."""
        if register in self.origins and not self.origins[register][2]:
            self.need(self.places[self.origins[register][0]], what)

    def step(self, item):
        op, args = item.op, item.args
        if op == 'address' and any_length(target(item.ty)):
            self.need(self.places[item.imm], op)
        elif op == 'part' and any_length(target(item.ty)):
            self.need({self.origins[item.dst][2]}, op)
        elif op in ('take', 'free'):
            self.empty(self.places[item.imm], op)
        elif op == 'store':
            self.put(self.places[item.imm], op)
        elif op == 'put':
            root, way, _ = self.origins[args[0]]
            self.put({(root, (*way, item.imm))}, op)
        elif op == 'get':
            root, way, _ = self.origins[args[0]]
            self.empty({(root, (*way, item.imm))}, op)
        elif op == 'empty':
            root, way, _ = self.origins[args[0]]
            way = (*way, item.imm)
            self.put({place for place in self.places[root] if place[1][:len(way)] == way}, op)
        elif op == 'standard':
            self.put(self.inside(args[0]), op)
        elif op == 'open_file':
            self.read(args[1], op)
            self.put(self.inside(args[0]), op)
        elif op == 'drop':
            self.empty(self.inside(args[0]), op)
        elif op == 'move':
            self.empty(self.inside(args[1]), op)
            self.put(self.inside(args[0]), op)
        elif op == 'call':
            self.call(item)
        elif op in ('copy', 'fill'):
            self.read(args[1], op)
        elif op in ('read', 'index', 'new', 'clone', 'foreign', 'read_file', 'write_file', 'is_open', 'problem'):
            for arg in args:
                self.read(arg, op)

    def call(self, item):
        callee = self.functions[item.imm]
        for arg in item.args[:callee.params]:
            self.read(arg, 'call')
        for arg, takes, lends, slot in zip(item.args, callee.takes, callee.lends, callee.slots):
            if owned_parts(slot.ty, self.structs) and arg in self.origins:
                if takes:
                    self.empty(self.inside(arg), 'call')
                elif lends and not any_length(slot.ty):
                    # The function can give each field another array.
                    self.stale(self.inside(arg))
        if in_place(callee.result):
            self.put(self.inside(item.args[-1]) if owned_parts(callee.result, self.structs) else set(), 'call')


def _name(place):
    root, way = place
    return ''.join([f'${root}' if root != RESULT else root, *(f'.{number}' for number in way)])
