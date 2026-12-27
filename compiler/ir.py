"""Typed intermediate representation: control flow graph, slots and registers.

A slot holds a named binding and may be stored many times. A register is
assigned once. Every instruction keeps the span of the source it came from.

Arrays live only in slots. A register holds a reference to one, for these:

address  of the array in a slot. A parameter holds only the reference it was given
result   of the place where the caller wants the result
item     reads an element, set writes one. Both check the index
put      writes the element at a constant index
fill     writes one value to every element
copy     writes all elements of the second array to the first

A call that gives an array takes the place for it as an extra last argument.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, List, Optional

from .source import Source, Span
from .arrays import split_array, split_reference

ARITHMETIC = ('add', 'sub', 'mul', 'div', 'rem')
ORDERED = ('lt', 'le', 'gt', 'ge')
EQUALITY = ('eq', 'ne')
# Effects of the instruction itself. A call traps if the stack is used up. What its callee does is not included.
EFFECTS = {'print': ('io',), 'neg': ('trap',), 'call': ('trap',), 'item': ('trap',), 'set': ('trap',),
           **{op: ('trap',) for op in ARITHMETIC}}


@dataclass
class Instruction:
    op: str
    ty: Optional[str]       # result type, None when there is no result
    dst: Optional[int]
    args: tuple
    imm: Any                # constant value, slot index, callee name or element index
    span: Span


@dataclass
class Terminator:
    kind: str               # jump, branch or return
    args: tuple
    targets: List[int]
    span: Span


@dataclass
class Block:
    instructions: List[Instruction] = field(default_factory=list)
    terminator: Optional[Terminator] = None


@dataclass
class Slot:
    name: str
    ty: str


@dataclass
class Function:
    name: str
    params: int             # the first slots hold the arguments
    result: Optional[str]
    slots: List[Slot]
    blocks: List[Block]
    span: Span


@dataclass
class Module:
    functions: List[Function]
    source: Source


class InvalidIR(Exception):
    """A compiler bug: some pass produced a malformed module."""


def validate(module):
    functions = {f.name: f for f in module.functions}
    if len(functions) != len(module.functions):
        raise InvalidIR('function defined twice')
    for function in module.functions:
        _Validator(function, functions).run()


class _Validator:
    def __init__(self, function, functions):
        self.function, self.functions = function, functions
        self.types = {}

    def fail(self, index, message):
        raise InvalidIR(f'{self.function.name} b{index}: {message}')

    def run(self):
        f = self.function
        if not f.blocks:
            raise InvalidIR(f'{f.name}: no blocks')
        for n, block in enumerate(f.blocks):
            for item in block.instructions:
                if (item.dst is None) != (item.ty is None):
                    self.fail(n, f'{item.op} result and type disagree')
                if item.dst is not None:
                    if item.dst in self.types:
                        self.fail(n, f'%{item.dst} defined twice')
                    self.types[item.dst] = item.ty
            if block.terminator is None:
                self.fail(n, 'missing terminator')
            for target in block.terminator.targets:
                if not 0 <= target < len(f.blocks):
                    self.fail(n, f'unknown block b{target}')
        available = self.available()
        for n, block in enumerate(f.blocks):
            defined = set(available[n])
            for item in block.instructions:
                self.uses(n, item.args, defined)
                self.instruction(n, item)
                if item.dst is not None:
                    defined.add(item.dst)
            self.uses(n, block.terminator.args, defined)
            self.terminator(n, block.terminator)

    def available(self):
        """Registers defined on every path into each block."""
        blocks = self.function.blocks
        made = [{i.dst for i in b.instructions if i.dst is not None} for b in blocks]
        entry = [None] * len(blocks)
        entry[0], work = set(), [0]
        while work:
            n = work.pop()
            leaving = entry[n] | made[n]
            for target in blocks[n].terminator.targets:
                merged = leaving if entry[target] is None else entry[target] & leaving
                if merged != entry[target]:
                    entry[target] = merged
                    work.append(target)
        for n, known in enumerate(entry):
            if known is None:
                self.fail(n, 'unreachable block')
        return entry

    def uses(self, n, args, defined):
        for arg in args:
            if arg not in defined:
                self.fail(n, f'undefined register %{arg}')

    def expect(self, n, what, found, wanted):
        if found != wanted:
            self.fail(n, f'{what} type is {found}, expected {wanted}')

    def slot(self, n, index):
        if not (isinstance(index, int) and 0 <= index < len(self.function.slots)):
            self.fail(n, f'unknown slot ${index}')
        return self.function.slots[index].ty

    def scalar_slot(self, n, item):
        ty = self.slot(n, item.imm)
        if split_array(ty):
            self.fail(n, f'{item.op} of a slot that holds {ty}')
        return ty

    def instruction(self, n, item):
        args, op = [self.types[a] for a in item.args], item.op
        if op == 'const':
            kind = {bool: 'bool', int: 'i64', str: 'str'}.get(type(item.imm))
            wanted, result = [], kind
        elif op == 'load':
            wanted, result = [], self.scalar_slot(n, item)
        elif op == 'store':
            wanted, result = [self.scalar_slot(n, item)], None
        elif op == 'address':
            ty = self.slot(n, item.imm)
            if not split_array(ty):
                self.fail(n, f'address of a slot that holds {ty}')
            wanted, result = [], '&' + ty
        elif op == 'result':
            if not split_array(self.function.result):
                self.fail(n, f'result place in a function that returns {self.function.result}')
            wanted, result = [], '&' + self.function.result
        elif op in ('item', 'set', 'put', 'fill', 'copy'):
            array = split_reference(args[0]) if args else None
            if not array:
                self.fail(n, f'{op} needs a reference to an array, found {args[0] if args else "nothing"}')
            length, element = array
            if op == 'put' and not 0 <= item.imm < length:
                self.fail(n, f'put at {item.imm} is outside an array of {length}')
            others = {'item': ['i64'], 'set': ['i64', element], 'copy': [args[0]]}
            wanted, result = [args[0]] + others.get(op, [element]), element if op == 'item' else None
        elif op in ARITHMETIC:
            wanted, result = ['i64', 'i64'], 'i64'
        elif op in ORDERED:
            wanted, result = ['i64', 'i64'], 'bool'
        elif op in EQUALITY:
            wanted, result = ['bool' if args[:1] == ['bool'] else 'i64'] * 2, 'bool'
        elif op == 'neg':
            wanted, result = ['i64'], 'i64'
        elif op == 'not':
            wanted, result = ['bool'], 'bool'
        elif op == 'print':
            wanted, result = args[:1] if args and not split_reference(args[0]) else ['value'], None
        elif op == 'call':
            callee = self.functions.get(item.imm)
            if callee is None:
                self.fail(n, f'unknown function {item.imm}')
            wanted, result = [_passed(s.ty) for s in callee.slots[:callee.params]], callee.result
            if split_array(result):
                wanted, result = wanted + [_passed(result)], None
        else:
            self.fail(n, f'unknown operation {op}')
        self.expect(n, f'{op} operand', args, wanted)
        self.expect(n, f'{op} result', item.ty, result)

    def terminator(self, n, item):
        args = [self.types[a] for a in item.args]
        result = self.function.result
        shape = {'jump': ([], 1), 'branch': (['bool'], 2),
                 'return': ([result] if result and not split_array(result) else [], 0)}
        if item.kind not in shape:
            self.fail(n, f'unknown terminator {item.kind}')
        wanted, targets = shape[item.kind]
        self.expect(n, f'{item.kind} operand', args, wanted)
        if len(item.targets) != targets:
            self.fail(n, f'{item.kind} needs {targets} targets')


def _passed(ty):
    """The type of the register that passes a value to a function."""
    return '&' + ty if split_array(ty) else ty


def to_text(module):
    lines = []

    def add(text, span, effects=()):
        where = '%d:%d' % module.source.position(span.start)
        suffix = ' effects: ' + ', '.join(effects) if effects else ''
        lines.append(f'    {text:<36} ; {where}{suffix}')

    def immediate(item):
        if item.op in ('load', 'store', 'address'):
            return f'${item.imm}'
        if item.op == 'const':
            return json.dumps(item.imm)
        return '' if item.imm is None else str(item.imm)

    for f in module.functions:
        params = ', '.join(f'${n} {s.name}: {s.ty}' for n, s in enumerate(f.slots[:f.params]))
        lines.append(f'fn {f.name}({params}) -> {f.result or "unit"} {{')
        for n, slot in enumerate(f.slots[f.params:], f.params):
            lines.append(f'  slot ${n} {slot.name}: {slot.ty}')
        for n, block in enumerate(f.blocks):
            lines.append(f'  b{n}:')
            for item in block.instructions:
                words = [item.op, immediate(item), ', '.join(f'%{a}' for a in item.args)]
                target = '' if item.dst is None else f'%{item.dst}: {item.ty} = '
                add(target + ' '.join(w for w in words if w), item.span, EFFECTS.get(item.op, ()))
            end = block.terminator
            words = [end.kind, ', '.join([f'%{a}' for a in end.args] + [f'b{t}' for t in end.targets])]
            add(' '.join(w for w in words if w), end.span)
        lines.append('}')
    return '\n'.join(lines)


def to_json(module):
    span = module.source.byte_span
    return {'schema': 'anvil-ir/0', 'functions': [{
        'name': f.name, 'params': f.params, 'result': f.result, 'span': span(f.span),
        'slots': [{'name': s.name, 'type': s.ty} for s in f.slots],
        'blocks': [{
            'instructions': [{
                'op': i.op, 'type': i.ty, 'dst': i.dst, 'args': list(i.args), 'imm': i.imm,
                'span': span(i.span), 'effects': list(EFFECTS.get(i.op, ()))} for i in b.instructions],
            'terminator': {'kind': b.terminator.kind, 'args': list(b.terminator.args),
                           'targets': b.terminator.targets, 'span': span(b.terminator.span)},
        } for b in f.blocks],
    } for f in module.functions]}
