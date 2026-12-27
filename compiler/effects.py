"""What each function can do, itself or through the functions it calls.

A claim covers all code the function can reach, whatever its conditions
evaluate to. A missing effect is a promise: no run of the function has it.

io          prints
arithmetic  uses an operator that is checked and may trap
recursion   can reach a function that leads back to itself, so the depth of
            its calls has no limit known here
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import ir
from .source import Diagnostic

EFFECTS = ('io', 'arithmetic', 'recursion')
SIGNS = {'neg': '-', 'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'rem': '%'}


@dataclass(eq=False)
class Step:
    """One instruction on the way to an effect. The last one causes it."""
    function: str
    item: ir.Instruction
    next: Optional['Step'] = None


def path(step):
    while step:
        yield step
        step = step.next


def summarize(module):
    """For each function, its effects in the order of EFFECTS, each with the first step of a shortest path."""
    calls = {f.name: [i for b in f.blocks for i in b.instructions if i.op == 'call'] for f in module.functions}
    callers = {name: [] for name in calls}
    for name, items in calls.items():
        for item in items:
            callers[item.imm].append(name)
    circle = _circles(calls, callers)
    causes = {
        'io': lambda name, item: item.op == 'print',
        'arithmetic': lambda name, item: item.op in SIGNS,
        'recursion': lambda name, item: item.op == 'call' and circle[name] == circle[item.imm],
    }
    found = {name: {} for name in calls}
    for effect in EFFECTS:
        nearest = {}
        for f in module.functions:
            item = next((i for b in f.blocks for i in b.instructions if causes[effect](f.name, i)), None)
            if item:
                nearest[f.name] = Step(f.name, item)
        # Extend to the callers, one call further each time, so the first path found is a shortest one.
        while nearest:
            for name, step in nearest.items():
                found[name][effect] = step
            further = {}
            for name in (caller for callee in nearest for caller in callers[callee]):
                if effect not in found[name] and name not in further:
                    item = next(i for i in calls[name] if i.imm in nearest)
                    further[name] = Step(name, item, nearest[item.imm])
            nearest = further
    return found


def enforce(program, module):
    """Raise a Diagnostic with every broken contract of a program and its IR."""
    denied = {f.name: {effect.name for effect in f.deny} for f in program.functions}
    if not any(denied.values()):
        return
    found, errors = summarize(module), []
    for function in program.functions:
        for effect in function.deny:
            first = found[function.name].get(effect.name)
            # A function on the way that denies it too has its own error, and this one follows from it.
            if first and not any(effect.name in denied[step.function] for step in path(first.next)):
                errors.append(Diagnostic(program.source, 'E0400', effect.span,
                                         f'{function.name} denies {effect.name} but can reach it',
                                         [(step.item.span, _reason(step)) for step in path(first)]))
    if errors:
        errors[0].others = errors[1:]
        raise errors[0]


def _reason(step):
    item = step.item
    if item.op == 'print':
        return f'{step.function} prints'
    if item.op != 'call':
        return f'{step.function} uses {SIGNS[item.op]}, which may trap'
    return f'{step.function} calls {item.imm}' + ('' if step.next else f', which leads back to {step.function}')


def _circles(calls, callers):
    """Label the functions so that two have the same label if each can reach the other (Kosaraju)."""
    order, seen = [], set()
    for root in calls:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(calls[root]))]
        while stack:
            name, rest = stack[-1]
            item = next(rest, None)
            if item is None:
                order.append(name)
                stack.pop()
            elif item.imm not in seen:
                seen.add(item.imm)
                stack.append((item.imm, iter(calls[item.imm])))
    circle = {}
    for root in reversed(order):
        work = [root]
        while work:
            name = work.pop()
            if name not in circle:
                circle[name] = root
                work += callers[name]
    return circle


def to_text(module):
    def describe(step):
        item = step.item
        text = '%s at %d:%d' % (item.imm if item.op == 'call' else SIGNS.get(item.op, item.op),
                                *module.source.position(item.span.start))
        return text if item.op != 'call' or step.next else f'{text}, which leads back to {step.function}'

    lines = []
    for name, effects in summarize(module).items():
        lines.append(name)
        lines += [f'  {effect:<11} {", ".join(map(describe, path(step)))}' for effect, step in effects.items()]
        if not effects:
            lines.append('  none')
    return '\n'.join(lines)


def to_json(module):
    return {'schema': 'anvil-effects/0', 'functions': [{'name': name, 'effects': [{
        'effect': effect,
        'path': [{'function': step.function, 'op': step.item.op,
                  'callee': step.item.imm if step.item.op == 'call' else None,
                  'span': module.source.byte_span(step.item.span)} for step in path(first)],
    } for effect, first in effects.items()]} for name, effects in summarize(module).items()]}
