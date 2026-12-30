"""What each function can do, itself or through the functions it calls.

A claim covers all code the function can reach, whatever its conditions
evaluate to. A missing effect is a promise: no run of the function has it.

io          prints, reads, writes, gets or closes a file, or stops the program with a status
arithmetic  uses an operator that is checked and may trap
recursion   can reach a function that leads back to itself, so the depth of
            its calls has no limit known here
copy        copies an array or a structure that exists already, also with new. Making a
            value, passing it to a function, giving it away and reading a part are not copies
alloc       makes an array with new, also if it has no elements. Nothing else asks the
            system for memory: print has a fixed buffer, and the stack is not counted
free        frees an array, because the variable or field that owns it ends or gets another one

unknown     calls C, which can do anything, and the program does not claim that it
            has none of the effects above. This cannot be denied

A contract that no C function can break is verified. If C functions are
reachable, it rests on what the program claims about them with @assume. With a
claim from each of them it is trusted, and otherwise the answer is unknown.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import ir
from .layout import ENUM, FILE, measure, measure_all, owned_types, target
from .modules import OPENING, STANDARD, names, plain, reader
from .source import Diagnostic

EFFECTS = ('io', 'arithmetic', 'recursion', 'copy', 'alloc', 'free')
UNKNOWN = 'unknown'
SYSTEM = {'read_file': 'read', 'write_file': 'write'}
SIGNS = {'neg': '-', 'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'rem': '%'}


@dataclass(eq=False)
class Step:
    """One instruction on the way to an effect. The last one causes it."""
    function: str
    item: ir.Instruction
    next: Optional['Step'] = None
    copies: bool = False
    bytes: Optional[int] = None     # the size of a copy, unless it is known only while the program runs
    rebuilt: bool = False           # a copy only because the new value uses the one it replaces
    ends: Optional[str] = None      # what owned the freed arrays or closed files, such as text or text.bytes, or ir.UNNAMED
    closes: bool = False            # what ends is a file, or has one


def path(step):
    while step:
        yield step
        step = step.next


def summarize(module):
    """For each function, its effects in the order of EFFECTS and then UNKNOWN, each with the first step of a shortest path."""
    graph = _Calls(module)
    circle = _circles(graph.calls, graph.callers)
    sizes = measure_all({s.name: [field.ty for field in s.fields] for s in module.structs})
    copies = {at: copy for f in module.functions for at, copy in _copies(f, sizes).items()}
    ends = {at: (False, None, False, name, files) for f in module.functions for at, (name, files) in _ends(f, module.structs).items()}
    frees = {at: details[:4] for at, details in ends.items() if False in details[4]}
    closes = {at: (*details[:4], True) for at, details in ends.items() if True in details[4]}
    details = {'copy': copies, 'free': frees, 'io': closes}
    open_ended = {e.name for e in module.externs if set(EFFECTS) - set(e.assumes)}
    causes = {
        'io': lambda name, item: item.op in ('print', 'stop', 'standard', 'open_file', *SYSTEM) or id(item) in closes,
        'arithmetic': lambda name, item: item.op in SIGNS,
        'recursion': lambda name, item: item.op == 'call' and circle[name] == circle[item.imm],
        'copy': lambda name, item: id(item) in copies,
        'alloc': lambda name, item: item.op in ('new', 'clone'),
        'free': lambda name, item: id(item) in frees,
        UNKNOWN: lambda name, item: item.op == 'foreign' and item.imm in open_ended,
    }
    found = {f.name: {} for f in module.functions}
    for effect, cause in causes.items():
        for name, step in graph.nearest(cause, details.get(effect, {})).items():
            found[name][effect] = step
    return found


def unclaimed(module):
    """For each effect, the functions that reach a C function without a claim about it, with a shortest path there."""
    graph, silent = _Calls(module), {effect: {e.name for e in module.externs if effect not in e.assumes} for effect in EFFECTS}
    return {effect: graph.nearest(lambda _, item: item.op == 'foreign' and item.imm in names) if names else {}
            for effect, names in silent.items()}


def foreign(module):
    """For each function, the C functions that it can reach, in the order of the source."""
    graph, found = _Calls(module), {f.name: [] for f in module.functions}
    for extern in module.externs:
        for name in graph.nearest(lambda _, item: item.op == 'foreign' and item.imm == extern.name):
            found[name].append(extern)
    return found


class _Calls:
    """Which functions call which."""
    def __init__(self, module):
        self.items = {f.name: [i for b in f.blocks for i in b.instructions] for f in module.functions}
        self.calls = {name: [i for i in items if i.op == 'call'] for name, items in self.items.items()}
        self.callers = {name: [] for name in self.calls}
        for name, calls in self.calls.items():
            for item in calls:
                self.callers[item.imm].append(name)

    def nearest(self, cause, details={}):
        """The functions that can reach an instruction with this cause, each with the first step of a shortest path."""
        found, nearest = {}, {}
        for name, items in self.items.items():
            item = next((i for i in items if cause(name, i)), None)
            if item:
                nearest[name] = Step(name, item, None, *details.get(id(item), ()))
        # Extend to the callers, one call further each time, so the first path found is a shortest one.
        while nearest:
            found.update(nearest)
            further = {}
            for name in (caller for callee in nearest for caller in self.callers[callee]):
                if name not in found and name not in further:
                    item = next(i for i in self.calls[name] if i.imm in nearest)
                    further[name] = Step(name, item, nearest[item.imm])
            nearest = further
        return found


def _copies(function, sizes):
    """The instructions that copy a value, by id, each with what a Step says about it."""
    types, unnamed, viewed, found = {}, set(), {}, {}
    for item in (i for b in function.blocks for i in b.instructions):
        if item.dst is not None:
            types[item.dst] = item.ty
            if item.op == 'address' and function.slots[item.imm].name == ir.UNNAMED:
                unnamed.add(item.dst)
            if item.op == 'view':
                viewed[item.dst] = item.args[0]
        # Filling an array with a new value makes the elements. With an old one it copies.
        if item.op == 'copy' or item.op == 'fill' and target(types[item.args[1]]) and item.args[1] not in unnamed:
            found[id(item)] = True, measure(target(types[item.args[0]]), sizes)[0], item.args[1] in unnamed
        elif item.op == 'new' and target(types[item.args[1]]) and item.args[1] not in unnamed:
            found[id(item)] = True, None
        elif item.op == 'clone' and viewed.get(item.args[0]) not in unnamed:
            fixed = viewed.get(item.args[0])
            found[id(item)] = True, None if fixed is None else measure(target(types[fixed]), sizes)[0]
    return found


def _ends(function, structs):
    """The instructions that free or close something, by id.

    Each has the name of what owned it, such as text.bytes, and for every part whether it is a file.
    """
    fields, names, found = {s.name: s.fields for s in structs}, {}, {}
    inside = {name: [field.ty for field in parts] for name, parts in fields.items()}

    def files(ty):
        return {part == FILE for part in owned_types(ty, inside)}

    types = {i.dst: i.ty for b in function.blocks for i in b.instructions if i.dst is not None}
    for item in (i for b in function.blocks for i in b.instructions):
        if item.op == 'address':
            names[item.dst] = function.slots[item.imm].name
        elif item.op == 'part' and target(types[item.args[0]]) in fields and item.args[0] in names:
            names[item.dst] = f'{names[item.args[0]]}.{fields[target(types[item.args[0]])][item.imm].name}'
        elif item.op == 'free':
            found[id(item)] = function.slots[item.imm].name, files(function.slots[item.imm].ty)
        elif item.op == 'drop':
            found[id(item)] = names[item.args[0]], files(target(types[item.args[0]]))
    return found


def enforce(program, module):
    """Raise a Diagnostic with every broken contract of a program and its IR."""
    if any(function.deny for function in program.functions):
        errors = _broken(program, summarize(module), unclaimed(module))
        if errors:
            errors[0].others = errors[1:]
            raise errors[0]


def _broken(program, found, silent):
    show = reader(program.source, names(program))
    denied, errors = {f.name: {effect.name for effect in f.deny} for f in program.functions}, []
    for function in program.functions:
        for effect in function.deny:
            first = found[function.name].get(effect.name)
            code, message = 'E0400', f'{function.name} denies {effect.name} but can reach it'
            if not first and function.name in silent[effect.name]:
                first = silent[effect.name][function.name]
                *_, last = path(first)
                code = 'E0401'
                message = f'{function.name} denies {effect.name}, but {last.item.imm} has no @assume(no {effect.name})'
            # A function on the way that denies it too has its own error, and this one follows from it.
            if first and not any(effect.name in denied[step.function] for step in path(first.next)):
                errors.append(Diagnostic(program.source, code, effect.span, show(message),
                                         [(step.item.span, show(_reason(step))) for step in path(first)]))
    return errors


def _reason(step):
    item = step.item
    if item.op == 'print':
        return f'{step.function} prints'
    if item.op == 'stop':
        return f'{step.function} stops the program'
    if item.op == 'standard':
        return f'{step.function} gets standard ' + ('input', 'output', 'error')[item.imm]
    if item.op == 'open_file':
        return f'{step.function} ' + ('opens a file', 'creates a file')[item.imm]
    if item.op in SYSTEM:
        return f'{step.function} ' + {'read_file': 'reads a file', 'write_file': 'writes to a file'}[item.op]
    if step.copies and step.bytes is None:
        return f'{step.function} copies into an array of any length'
    if step.copies:
        why = ', because the new value uses the old one' if step.rebuilt else ''
        return f'{step.function} copies {step.bytes} bytes{why}'
    if step.closes:
        return f'{step.function} closes ' + ('a file without a name' if step.ends == ir.UNNAMED else step.ends)
    if step.ends:
        return f'{step.function} frees ' + ('an array without a name' if step.ends == ir.UNNAMED else step.ends)
    if item.op in ('new', 'clone'):
        return f'{step.function} makes a new array'
    if item.op == 'foreign':
        return f'{step.function} calls {item.imm}, a C function'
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
        given = {'standard': STANDARD, 'open_file': OPENING}
        what = item.imm if item.op in ('call', 'foreign') else plain(given[item.op][item.imm]) if item.op in given else SYSTEM.get(item.op) or SIGNS.get(item.op, item.op)
        if step.copies:
            what = 'copy of any length' if step.bytes is None else f'copy of {step.bytes} bytes'
        elif step.ends:
            what = ('close' if step.closes else 'free') + ('' if step.ends == ir.UNNAMED else f' of {step.ends}')
        elif item.op == 'clone':
            what = 'new'
        text = f'{what} at {module.source.at(item.span.start)}'
        return text if item.op != 'call' or step.next else f'{text}, which leads back to {step.function}'

    show = reader(module.source, [item.name for item in module.externs + module.structs + module.functions])
    lines, reached = [], foreign(module)
    for name, effects in summarize(module).items():
        lines.append(name)
        lines += [f'  {effect:<11} {", ".join(map(describe, path(step)))}' for effect, step in effects.items()]
        trusted = [e for e in reached[name] if e.assumes]
        lines += [f'  {"trusted":<11} {e.name}: {", ".join(f"no {effect}" for effect in e.assumes)}' for e in trusted]
        if not effects and not trusted:
            lines.append('  none')
    return show('\n'.join(lines))


def public_text(program, module):
    """One line for each public function of the first file. Without positions, it changes only when an effect does."""
    summary, reached, lines = summarize(module), foreign(module), []
    for name in (f.name for f in program.functions if f.public and f.name == plain(f.name)):
        trusted = [f'trusts {plain(e.name)}: ' + ', '.join(f'no {effect}' for effect in e.assumes) for e in reached[name] if e.assumes]
        lines.append(f'{name}: ' + (', '.join([*summary[name], *trusted]) or 'none'))
    return '\n'.join(lines)


def _claims(externs):
    return [{'name': e.name, 'assumes': e.assumes} for e in externs]


def to_json(module):
    reached = foreign(module)
    return {'schema': 'anvil-effects/0', **module.source.parts(), 'functions': [{'name': name, 'effects': [{
        'effect': effect,
        'path': [{'function': step.function, 'op': step.item.op,
                  'callee': step.item.imm if step.item.op in ('call', 'foreign') else None,
                  'bytes': step.bytes, 'span': module.source.byte_span(step.item.span)} for step in path(first)],
    } for effect, first in effects.items()], 'foreign': _claims(reached[name])} for name, effects in summarize(module).items()]}


def to_graph(program, module):
    """The functions of a program for tools that draw it: calls, effects and contracts, broken ones included."""
    place = module.source.place

    def calls(function):
        sites = {}
        for item in (i for b in function.blocks for i in b.instructions if i.op == 'call'):
            sites.setdefault(item.imm, []).append(place(item.span))
        return [{'callee': callee, 'sites': places} for callee, places in sites.items()]

    def result(name, effect):
        if effect in found[name]:
            return 'violated'
        if name in silent[effect]:
            return 'unknown'
        return 'trusted' if reached[name] else 'verified'

    def contract(name, effect):
        answer = result(name, effect.name)
        return {'effect': effect.name, 'kept': answer in ('verified', 'trusted'), 'result': answer, **place(effect.span)}

    show = reader(module.source, names(program))
    found, silent, reached = summarize(module), unclaimed(module), foreign(module)
    return {'schema': 'anvil-graph/0', 'file': module.source.name, 'functions': [{
        'name': tree.name, **place(tree.name_span), 'body': place(tree.span)['span'],
        'params': [{'name': param.name, 'type': param.type.ty.replace(ENUM, '')} for param in tree.params],
        'result': tree.result and tree.result.ty.replace(ENUM, ''),
        'denies': [contract(tree.name, effect) for effect in tree.deny],
        'effects': [{'effect': effect, 'path': [
            {'function': step.function, 'reason': show(_reason(step)), 'bytes': step.bytes, **place(step.item.span)}
            for step in path(first)]} for effect, first in found[tree.name].items()],
        'calls': calls(function), 'foreign': _claims(reached[tree.name]),
    } for tree, function in zip(program.functions, module.functions)],
        'errors': [error.to_json()['errors'][0] for error in _broken(program, found, silent)]}
