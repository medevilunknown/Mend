"""Check on the IR that every array made with new is freed exactly once and never used afterwards.

Lowering decides where each array is freed. This does not trust it: it follows every path through the control flow
graph and knows nothing about scopes, branches or loops. A mistake it finds is a compiler bug, never one in the source.

At each point it knows which slots hold an array, which registers do, and which registers refer into an array that is
gone. Where paths meet, they must agree about the first two.
"""
from __future__ import annotations

from .layout import any_length


def owns(function, slot):
    """Whether a slot is for an array that it owns."""
    return any_length(function.slots[slot].ty) is not None and (slot >= function.params or function.takes[slot])


class _Problem(Exception):
    pass


def problem(function):
    """What is wrong with how a function owns arrays, or None. The types have been checked."""
    owners = {slot for slot in range(len(function.slots)) if owns(function, slot)}
    items = [item for block in function.blocks for item in block.instructions]
    owned = {item.dst for item in items if any_length(item.ty)}
    if not owners and not owned:
        return None
    # The slot that each register refers into. A reference is made from another one, which is defined before it.
    inside, more = {}, True
    while more:
        more = False
        for item in items:
            if item.dst in inside or not item.ty or item.ty[0] != '&':
                continue
            slot = item.imm if item.op == 'address' else inside.get(item.args[0]) if item.args else None
            if slot in owners:
                inside[item.dst], more = slot, True
    start = frozenset(slot for slot in owners if slot < function.params), frozenset(), frozenset()
    states, work = {0: start}, [0]
    while work:
        n = work.pop()
        try:
            leaving = _follow(function.blocks[n], states[n], owners, owned, inside)
        except _Problem as error:
            return f'b{n}: {error}'
        for target in function.blocks[n].terminator.targets:
            known = states.get(target)
            if known and known[:2] != leaving[:2]:
                return f'b{target}: the paths into it disagree about who owns an array'
            merged = (*leaving[:2], leaving[2] | known[2] if known else leaving[2])
            if merged != known:
                states[target] = merged
                work.append(target)
    return None


def _follow(block, state, owners, owned, inside):
    """The state after a block: the slots and registers that hold an array, and the registers that refer to a gone one."""
    full, held, gone = map(set, state)

    def use(args):
        for arg in args:
            if arg in gone:
                raise _Problem(f'%{arg} refers to an array that is gone')
            if arg in owned:
                if arg not in held:
                    raise _Problem(f'%{arg} was given away')
                held.remove(arg)

    for item in block.instructions:
        use(item.args)
        if item.imm in owners and item.op in ('address', 'take', 'free'):
            if item.imm not in full:
                raise _Problem(f'{item.op} of ${item.imm}, which is empty')
            if item.op != 'address':
                full.remove(item.imm)
                gone.update(register for register, slot in inside.items() if slot == item.imm)
        elif item.imm in owners and item.op == 'store':
            if item.imm in full:
                raise _Problem(f'store to ${item.imm}, which has an array')
            full.add(item.imm)
        if item.dst in owned:
            if item.dst in held:
                raise _Problem(f'%{item.dst} is lost')
            held.add(item.dst)
        gone.discard(item.dst)
    use(block.terminator.args)
    if block.terminator.kind == 'return' and (full or held):
        left = [f'${slot}' for slot in sorted(full)] + [f'%{register}' for register in sorted(held)]
        raise _Problem(f'{", ".join(left)} is never freed')
    return frozenset(full), frozenset(held), frozenset(gone)
