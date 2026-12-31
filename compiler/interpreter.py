"""Reference interpreter over the checked tree.

It shares the frontend with the native path but none of the lowering or C
emission, so differential tests can compare the two.
"""
from __future__ import annotations

import errno
import functools
import math
import os
import stat
import sys
import threading

from . import syntax as ast
from .modules import EXPECT, IS_OPEN, OPENING, PROBLEM, READ, STANDARD, STOP, WRITE, plain
from .layout import CONVERSIONS, FILE, IS_FOLDER, LONGEST_PATH, MOST_READ, NO_NAME, PROBLEMS, REASONS, SQUARE_ROOT, UNKNOWN_PROBLEM, any_length, is_composite, is_enum, owned_by

MAX_CALLS = 1000
COMPARISONS = ('==', '!=', '<', '<=', '>', '>=')
MAX_LENGTH = 2 ** 27
# Where a value of an enumeration with fields has the number of its case. No field has this name.
CASE = ''


class Trap(Exception):
    pass


class LimitReached(Exception):
    """A limit of this interpreter, not a language rule."""


class Foreign(LimitReached):
    """A call to C, which this interpreter cannot make."""


class Mistake(Exception):
    """An array made with new, or a file, is used after it was freed, or is never freed. The checker has to prevent both."""


class Array(list):
    """The elements of an array made with new."""
    freed = False


class File:
    """A file by its number, and what it is open for: 1 to read, 2 to write. If it is not open, the number is that of the problem."""
    freed = False

    def __init__(self, number, open):
        self.number, self.open = number, open

    def update(self, other):
        """Become another file, which nothing else refers to."""
        self.number, self.open, self.freed = other.number, other.open, False


class Streams:
    """What a program finds outside. Here its input is empty, and it cannot open files."""

    def open(self, path, create):
        """The number that the system gives to a file, at least 3."""
        raise PermissionError(errno.EACCES, 'not allowed')

    def read(self, size):
        return b''

    def flush(self):
        """Send what was written to standard output."""

    def error(self, data):
        sys.stderr.buffer.write(data)
        sys.stderr.flush()


class Failed(Exception):
    """The system could not read or write."""


class BadArgument(Exception):
    """An argument of the program that is not UTF-8."""


class Stopped(Exception):
    """The program ended itself with a status."""

    def __init__(self, status):
        self.status = status


class _Return(Exception):
    def __init__(self, value):
        self.value = value


def run(program, write, make=None, arguments=(), streams=None):
    """Execute main and return the status. write receives output bytes. Raises Trap on a runtime error.

    streams has the input and the other output.

    make builds the interpreter, for tests that watch what a program does.
    """
    failure, status = [], [0]

    def target():
        try:
            interpreter = (make or Interpreter)(program, write)
            interpreter.streams = streams or Streams()
            takes = interpreter.functions['main'].params
            interpreter.call('main', [_texts(arguments)] if takes else [])
            if interpreter.arrays:
                raise Mistake(f'{interpreter.arrays} arrays or files are never freed')
        except Stopped as stop:
            status[0] = stop.status
        except RecursionError:
            failure.append(LimitReached('interpreter stack limit reached'))
        except BaseException as error:
            failure.append(error)

    # Tree walking needs a deeper stack than Python allows by default.
    limit, size = sys.getrecursionlimit(), threading.stack_size(512 * 1024 * 1024)
    sys.setrecursionlimit(200_000)
    try:
        thread = threading.Thread(target=target)
        thread.start()
        thread.join()
    finally:
        sys.setrecursionlimit(limit)
        threading.stack_size(size)
    if failure:
        raise failure[0]
    return status[0]


def _texts(arguments):
    texts = []
    for number, word in enumerate(arguments, 1):
        try:
            texts.append(word.decode('utf8'))
        except UnicodeDecodeError:
            raise BadArgument(f'argument {number} is not valid UTF-8') from None
    return texts


