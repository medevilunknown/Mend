"""Name resolution, type checking, mutability and return paths.

Checking continues after an error. A type of None means unknown: something was
already reported, so nothing more is said about that value.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import syntax as ast
from .effects import EFFECTS
from .source import Diagnostic, Span

TYPES = ('i64', 'bool', 'str')
UNIT = 'unit'


@dataclass(eq=False)
class Binding:
    name: str
    ty: str | None
    mutable: bool
    span: Span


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
        # Holds None for a duplicate name, because a call may mean either function.
        self.functions = {}
        self.scopes = []
        self.function = None
        # Reported once: unknown functions in the program, unknown bindings in a function.
        self.no_function, self.no_binding = set(), set()
        self.value_returned = False

    def fail(self, code, span, message, *notes):
        self.errors.append(Diagnostic(self.program.source, code, span, message, notes))

    def run(self):
        first = {}
        for function in self.program.functions:
            earlier = first.setdefault(function.name, function)
            self.functions[function.name] = function if earlier is function else None
            if earlier is not function:
                self.fail('E0203', function.name_span, f'duplicate function {function.name}',
                          (earlier.name_span, 'first defined here'))
        main = first.get('main')
        if main is None:
            end = self.program.span.end
            self.fail('E0204', Span(end, end), 'expected a function named main')
        elif main.params or main.result:
            self.fail('E0204', main.name_span, 'main takes no parameters and returns nothing')
        # Signatures first, so calls may refer to functions defined later.
        for function in self.program.functions:
            for ty in [p.type for p in function.params] + [function.result]:
                if ty:
                    self.annotation(ty)
            denied = set()
            for effect in function.deny:
                if effect.name not in EFFECTS:
                    self.fail('E0206', effect.span,
                              f'unknown effect {effect.name}, expected io, arithmetic or recursion')
                elif effect.name in denied:
                    self.fail('E0206', effect.span, f'{effect.name} is denied twice')
                denied.add(effect.name)
        for function in self.program.functions:
            self.check_function(function)

    @staticmethod
    def known(ty):
        return ty.name if ty.name in TYPES else None

    def annotation(self, ty):
        """The type an annotation names, reporting it if there is none."""
        if not self.known(ty):
            self.fail('E0205', ty.span, f'unknown type {ty.name}, expected i64, bool or str')
        return self.known(ty)

    def result(self, function):
        return self.known(function.result) if function.result else UNIT

    def check_function(self, function):
        self.function = function
        self.scopes = [{}]
        self.no_binding, self.value_returned = set(), False
        for param in function.params:
            param.binding = self.declare(param.name, self.known(param.type), False,
                                         Span(param.span.start, param.span.start + len(param.name)))
        result = self.result(function)
        if not self.block(function.body) and result not in (UNIT, None):
            self.fail('E0303', function.name_span, f'{function.name} can finish without returning {result}')

    def lookup(self, name):
        return next((scope[name] for scope in reversed(self.scopes) if name in scope), None)

    def declare(self, name, ty, mutable, span):
        earlier = self.lookup(name)
        if earlier:
            self.fail('E0201', span, f'duplicate binding {name}', (earlier.span, 'first bound here'))
            # Later uses may mean either one, so complain about neither.
            ty = ty if ty == earlier.ty else None
            mutable, span = mutable or earlier.mutable, earlier.span
        binding = self.scopes[-1][name] = Binding(name, ty, mutable, span)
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
        if None not in (found, expected) and found not in (expected, also):
            self.fail('E0300', node.span, f'expected {expected}, found {found}')
        return found

    def value(self, node):
        """Check an expression that has to produce something."""
        ty = self.expression(node)
        if ty == UNIT:
            self.fail('E0300', node.span, 'expected a value, found unit')
            return None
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
                ty = self.value(node.value)
            node.binding = self.declare(node.name, ty, node.mutable, node.name_span)
        elif isinstance(node, ast.Assign):
            binding = node.binding = self.resolve(node.name, node.name_span)
            if binding and not binding.mutable:
                binding.mutable = True  # One missing mut is one error.
                self.fail('E0302', node.name_span, f'cannot assign to immutable binding {node.name}',
                          (binding.span, 'declare it with let mut to allow assignment'))
            self.require(node.value, binding and binding.ty)
        elif isinstance(node, ast.Print):
            self.value(node.value)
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
        if isinstance(node, ast.Bool):
            return 'bool'
        if isinstance(node, ast.Str):
            return 'str'
        if isinstance(node, ast.Name):
            node.binding = self.resolve(node.name, node.span)
            return node.binding and node.binding.ty
        if isinstance(node, ast.Unary):
            ty = 'i64' if node.op == '-' else 'bool'
            self.require(node.operand, ty)
            return ty
        if isinstance(node, ast.Call):
            return self.call(node)
        if node.op in ('==', '!='):
            ty = self.expression(node.left)
            if ty not in ('i64', 'bool', None):
                self.fail('E0300', node.left.span, f'{node.op} compares i64 or bool, found {ty}')
                ty = None
            self.require(node.right, ty)
            return 'bool'
        operand = 'bool' if node.op in ('&&', '||') else 'i64'
        left = self.require(node.left, operand)
        self.require(node.right, operand, left)
        return 'i64' if node.op in ('+', '-', '*', '/', '%') else 'bool'

    def call(self, node):
        function = self.functions.get(node.name)
        found = len(node.args)
        params = [None] * found
        if function is None:
            if node.name not in self.functions and node.name not in self.no_function:
                self.no_function.add(node.name)
                self.fail('E0202', node.name_span, f'unknown function {node.name}')
        elif len(function.params) != found:
            self.fail('E0301', node.name_span, f'{node.name} takes {len(function.params)} arguments, found {found}',
                      (function.name_span, 'defined here'))
        else:
            params = [self.known(param.type) for param in function.params]
        for arg, ty in zip(node.args, params):
            self.require(arg, ty)
        return self.result(function) if function else None
