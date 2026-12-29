"""Name resolution, type checking, mutability and return paths.

Checking continues after an error. A type of None means unknown: something was
already reported, so nothing more is said about that value.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import syntax as ast
from .effects import EFFECTS
from .source import Diagnostic, Span
from .layout import CONVERSIONS, LIMIT, SCALARS, UNIT, any_length, array_of, element_of, innermost, is_composite, measure, measure_struct, split_array
from .parsing import MAX_DEPTH


@dataclass(eq=False)
class Binding:
    name: str
    ty: str | None
    mutable: bool
    span: Span
    param: bool = False


def check(program):
    """Annotate the tree in place and return it. Raises a Diagnostic with every error."""
    checker = Checker(program)
    checker.run()
    if checker.errors:
        first, *others = sorted(checker.errors, key=lambda error: error.span.start)
        first.others = others
        raise first
    return program


class Checker:
    def __init__(self, program):
        self.program = program
        self.errors = []
        # Structures and functions. Holds None for a duplicate name, because a use may mean either one.
        self.names = {}
        # The size, alignment and depth of each structure.
        self.sizes = {}
        self.scopes = []
        self.function = None
        # Reported once: unknown functions and structures in the program, unknown bindings in a function.
        self.not_declared, self.no_binding = set(), set()
        self.value_returned = False

    def fail(self, code, span, message, *notes):
        self.errors.append(Diagnostic(self.program.source, code, span, message, notes))

    def run(self):
        first = {}
        for item in sorted(self.program.externs + self.program.structs + self.program.functions, key=lambda item: item.span.start):
            kind = 'structure' if isinstance(item, ast.Struct) else 'function'
            if item.name in CONVERSIONS or kind == 'structure' and (item.name in SCALARS or item.name == UNIT):
                self.fail('E0203', item.name_span, f'{item.name} is a built-in type')
                continue
            earlier = first.setdefault(item.name, item)
            self.names[item.name] = item if earlier is item else None
            if earlier is not item:
                self.fail('E0203', item.name_span, f'duplicate {kind} {item.name}',
                          (earlier.name_span, 'first defined here'))
        main = next((f for f in self.program.functions if f.name == 'main'), None)
        if main is None:
            end = self.program.span.end
            self.fail('E0204', Span(end, end), 'expected a function named main')
        elif main.params or main.result:
            self.fail('E0204', main.name_span, 'main takes no parameters and returns nothing')
        self.structures()
        # Signatures first, so calls may refer to functions defined later.
        for function in self.program.externs:
            self.extern(function)
        for function in self.program.functions:
            for param in function.params:
                self.parameter(param.type)
                self.lendable(param)
            if function.result:
                self.annotation(function.result)
            self.effects(function.deny, 'denied')
        for function in self.program.functions:
            self.check_function(function)

    def effects(self, effects, verb):
        seen = set()
        for effect in effects:
            if effect.name not in EFFECTS:
                self.fail('E0206', effect.span, f'unknown effect {effect.name}, expected io, arithmetic, recursion or copy')
            elif effect.name in seen:
                self.fail('E0206', effect.span, f'{effect.name} is {verb} twice')
            seen.add(effect.name)

    def lendable(self, param):
        if param.mutable and param.type.ty and not is_composite(param.type.ty):
            self.fail('E0307', _name_span(param),
                      f'mut lends an array or a structure, found {param.type.ty}. Return the new value instead')

    def extern(self, function):
        """Check the declaration of a C function. The C compiler compares it with the header."""
        self.effects(function.assume, 'assumed')
        names = {}
        for param in function.params:
            ty = self.parameter(param.type)
            if ty not in (*CONVERSIONS, 'bool', None) and element_of(ty) not in CONVERSIONS:
                self.fail('E0309', param.type.span,
                          f'only numbers, bool and arrays of numbers can be passed to C so far, found {ty}')
            self.lendable(param)
            if param.name in names:
                self.fail('E0201', _name_span(param), f'duplicate binding {param.name}',
                          (names[param.name], 'first bound here'))
            names.setdefault(param.name, _name_span(param))
        if function.result and self.annotation(function.result) not in (*CONVERSIONS, 'bool', None):
            self.fail('E0309', function.result.span, f'only numbers and bool can come from C so far, found {function.result.ty}')

    def structures(self):
        """Resolve the types of all fields and measure each structure after those inside it."""
        for struct in self.program.structs:
            struct.types, spans = {}, {}
            for field in struct.fields:
                ty = field.type.ty = self.named(field.type)
                if field.name in spans:
                    self.fail('E0201', _name_span(field), f'duplicate field {field.name}',
                              (spans[field.name], 'first declared here'))
                    ty = ty if ty == struct.types[field.name] else None
                spans.setdefault(field.name, _name_span(field))
                struct.types[field.name] = ty
        # Without recursion, because a chain of structures can be long.
        open_structs = set()
        for root in self.program.structs:
            if self.names.get(root.name) is not root or root.name in self.sizes:
                continue
            open_structs.add(root.name)
            stack = [(root, iter(root.fields))]
            while stack:
                struct, rest = stack[-1]
                field = next(rest, None)
                if field is None:
                    self.sizes[struct.name] = self.measured(struct)
                    open_structs.remove(struct.name)
                    stack.pop()
                    continue
                inner = innermost(field.type.ty)
                if inner in open_structs:
                    self.fail('E0208', field.type.span, f'{inner} contains itself')
                    field.type.ty = struct.types[field.name] = None
                elif is_composite(inner) and inner not in self.sizes:
                    open_structs.add(inner)
                    stack.append((self.names[inner], iter(self.names[inner].fields)))

    def measured(self, struct):
        """The size, alignment and depth of a structure. Fields that were reported do not count."""
        for field in struct.fields:
            if field.type.ty and not self.fits(field.type.ty, field.type.span):
                field.type.ty = struct.types[field.name] = None
        found = measure_struct([field.type.ty for field in struct.fields if field.type.ty], self.sizes)
        return found if self.within_limits(struct.name, found, struct.name_span) else (0, 1, 0)

    def within_limits(self, ty, found, span):
        size, _, depth = found
        if size > LIMIT:
            self.fail('E0306', span, f'{ty} needs more than {LIMIT} bytes')
        elif depth > MAX_DEPTH:
            self.fail('E0101', span, f'nesting exceeds {MAX_DEPTH} levels')
        return size <= LIMIT and depth <= MAX_DEPTH

    def fits(self, ty, span):
        """A type, or None after reporting that its values are too large."""
        return ty if ty and self.within_limits(ty, measure(ty, self.sizes), span) else None

    def named(self, node):
        """The type that an annotation names, reporting it if there is none."""
        if isinstance(node, ast.ArrayType):
            if node.length is None:
                self.named(node.element)
                self.fail('E0311', node.span, 'only a parameter can be an array without a length so far')
                return None
            return array_of(node.length, self.named(node.element))
        if node.name in SCALARS or isinstance(self.names.get(node.name), ast.Struct):
            return node.name
        if self.names.get(node.name, node) is not None:
            self.fail('E0205', node.span, f'unknown type {node.name}, expected i64, f64, u8, bool, str or a structure')
        return None

    def annotation(self, node):
        node.ty = self.fits(self.named(node), node.span)
        return node.ty

    def parameter(self, node):
        """The type of a parameter, which can be an array of any length."""
        if not isinstance(node, ast.ArrayType) or node.length is not None:
            return self.annotation(node)
        element = self.named(node.element)
        one = array_of(1, element)
        node.ty = f'[{element}]' if one and self.within_limits(f'[{element}]', measure(one, self.sizes), node.span) else None
        return node.ty

    def result(self, function):
        return function.result.ty if function.result else UNIT

    def check_function(self, function):
        self.function = function
        self.scopes = [{}]
        self.no_binding, self.value_returned = set(), False
        for param in function.params:
            param.binding = self.declare(param.name, param.type.ty, param.mutable, _name_span(param), True)
        result = self.result(function)
        if not self.block(function.body) and result not in (UNIT, None):
            self.fail('E0303', function.name_span, f'{function.name} can finish without returning {result}')

    def lookup(self, name):
        return next((scope[name] for scope in reversed(self.scopes) if name in scope), None)

    def declare(self, name, ty, mutable, span, param=False):
        earlier = self.lookup(name)
        if earlier:
            self.fail('E0201', span, f'duplicate binding {name}', (earlier.span, 'first bound here'))
            # Later uses may mean either one, so complain about neither.
            ty = ty if ty == earlier.ty else None
            mutable, span, param = mutable or earlier.mutable, earlier.span, earlier.param
        binding = self.scopes[-1][name] = Binding(name, ty, mutable, span, param)
        return binding

    def resolve(self, name, span):
        binding = self.lookup(name)
        if binding is None and name not in self.no_binding:
            self.no_binding.add(name)
            self.fail('E0200', span, f'unknown binding {name}')
        return binding

    def require(self, node, expected, also=None):
        """Check an expression against the type its place needs, if that is known.

        A value of type also is wrong too, but was reported with its neighbour.
        """
        found = self.expression(node)
        fits = found and any_length(expected) and element_of(found) == any_length(expected)
        if None not in (found, expected) and found not in (expected, also) and not fits:
            self.mismatch(node, expected, found)
        return found

    def mismatch(self, node, expected, found):
        hint = f', convert it with {expected}(...)' if found in CONVERSIONS.get(expected, ()) else ''
        self.fail('E0300', node.span, f'expected {expected}, found {found}{hint}')

    def value(self, node):
        """Check an expression that has to produce something."""
        ty = self.expression(node)
        if ty == UNIT:
            self.fail('E0300', node.span, 'expected a value, found unit')
            return None
        return ty

    def kept(self, node):
        """Check an expression whose value gets a place of its own."""
        ty = self.value(node)
        if any_length(ty):
            self.fail('E0311', node.span, 'an array of any length can only be used during the call, not kept')
            return None
        return ty

    def indexed(self, ty, span, index):
        """Check an index into a value of some type and return the type of the element."""
        element, array = element_of(ty), split_array(ty)
        if ty and not element:
            self.fail('E0300', span, f'expected an array, found {ty}')
        self.require(index, 'i64')
        if array and isinstance(index, ast.Int) and not 0 <= index.value < array[0]:
            self.fail('E0305', index.span, f'index {index.value} is outside an array of {array[0]}')
        elif element and isinstance(index, ast.Int) and index.value < 0:
            self.fail('E0305', index.span, f'index {index.value} is outside every array')
        return element

    def assign(self, binding, span, what='assign to'):
        """Check that a binding can be changed."""
        if binding and not binding.mutable:
            binding.mutable = True  # One missing mut is one error.
            if not binding.param:
                hint = 'declare it with let mut to allow assignment'
            elif is_composite(binding.ty):
                hint = 'write mut before it to change the variable of the caller'
            else:
                hint = 'a parameter cannot change, copy it to a let mut binding'
            self.fail('E0302', span, f'cannot {what} immutable binding {binding.name}', (binding.span, hint))

    def place(self, node, what='assign to'):
        """The type of the part that is assigned or lent, after checking that it can be."""
        ty, root = self.expression(node), ast.root(node)
        if ty and isinstance(node, ast.Field) and element_of(node.base.ty):
            self.fail('E0302', node.name_span, 'the length of an array cannot change')
            return None
        self.assign(root.binding, root.span, what)
        return ty

    def block(self, block):
        """Return whether every path through the block returns."""
        self.scopes.append({})
        returned = reported = False
        for statement in block.statements:
            if returned and not reported:
                reported = True
                self.fail('E0304', statement.span, 'unreachable statement')
            returned = self.statement(statement) or returned
        self.scopes.pop()
        return returned

    def statement(self, node):
        if isinstance(node, ast.Let):
            if node.type:
                ty = self.annotation(node.type)
                self.require(node.value, ty)
            else:
                ty = self.kept(node.value)
            node.binding = self.declare(node.name, ty, node.mutable, node.name_span)
        elif isinstance(node, ast.Assign):
            binding = node.binding = self.resolve(node.name, node.name_span)
            if binding and any_length(binding.ty):
                self.fail('E0311', node.name_span, f'{node.name} can have any length, so only its elements can be assigned')
                self.expression(node.value)
            else:
                self.assign(binding, node.name_span)
                self.require(node.value, binding and binding.ty)
        elif isinstance(node, ast.AssignPlace):
            ty = self.place(node.place)
            self.require(node.value, ty)
        elif isinstance(node, ast.Print):
            ty = self.value(node.value)
            if is_composite(ty):
                self.fail('E0300', node.value.span, f'print takes a number, bool or str, found {ty}')
        elif isinstance(node, ast.CallStatement):
            self.expression(node.call)
        elif isinstance(node, ast.If):
            self.require(node.condition, 'bool')
            then = self.block(node.then)
            return node.otherwise is not None and self.block(node.otherwise) and then
        elif isinstance(node, ast.While):
            self.require(node.condition, 'bool')
            self.block(node.body)
        elif isinstance(node, ast.Return):
            result = self.result(self.function)
            if node.value is None:
                if result not in (UNIT, None):
                    self.fail('E0300', node.span, f'expected a {result} return value')
            elif result != UNIT:
                self.require(node.value, result)
            else:
                if not self.value_returned:
                    self.value_returned = True
                    self.fail('E0300', node.value.span, f'{self.function.name} does not return a value')
                self.expression(node.value)
            return True
        return False

    def expression(self, node):
        node.ty = self.infer(node)
        return node.ty

    def infer(self, node):
        if isinstance(node, ast.Int):
            return 'i64'
        if isinstance(node, ast.Float):
            return 'f64'
        if isinstance(node, ast.Bool):
            return 'bool'
        if isinstance(node, ast.Str):
            return 'str'
        if isinstance(node, ast.Name):
            node.binding = self.resolve(node.name, node.span)
            return node.binding and node.binding.ty
        if isinstance(node, ast.Unary):
            if node.op == '!':
                self.require(node.operand, 'bool')
                return 'bool'
            return 'f64' if self.require(node.operand, 'i64', 'f64') == 'f64' else 'i64'
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Lend):
            return self.place(node.place, 'lend')
        if isinstance(node, ast.Make):
            return self.make(node)
        if isinstance(node, ast.Array):
            ty = None
            for item in node.items:
                # The first element whose type is known decides for the others.
                if ty is None:
                    ty = self.kept(item)
                else:
                    self.require(item, ty)
            return self.fits(array_of(len(node.items), ty), node.span)
        if isinstance(node, ast.Fill):
            return self.fits(array_of(node.length, self.kept(node.value)), node.span)
        if isinstance(node, ast.Index):
            return self.indexed(self.expression(node.base), node.base.span, node.index)
        if isinstance(node, ast.Field):
            ty = self.expression(node.base)
            if ty and not is_composite(ty):
                self.fail('E0300', node.base.span, f'expected an array or a structure, found {ty}')
            elif element_of(ty):
                if node.name == 'len':
                    return 'i64'
                self.fail('E0207', node.name_span, f'an array has no field {node.name}, only len')
            elif ty:
                return self.field(self.names[ty], node)
            return None
        if node.op in ('==', '!='):
            ty = self.expression(node.left)
            if ty not in (*CONVERSIONS, 'bool', None):
                self.fail('E0300', node.left.span, f'{node.op} compares numbers or bool, found {ty}')
                ty = None
            self.require(node.right, ty)
            return 'bool'
        left = self.expression(node.left)
        operand = 'bool' if node.op in ('&&', '||') else 'i64'
        if left in ('u8', 'f64') and node.op in ('<', '<=', '>', '>=') or left == 'f64' and node.op in ('+', '-', '*', '/'):
            operand = left
        if left not in (operand, None):
            self.mismatch(node.left, operand, left)
        self.require(node.right, operand, left)
        return operand if node.op in ('+', '-', '*', '/', '%') else 'bool'

    def convert(self, node):
        """Check u8(n), f64(n), i64(b) or i64(x)."""
        for arg in node.args[:1]:
            self.require(arg, *CONVERSIONS[node.name])
            if isinstance(arg, ast.Lend):
                self.fail('E0307', arg.span, f'{node.name} does not change this argument, remove mut')
            elif node.name == 'u8' and isinstance(arg, ast.Int) and not 0 <= arg.value <= 255:
                self.fail('E0310', arg.span, f'{arg.value} does not fit in u8, which goes from 0 to 255')
        if len(node.args) != 1:
            self.fail('E0301', node.name_span, f'{node.name} takes one value, found {len(node.args)}')
            for arg in node.args[1:]:
                self.expression(arg)
        return node.name

    def call(self, node):
        if node.name in CONVERSIONS:
            return self.convert(node)
        function = self.declared(node, 'function')
        found = len(node.args)
        params, lent = [None] * found, []
        if isinstance(function, ast.Struct):
            self.fail('E0301', node.name_span, f'{node.name} is a structure, write {_example(function)}',
                      (function.name_span, 'defined here'))
        elif function is None:
            pass
        elif len(function.params) != found:
            self.fail('E0301', node.name_span, f'{node.name} takes {len(function.params)} arguments, found {found}',
                      (function.name_span, 'defined here'))
        else:
            params, lent = [param.type.ty for param in function.params], [param.mutable for param in function.params]
        for arg, ty in zip(node.args, params):
            self.require(arg, ty)
        for arg, wanted in zip(node.args, lent):
            if isinstance(arg, ast.Lend) and not wanted:
                self.fail('E0307', arg.span, f'{node.name} does not change this argument, remove mut')
            elif wanted and not isinstance(arg, ast.Lend):
                self.fail('E0307', arg.span, f'{node.name} changes this argument, ' + (
                    'write mut before it' if ast.root(arg) else 'so it needs a variable'))
        if lent:
            self.alone(node.args)
        return self.outcome(function)

    def alone(self, args):
        """Check that nothing else in a call refers to a variable that an argument lends.

        Then a function never has two names for something it can change.
        """
        lent = [(at, node) for at, arg in enumerate(args) for node in _lent(arg)]
        if not lent:
            return
        used = {}
        for at, arg in enumerate(args):
            name = ast.root(arg)
            if name and name.binding and (isinstance(arg, ast.Lend) or is_composite(arg.ty)):
                used.setdefault(name.binding, []).append((at, name))
        for at, node in lent:
            name = ast.root(node)
            other = next((other for n, other in used.get(name.binding, ()) if n != at), None)
            if other:
                # One error for a call, because each use conflicts with the others.
                self.fail('E0308', node.span, f'{name.name} is lent here and used by another argument',
                          (other.span, 'also used here'))
                return

    def declared(self, node, kind):
        """The structure or function behind a call, or None if it is not known."""
        if node.name not in self.names and node.name not in self.not_declared:
            self.not_declared.add(node.name)
            self.fail('E0202', node.name_span, f'unknown {kind} {node.name}')
        return self.names.get(node.name)

    def outcome(self, item):
        """The type of what a function gives, or of a new structure."""
        return item.name if isinstance(item, ast.Struct) else item and self.result(item)

    def field(self, struct, node):
        """The type of a field that an expression names."""
        if node.name not in struct.types:
            self.fail('E0207', node.name_span, f'{struct.name} has no field {node.name}',
                      (struct.name_span, 'defined here'))
        return struct.types.get(node.name)

    def make(self, node):
        struct = self.declared(node, 'structure')
        if isinstance(struct, (ast.Function, ast.Extern)):
            self.fail('E0301', node.name_span, f'{node.name} is a function, its arguments have no names',
                      (struct.name_span, 'defined here'))
        if not isinstance(struct, ast.Struct):
            for init in node.fields:
                self.expression(init.value)
            return self.outcome(struct)
        given, wrong = {}, False
        for init in node.fields:
            wrong = wrong or init.name in given or init.name not in struct.types
            if init.name in given:
                self.fail('E0301', init.name_span, f'{init.name} is given twice', (given[init.name], 'first given here'))
            given.setdefault(init.name, init.name_span)
            self.require(init.value, self.field(struct, init))
        missing = [name for name in struct.types if name not in given]
        # A wrong name is probably the missing one.
        if missing and not wrong:
            self.fail('E0301', node.name_span, f'{struct.name} also needs {", ".join(missing)}',
                      (struct.name_span, 'defined here'))
        return struct.name


def _lent(node):
    """All that an expression lends, from left to right."""
    found = [node] if isinstance(node, ast.Lend) else []
    for part in ast.children(node):
        found += _lent(part)
    return found


def _name_span(declaration):
    """Where the name of a parameter or field is."""
    return Span(declaration.span.start, declaration.span.start + len(declaration.name))


def _example(struct):
    more = ', ...' if len(struct.fields) > 1 else ''
    return f'{struct.name}({struct.fields[0].name}: ...{more})'