class Interpreter:
    def __init__(self, program, write):
        self.source = program.source
        self.functions = {f.name: f for f in program.functions}
        # The structures that own an array.
        fields = {s.name: list(s.types.values()) for s in program.structs}
        fields.update({enum.name: [ty for case in enum.cases for ty in case.types.values()] for enum in program.enums if enum.composite})
        self.owning = owned_by(fields)
        self.write = write
        self.calls = 0
        self.arrays = 0         # made and not freed yet, those that are files included
        self.unnamed = []       # made and not given to a variable or a function

    def trap(self, reason, node):
        raise Trap(f'trap: {reason} at {self.source.at(node.span.start)}')

    def call(self, name, args):
        if name not in self.functions:
            raise Foreign(f'{plain(name)} is a C function, which the interpreter cannot call')
        function = self.functions[name]
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise LimitReached(f'interpreter call depth exceeds {MAX_CALLS}')
        env = {p.binding: a for p, a in zip(function.params, args)}
        taken = [p.binding for p in function.params if p.taken]
        try:
            self.block(function.body, env)
            self.leave(taken, env)
        except _Return as result:
            self.leave(taken, env)
            return result.value
        finally:
            self.calls -= 1

    def owns(self, ty):
        return any_length(ty) is not None or ty == FILE or ty in self.owning

    def block(self, block, env):
        owners = [node.binding for node in block.statements if isinstance(node, ast.Let) and self.owns(node.binding.ty)]
        try:
            for node in block.statements:
                first = len(self.unnamed)
                try:
                    self.statement(node, env)
                finally:
                    self.free_unnamed(first)
        except _Return:
            self.leave(owners, env)
            raise
        self.leave(owners, env)

    def leave(self, owners, env):
        """Free the arrays of variables that end, unless they were given away."""
        for binding in owners:
            if binding in env:
                self.free(env.pop(binding))

    def free_unnamed(self, first):
        while len(self.unnamed) > first:
            self.free(self.unnamed.pop())

    def free(self, value):
        """Free an array, close a file, or both for every one of a structure."""
        if isinstance(value, dict):
            for part in value.values():
                if isinstance(part, (Array, File, dict)):
                    self.free(part)
        elif isinstance(value, File):
            self.close(value)
        else:
            self.alive(value).freed = True
            self.arrays -= 1

    def close(self, file):
        """Standard input, output and error stay open."""
        self.alive(file).freed = True
        self.arrays -= 1
        if file.open and file.number > 2:
            try:
                os.close(file.number)
            except OSError as error:
                if file.open == 2:
                    raise Failed(f'cannot write: {os.strerror(error.errno)}') from None

    def alive(self, value):
        if isinstance(value, (Array, File)) and value.freed:
            raise Mistake('an array or a file is used after it was freed')
        return value

    def condition(self, node, env):
        first = len(self.unnamed)
        value = self.value(node, env)
        self.free_unnamed(first)
        return value

    def statement(self, node, env):
        if isinstance(node, (ast.Let, ast.Assign)) and self.owns(node.value.ty):
            value, old = self.hold(self.owned(node.value, env)), env.get(node.binding)
            if old is not None:
                self.free(old)
            if isinstance(old, (dict, File)):
                # The variable can be that of a caller.
                if isinstance(old, dict):
                    old.clear()
                old.update(value)
            else:
                env[node.binding] = value
        elif isinstance(node, ast.AssignPlace) and self.owns(node.value.ty):
            value, whole = self.hold(self.owned(node.value, env)), self.value(node.place.base, env)
            self.free(whole[node.place.name])
            whole[node.place.name] = value
        elif isinstance(node, (ast.Let, ast.Assign)):
            value = self.own(self.value(node.value, env))
            if isinstance(node, ast.Assign) and isinstance(value, (dict, list)):
                _replace(env[node.binding], value)
            else:
                env[node.binding] = value
        elif isinstance(node, ast.AssignPlace):
            place = node.place
            whole = self.value(place.base, env)
            part = self.element(place, whole, env) if isinstance(place, ast.Index) else place.name
            value = self.own(self.value(node.value, env))
            if isinstance(value, (dict, list)):
                _replace(whole[part], value)
            else:
                whole[part] = value
        elif isinstance(node, ast.Print):
            self.write(f'{shown(self.value(node.value, env))}\n'.encode('utf8'))
        elif isinstance(node, ast.CallStatement):
            self.value(node.call, env)
        elif isinstance(node, ast.If):
            if self.condition(node.condition, env):
                self.block(node.then, env)
            elif node.otherwise:
                self.block(node.otherwise, env)
        elif isinstance(node, ast.Match):
            given = isinstance(node.value, ast.Move)
            value = self.owned(node.value, env) if given else self.value(node.value, env) if is_composite(node.value.ty) else self.condition(node.value, env)
            case = value[CASE] if isinstance(value, dict) else value
            arm = next((arm for arm in node.arms if arm.case == case), None)
            for part in arm.parts if arm else ():
                env[part.binding] = value[part.name] if self.owns(part.binding.ty) else self.own(value[part.name])
            if given and not arm:
                self.free(value)
            owners = [part.binding for part in arm.parts if self.owns(part.binding.ty)] if given and arm else []
            try:
                self.block(arm.body if arm else node.otherwise, env)
            except _Return:
                self.leave(owners, env)
                raise
            self.leave(owners, env)
        elif isinstance(node, ast.While):
            while self.condition(node.condition, env):
                self.block(node.body, env)
        elif node.value is not None and self.owns(node.value.ty):
            raise _Return(self.owned(node.value, env))
        else:
            raise _Return(None if node.value is None else self.give(self.value(node.value, env)))

    def owned(self, node, env):
        """An array, or a structure that owns one, that the caller of this has to give an owner or to free."""
        if isinstance(node, (ast.Move, ast.Name)):
            return self.alive(env.pop(ast.root(node).binding))
        if isinstance(node, ast.Call):
            return self.called(node, env)
        if isinstance(node, ast.Field):
            return {CASE: node.case}
        if isinstance(node, ast.Make):
            made = {} if node.case is None else {CASE: node.number}
            for init in node.fields:
                made[init.name] = self.hold(self.owned(init.value, env)) if self.owns(init.value.ty) else self.own(self.value(init.value, env))
            return made
        if node.length is None:
            array = Array(self.own(self.value(node.value, env)))
        else:
            length, value = self.value(node.length, env), self.value(node.value, env)
            if length < 0:
                self.trap('negative array length', node)
            if length > MAX_LENGTH:
                raise LimitReached(f'the interpreter makes no array with more than {MAX_LENGTH} elements')
            parts = isinstance(value, (dict, list))
            array = Array([self.own(value) for _ in range(length)] if parts else [value] * length)
        self.arrays += 1
        return array

    def hold(self, array):
        """An array, or a structure that owns one, that gets an owner. It is not copied."""
        return array

    def called(self, node, env):
        params = self.functions[node.name].params if node.name in self.functions else ()
        args = [self.owned(arg, env) if at < len(params) and params[at].taken else self.value(arg, env)
                for at, arg in enumerate(node.args)]
        for arg in args:
            self.alive(arg)
        if node.name in STANDARD:
            self.arrays += 1
            return File(STANDARD.index(node.name), 1 if node.name == STANDARD[0] else 2)
        if node.name in OPENING:
            self.arrays += 1
            return self.open(bytes(args[0]), node.name == OPENING[1])
        if node.name == IS_OPEN:
            return args[0].open != 0
        if node.name == PROBLEM:
            return PROBLEMS[0 if args[0].open else args[0].number]
        if node.name in (READ, WRITE):
            return (self.read if node.name == READ else self.send)(node, *args)
        return self.call(node.name, args)

    def open(self, path, create):
        if len(path) >= LONGEST_PATH or 0 in path:
            return File(NO_NAME, 0)
        try:
            number = self.streams.open(path, create)
            if not create and stat.S_ISDIR(os.fstat(number).st_mode):
                os.close(number)
                return File(IS_FOLDER, 0)
        except OSError as error:
            return File(REASONS.get(errno.errorcode.get(error.errno), UNKNOWN_PROBLEM), 0)
        return File(number, 2 if create else 1)

    def read(self, node, file, array, start):
        if not 0 <= start < len(array):
            self.trap('index out of range', node)
        if file.open != 1:
            self.trap('file is not open for reading' if file.open else 'file is not open', node)
        size = min(len(array) - start, MOST_READ)
        data = self.outside(node, 'read', *((os.read, file.number, size) if file.number else (self.streams.read, size)))
        array[start:start + len(data)] = data
        return len(data)

    def send(self, node, file, array, start, end):
        if not 0 <= start <= end <= len(array):
            self.trap('index out of range', node)
        if file.open != 2:
            self.trap('file is not open for writing' if file.open else 'file is not open', node)
        data = memoryview(bytes(array[start:end]))
        if file.number > 2:
            while data:
                data = data[self.outside(node, 'write', os.write, file.number, data):]
            return
        self.outside(node, 'write', self.write if file.number == 1 else self.streams.error, data)
        if file.number == 1:
            self.outside(node, 'write', self.streams.flush)

    def outside(self, node, what, do, *args):
        try:
            return do(*args)
        except OSError as error:
            raise Failed(f'cannot {what}: {os.strerror(error.errno)} at {self.source.at(node.span.start)}') from None

    def value(self, node, env):
        if isinstance(node, ast.New) or isinstance(node, (ast.Call, ast.Make)) and self.owns(node.ty):
            self.unnamed.append(self.owned(node, env))
            return self.unnamed[-1]
        if isinstance(node, (ast.Int, ast.Float, ast.Bool, ast.Str)):
            return node.value
        if isinstance(node, ast.Name):
            return self.alive(env[node.binding])
        if isinstance(node, ast.Call) and node.name == SQUARE_ROOT:
            return _square_root(self.value(node.args[0], env))
        if isinstance(node, ast.Call) and node.name == STOP:
            raise Stopped(self.value(node.args[0], env))
        if isinstance(node, ast.Call) and node.name == EXPECT:
            return self.expect(node, node.args[0], env)
        if isinstance(node, ast.Call) and node.name in CONVERSIONS:
            value = self.value(node.args[0], env)
            if node.name == 'u8' and not 0 <= value <= 255:
                self.trap('number does not fit in u8', node)
            if isinstance(value, float):
                if not -2.0 ** 63 <= value < 2.0 ** 63:
                    self.trap('number does not fit in i64', node)
                return int(value)
            return float(value) if node.name == 'f64' else value
        if isinstance(node, ast.Call):
            return self.called(node, env)
        if isinstance(node, ast.Array):
            return [self.own(self.value(item, env)) for item in node.items]
        if isinstance(node, ast.Fill):
            return [self.own(self.value(node.value, env))] * node.length
        if isinstance(node, ast.Index):
            array = self.value(node.base, env)
            return array[self.element(node, array, env)]
        if isinstance(node, ast.Make):
            made = {init.name: self.own(self.value(init.value, env)) for init in node.fields}
            return made if node.case is None else {CASE: node.number, **made}
        if isinstance(node, ast.Lend):
            return self.value(node.place, env)
        if isinstance(node, ast.Field) and node.case is not None:
            return {CASE: node.case} if is_composite(node.ty) else node.case
        if isinstance(node, ast.Field):
            base = self.value(node.base, env)
            if isinstance(base, str):
                return _encoded(base)
            return base[node.name] if isinstance(base, dict) else len(base)
        if isinstance(node, ast.Unary):
            value = self.value(node.operand, env)
            return not value if node.op == '!' else self.fit(-value, node)
        left = self.value(node.left, env)
        if node.op == '&&':
            return left and self.value(node.right, env)
        if node.op == '||':
            return left or self.value(node.right, env)
        right = self.value(node.right, env)
        return self.combine(node, left, right)

    def expect(self, node, condition, env):
        if not isinstance(condition, ast.Binary) or condition.op not in COMPARISONS or is_enum(condition.left.ty):
            if not self.value(condition, env):
                self.trap('expectation failed', node)
            return
        left = self.value(condition.left, env)
        right = self.value(condition.right, env)
        if not self.combine(condition, left, right):
            self.trap(f'expected {shown(left)} {condition.op} {shown(right)}', node)

    def combine(self, node, left, right):
        op = node.op
        if op == '/' and isinstance(left, float):
            return _divide(left, right)
        if op in ('/', '%'):
            if right == 0:
                self.trap('division by zero', node)
            quotient = abs(left) // abs(right)
            if (left < 0) != (right < 0):
                quotient = -quotient
            self.fit(quotient, node)
            return quotient if op == '/' else left - quotient * right
        if op == '+':
            return self.fit(left + right, node)
        if op == '-':
            return self.fit(left - right, node)
        if op == '*':
            return self.fit(left * right, node)
        return {'==': left == right, '!=': left != right, '<': left < right,
                '<=': left <= right, '>': left > right, '>=': left >= right}[op]

    def element(self, node, array, env):
        """The checked index of an Index into an array."""
        index = self.value(node.index, env)
        self.alive(array)
        if not 0 <= index < len(array):
            self.trap('index out of range', node)
        return index

    def own(self, value):
        """The value for a binding, an element or a field to keep. Passing a value and reading it can share it."""
        return _own(value)

    def give(self, value):
        """The value for a function to return. It must not change with a variable that was lent to the function."""
        return _own(value)

    def fit(self, value, node):
        if isinstance(value, int) and not -2 ** 63 <= value < 2 ** 63:
            self.trap('integer overflow', node)
        return value


