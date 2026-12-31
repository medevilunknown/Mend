"""Typed intermediate representation: control flow graph, slots and registers.

A slot holds a named binding and may be stored many times. A register is
assigned once. Every instruction keeps the span of the source it came from.

Arrays and structures live only in slots. A register refers to one, or to a part of one:

address  of the value in a slot. A parameter holds only the reference it was given
result   of the place where the caller wants the result
index    of an element, after checking the index
part     of the element or field with a constant number
read     the number, bool or str that a register refers to, and write one
fill     writes one value to every element. An array or structure is given by reference
copy     writes the array or structure of the second reference to the first
view     adds the length to a reference to an array, for a parameter that takes any length
length   is what a view added
bytes    refers to the bytes of a str, which never change and are never freed

An array made with new has one owner: a register, or a slot of a type without a length. ownership.py checks that.
new      makes an array of so many elements with one value. An array or structure is given by reference
clone    makes a copy of the array of any length that a register refers to
store    gives an array to an empty slot, and take gives the array of a slot to a register
free     frees the array of a slot, or every array of the structure in it

A structure that owns arrays is never copied. A reference to it says where it is, also for a function that takes it.
put      gives an array to an empty field, given by its number
drop     frees every array in what a register refers to, which then is empty
get      gives the array in a field, given by its number, to a register. Then the field is empty
empty    puts an array without elements in every empty place of a field, given by its number. It needs no memory, and
         to free it does nothing. A File there is not open. Fields that the case of an enumeration does not have get these
move     moves the structure of the second reference to the first, which is empty. Then the second one is

A call that gives a structure or an array with a fixed length takes the place for it as an extra last argument.
narrow makes a u8 from an i64, after checking that it fits, and widen an i64 from a u8.
round makes the nearest f64 from an i64, and truncate an i64 from an f64, after checking that it fits.
fadd, fsub, fmul, fdiv, fneg and fsqrt work on f64 and never stop the program.
standard writes a file that is open from the start to an empty place: input, output or errors by its number, 0, 1 or 2
open_file opens the file with the name in an array of bytes, for reading (0) or for writing (1), and writes it to an empty
         place. If that fails, the file knows why
is_open says whether a file is open, and problem why it is not
read_file reads from a file into an array of bytes from an index on, and gives how many there were. 0 is the end
write_file writes the bytes of an array from an index up to another one, after what was printed
A File is owned like an array. For it, and for a structure with one, free and drop also close the file.
stop ends the program with a status, after what was printed. Nothing after it runs.
expect   traps if a bool is false. If that compares two values, they come after it, and imm is the comparison
foreign calls a C function. Nothing is known about what that does.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any, List, Optional

from . import ownership
from .source import Source, Span, in_library, package
from .layout import FILE, SCALARS, any_length, element_of, hexadecimal, in_place, is_composite, owned_by, owned_parts, split_array, target

# The name of a slot for a value that has none in the source.
UNNAMED = '[]'
ARITHMETIC = ('add', 'sub', 'mul', 'div', 'rem')
FRACTIONS = ('fadd', 'fsub', 'fmul', 'fdiv')
ORDERED = ('lt', 'le', 'gt', 'ge')
EQUALITY = ('eq', 'ne')
# Effects of the instruction itself. A call traps if the stack is used up. What its callee does is not included.
# Closing a file is not included either, because it depends on the type.
EFFECTS = {'print': ('io',), 'stop': ('io',), 'standard': ('io',), 'open_file': ('io',), 'read_file': ('io', 'trap'), 'write_file': ('io', 'trap'), 'neg': ('trap',), 'call': ('trap',), 'foreign': ('unknown',), 'index': ('trap',), 'narrow': ('trap',),
           'truncate': ('trap',), 'expect': ('trap',), 'new': ('trap',), 'clone': ('trap',),
           **{op: ('trap',) for op in ARITHMETIC}}


@dataclass
class Instruction:
    op: str
    ty: Optional[str]       # result type, None when there is no result
    dst: Optional[int]
    args: tuple
    imm: Any                # constant value, slot index, callee name or number of a part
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
    takes: List[bool]       # for each parameter, whether the function owns what it is given
    lends: List[bool]       # for each parameter, whether the function can change what it is given
    result: Optional[str]
    slots: List[Slot]
    blocks: List[Block]
    span: Span
    test: bool


@dataclass
class Struct:
    name: str
    fields: List[Slot]


@dataclass
class Extern:
    """A C function."""
    name: str
    header: str
    params: List[str]
    result: Optional[str]
    lends: List[bool]       # for each parameter, whether C can change it
    assumes: List[str]      # the effects that the program claims it does not have
    span: Span              # of the name


@dataclass
class Module:
    externs: List[Extern]
    structs: List[Struct]
    functions: List[Function]
    source: Source


def tests(module):
    """The names of the tests in the files of the program. Those of the library or a package run only if the first file is one of it."""
    def own(file):
        return not file.start or not (in_library(file.name) or package(file.name))
    return [f.name for f in module.functions if f.test and own(module.source.file(f.span.start))]


def used(module, starts=('main',)):
    """The module with only the functions that main can reach, for the C. Others are checked before that.

    A program for tests starts at each of them instead.
    """
    functions = {f.name: f for f in module.functions}
    reached, waiting = set(starts), list(starts)
    while waiting:
        called = {i.imm for b in functions[waiting.pop()].blocks for i in b.instructions if i.op == 'call'} - reached
        reached |= called
        waiting += called
    return replace(module, functions=[f for f in module.functions if f.name in reached])


class InvalidIR(Exception):
    """A compiler bug: some pass produced a malformed module."""


def validate(module):
    functions = {f.name: f for f in module.functions}
    externs = {e.name: e for e in module.externs}
    if len({**functions, **externs}) != len(module.functions) + len(module.externs):
        raise InvalidIR('function defined twice')
    structs = {s.name: s.fields for s in module.structs}
    owning = owned_by({name: [field.ty for field in fields] for name, fields in structs.items()})
    for function in module.functions:
        _Validator(function, functions, externs, structs, owning).run()
        problem = ownership.problem(function, functions, owning)
        if problem:
            raise InvalidIR(f'{function.name} {problem}')


class _Validator:
    def __init__(self, function, functions, externs, structs, owning):
        self.function, self.functions, self.externs, self.structs = function, functions, externs, structs
        self.owning = owning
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
        if len(f.takes) != f.params or any(taken and not owned_parts(s.ty, self.owning) for taken, s in zip(f.takes, f.slots)):
            raise InvalidIR(f'{f.name}: takes something that owns no array')
        if len(f.lends) != f.params or any(lent and not is_composite(s.ty) for lent, s in zip(f.lends, f.slots)):
            raise InvalidIR(f'{f.name}: lends something without parts')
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
        if is_composite(ty):
            self.fail(n, f'{item.op} of a slot that holds {ty}')
        return ty

    def owner(self, n, item):
        ty = self.slot(n, item.imm)
        if not ownership.owns(self.function, item.imm, self.owning) or item.op != 'free' and not any_length(ty):
            self.fail(n, f'{item.op} of ${item.imm}, which owns nothing')
        return ty

    def referred(self, n, op, args):
        """The type that the first argument refers to."""
        if not args or not target(args[0]):
            self.fail(n, f'{op} needs a reference, found {args[0] if args else "nothing"}')
        return target(args[0])

    def part(self, n, ty, number):
        """The type of the element or field with a constant number."""
        length, element = split_array(ty) or (len(self.structs.get(ty, ())), None)
        if not 0 <= number < length:
            self.fail(n, f'part {number} is outside {ty}')
        return element or self.structs[ty][number].ty

    def instruction(self, n, item):
        args, op = [self.types[a] for a in item.args], item.op
        if op == 'const':
            kind = {bool: 'bool', int: 'i64', float: 'f64', str: 'str'}.get(type(item.imm))
            wanted, result = [], kind
        elif op == 'load':
            wanted, result = [], self.scalar_slot(n, item)
        elif op == 'store':
            owner = any_length(self.slot(n, item.imm))
            wanted, result = [self.owner(n, item) if owner else self.scalar_slot(n, item)], None
        elif op == 'take':
            wanted, result = [], self.owner(n, item)
        elif op == 'free':
            self.owner(n, item)
            wanted, result = [], None
        elif op == 'put':
            base = self.referred(n, op, args)
            ty = self.part(n, base, item.imm)
            if not any_length(ty):
                self.fail(n, f'put of {ty}')
            wanted, result = [args[0], ty], None
        elif op == 'get':
            result = self.part(n, self.referred(n, op, args), item.imm)
            if not any_length(result):
                self.fail(n, f'get of {result}')
            wanted = args[:1]
        elif op == 'empty':
            ty = self.part(n, self.referred(n, op, args), item.imm)
            if not owned_parts(ty, self.owning):
                self.fail(n, f'empty of {ty}')
            wanted, result = args[:1], None
        elif op == 'drop':
            if not owned_parts(self.referred(n, op, args), self.owning):
                self.fail(n, f'drop of {target(args[0])}')
            wanted, result = args[:1], None
        elif op == 'new':
            if not any_length(item.ty):
                self.fail(n, f'new of {item.ty}')
            wanted, result = ['i64', passed(any_length(item.ty))], item.ty
        elif op == 'clone':
            if not any_length(self.referred(n, op, args)):
                self.fail(n, f'clone of {args[0]}')
            wanted, result = args[:1], target(args[0])
        elif op == 'address':
            ty = self.slot(n, item.imm)
            if not is_composite(ty):
                self.fail(n, f'address of a slot that holds {ty}')
            wanted, result = [], '&' + ty
        elif op == 'result':
            if not in_place(self.function.result):
                self.fail(n, f'result place in a function that returns {self.function.result}')
            wanted, result = [], '&' + self.function.result
        elif op in ('index', 'fill', 'view'):
            ty = self.referred(n, op, args)
            element = element_of(ty) if op == 'index' else (split_array(ty) or (0, None))[1]
            if not element:
                self.fail(n, f'{op} needs a reference to an array, found {args[0]}')
            wanted, result = {'index': ([args[0], 'i64'], '&' + element), 'fill': ([args[0], passed(element)], None),
                              'view': (args[:1], f'&[{element}]')}[op]
        elif op == 'length':
            if not any_length(self.referred(n, op, args)):
                self.fail(n, f'length of {args[0]}')
            wanted, result = args[:1], 'i64'
        elif op == 'bytes':
            wanted, result = ['str'], '&[u8]'
        elif op == 'part':
            wanted, result = args[:1], '&' + self.part(n, self.referred(n, op, args), item.imm)
        elif op in ('read', 'write'):
            ty = self.referred(n, op, args)
            if ty not in SCALARS:
                self.fail(n, f'{op} of {ty}')
            wanted, result = ([args[0]], ty) if op == 'read' else ([args[0], ty], None)
        elif op in ('copy', 'move'):
            ty = self.referred(n, op, args)
            if not in_place(ty) or (op == 'move') != bool(owned_parts(ty, self.owning)):
                self.fail(n, f'{op} of {target(args[0])}')
            wanted, result = [args[0]] * 2, None
        elif op in ARITHMETIC:
            wanted, result = ['i64', 'i64'], 'i64'
        elif op in FRACTIONS:
            wanted, result = ['f64', 'f64'], 'f64'
        elif op in ORDERED or op in EQUALITY:
            other = args[:1] in (['u8'], ['f64']) or op in EQUALITY and args[:1] == ['bool']
            wanted, result = [args[0] if other else 'i64'] * 2, 'bool'
        elif op == 'narrow':
            wanted, result = ['i64'], 'u8'
        elif op == 'widen':
            wanted, result = ['u8'], 'i64'
        elif op == 'round':
            wanted, result = ['i64'], 'f64'
        elif op == 'truncate':
            wanted, result = ['f64'], 'i64'
        elif op in ('fneg', 'fsqrt'):
            wanted, result = ['f64'], 'f64'
        elif op == 'neg':
            wanted, result = ['i64'], 'i64'
        elif op == 'not':
            wanted, result = ['bool'], 'bool'
        elif op == 'standard':
            if item.imm not in (0, 1, 2):
                self.fail(n, f'standard file {item.imm}')
            wanted, result = ['&' + FILE], None
        elif op == 'open_file':
            if item.imm not in (0, 1):
                self.fail(n, f'open_file {item.imm}')
            wanted, result = ['&' + FILE, '&[u8]'], None
        elif op in ('is_open', 'problem'):
            wanted, result = ['&' + FILE], 'bool' if op == 'is_open' else 'str'
        elif op == 'read_file':
            wanted, result = ['&' + FILE, '&[u8]', 'i64'], 'i64'
        elif op == 'write_file':
            wanted, result = ['&' + FILE, '&[u8]', 'i64', 'i64'], None
        elif op == 'stop':
            wanted, result = ['u8'], None
        elif op == 'expect':
            wanted, result = ['bool'], None
            if item.imm is not None:
                if item.imm not in ORDERED + EQUALITY or args[1:2] not in (['i64'], ['u8'], ['f64'], ['bool']):
                    self.fail(n, f'expect {item.imm} of {args[1:]}')
                wanted += [args[1]] * 2
        elif op == 'print':
            wanted, result = args[:1] if args and not target(args[0]) and not is_composite(args[0]) else ['value'], None
        elif op == 'call':
            callee = self.functions.get(item.imm)
            if callee is None:
                self.fail(n, f'unknown function {item.imm}')
            wanted = [s.ty if taken and any_length(s.ty) else passed(s.ty) for s, taken in zip(callee.slots, callee.takes)]
            result = callee.result
            if in_place(result):
                wanted, result = wanted + [passed(result)], None
        elif op == 'foreign':
            if item.imm not in self.externs:
                self.fail(n, f'unknown C function {item.imm}')
            wanted, result = self.externs[item.imm].params, self.externs[item.imm].result
        else:
            self.fail(n, f'unknown operation {op}')
        self.expect(n, f'{op} operand', args, wanted)
        self.expect(n, f'{op} result', item.ty, result)

    def terminator(self, n, item):
        args = [self.types[a] for a in item.args]
        result = self.function.result
        shape = {'jump': ([], 1), 'branch': (['bool'], 2),
                 'return': ([result] if result and not in_place(result) else [], 0)}
        if item.kind not in shape:
            self.fail(n, f'unknown terminator {item.kind}')
        wanted, targets = shape[item.kind]
        self.expect(n, f'{item.kind} operand', args, wanted)
        if len(item.targets) != targets:
            self.fail(n, f'{item.kind} needs {targets} targets')


def passed(ty):
    """The type of the register that passes a value to a function."""
    return '&' + ty if is_composite(ty) else ty


def to_text(module):
    lines = []

    def add(text, span, effects=()):
        where = module.source.at(span.start)
        suffix = ' effects: ' + ', '.join(effects) if effects else ''
        lines.append(f'    {text:<36} ; {where}{suffix}')

    def immediate(item):
        if item.op in ('load', 'store', 'address', 'take', 'free'):
            return f'${item.imm}'
        if item.op == 'const':
            return hexadecimal(item.imm) if isinstance(item.imm, float) else json.dumps(item.imm)
        return '' if item.imm is None else str(item.imm)

    for e in module.externs:
        claims = ' assumes ' + ', '.join(f'no {effect}' for effect in e.assumes) if e.assumes else ''
        params = ', '.join('mut ' * lent + ty for ty, lent in zip(e.params, e.lends))
        lines.append(f'extern "{e.header}" fn {e.name}({params}) -> {e.result or "unit"}{claims}')
    for s in module.structs:
        lines.append(f'struct {s.name} {{ ' + ', '.join(f'{f.name}: {f.ty}' for f in s.fields) + ' }')
    for f in module.functions:
        params = ', '.join('move ' * taken + 'mut ' * lent + f'${n} {s.name}: {s.ty}' for n, (s, taken, lent) in enumerate(zip(f.slots, f.takes, f.lends)))
        lines.append('test ' * f.test + f'fn {f.name}({params}) -> {f.result or "unit"} {{')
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
    def named(slots):
        return [{'name': s.name, 'type': s.ty} for s in slots]

    return {'schema': 'anvil-ir/0', **module.source.parts(), 'externs': [
                {'name': e.name, 'header': e.header, 'params': e.params, 'result': e.result,
                 'lends': e.lends, 'assumes': e.assumes, 'span': span(e.span)}
                for e in module.externs],
            'structs': [{'name': s.name, 'fields': named(s.fields)} for s in module.structs],
            'functions': [{
        'name': f.name, 'test': f.test, 'params': f.params, 'takes': f.takes, 'lends': f.lends, 'result': f.result, 'span': span(f.span),
        'slots': named(f.slots),
        'blocks': [{
            'instructions': [{
                'op': i.op, 'type': i.ty, 'dst': i.dst, 'args': list(i.args),
                'imm': hexadecimal(i.imm) if isinstance(i.imm, float) else i.imm,
                'span': span(i.span), 'effects': list(EFFECTS.get(i.op, ()))} for i in b.instructions],
            'terminator': {'kind': b.terminator.kind, 'args': list(b.terminator.args),
                           'targets': b.terminator.targets, 'span': span(b.terminator.span)},
        } for b in f.blocks],
    } for f in module.functions]}