def shown(value):
    """A value as print shows it."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return decimal(value) if isinstance(value, float) else str(value)


def decimal(value):
    """How print shows an f64: with the fewest digits that give the same number when read back."""
    if value != value:
        return 'nan'
    if math.isinf(value):
        return 'inf' if value > 0 else '-inf'
    digits = next(n for n in range(17) if float('%.*e' % (n, value)) == value)
    power = int(('%.*e' % (digits, value)).split('e')[1])
    if -5 <= power < 16:
        return '%.*f' % (max(digits - power, 1), value)
    text = '%.*e' % (digits, value)
    return text if digits else text.replace('e', '.0e')


@functools.lru_cache(maxsize=64)
def _encoded(text):
    """The bytes of a str. A loop asks for them again and again."""
    return text.encode('utf8')


def _square_root(x):
    """Like C, which has nan where Python stops."""
    return math.nan if x < 0 else math.sqrt(x)


def _divide(a, b):
    """What the hardware gives, where Python raises an error."""
    if b:
        return a / b
    return math.nan if a == 0 or a != a else math.copysign(math.inf, a) * math.copysign(1.0, b)


def _replace(old, new):
    """Write a value over another. Whoever holds the old one or a part of it sees the change, as in memory."""
    if isinstance(new, dict) and CASE in new:
        # Another case has other fields. A match copies those that it uses, so nobody holds a part.
        old.clear()
        old.update(new)
        return
    for part, value in new.items() if isinstance(new, dict) else enumerate(new):
        if isinstance(value, (dict, list)):
            _replace(old[part], value)
        else:
            old[part] = value


def _own(value):
    """A copy that shares no parts."""
    if isinstance(value, dict):
        return {name: _own(part) for name, part in value.items()}
    if isinstance(value, list):
        return [_own(part) if isinstance(part, (dict, list)) else part for part in value]
    return value
