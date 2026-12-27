"""Name resolution, type checking, mutability and return paths."""
from __future__ import annotations

from dataclasses import dataclass

from . import syntax as ast
from .source import Diagnostic, Span

TYPES = ('i64', 'bool', 'str')
UNIT = 'unit'


@dataclass(eq=False)
class Binding:
    name: str
    ty: str
    mutable: bool
    span: Span


def check(program):
    """Annotate the tree in place and return it. Raises the first Diagnostic."""
    Checker(program).run()
    return program


class Checker:
    def __init__(self, program):
        self.program = program
        self.functions = {}
        self.scopes = []
        self.function = None

    def fail(self, code, span, message, *notes):
        raise Diagnostic(self.program.source, code, span, message, notes)

    def run(self):
        for function in self.program.functions:
            earlier = self.functions.setdefault(function.name, function)
            if earlier is not function:
                self.fail('E0203', function.name_span, f'duplicate function {function.name}',
                          (earlier.name_span, 'first defined here'))
        main = self.functions.get('main')
        if main is None:
            end = self.program.span.end
            self.fail('E0204', Span(end, end), 'expected a function named main')
        if main.params or main.result:
            self.fail('E0204', main.name_span, 'main takes no parameters and returns nothing')
        # Signatures first, so calls may refer to functions defined later.
        for function in self.program.functions:
            for ty in [p.type for p in function.params] + [function.result]:
                if ty and ty.name not in TYPES:
                    self.unknown_type(ty)
        for function in self.program.functions:
            self.check_function(function)

    def unknown_type(self, ty):
        self.fail('E0205', ty.span, f'unknown type {ty.name}, expected i64, bool or str')

    def check_function(self, function):
        self.function = function
        self.scopes = [{}]
        for param in function.params:
            param.binding = self.declare(param.name, param.type.name, False,
                                         Span(param.span.start, param.span.start + len(param.name)))
        if not self.block(function.body) and function.result:
            self.fail('E0303', function.name_span,
                      f'{function.name} can finish without returning {function.result.name}')

    def lookup(self, name):
        return next((scope[name] for scope in reversed(self.scopes) if name in scope), None)

    def declare(self, name, ty, mutable, span):
        earlier = self.lookup(name)
        if earlier:
            self.fail('E0201', span, f'duplicate binding {name}', (earlier.span, 'first bound here'))
        binding = self.scopes[-1][name] = Binding(name, ty, mutable, span)
        return binding

    def resolve(self, name, span):
        binding = self.lookup(name)
        if binding is None:
            self.fail('E0200', span, f'unknown binding {name}')
        return binding

    def require(self, node, expected):
        """Check an expression against a known type."""
        found = self.expression(node)
        if found != expected:
            self.fail('E0300', node.span, f'expected {expected}, found {found}')

    def block(self, block):
        """Return whether every path through the block returns."""
        self.scopes.append({})
        returned = False
        for statement in block.statements:
            if returned:
                self.fail('E0304', statement.span, 'unreachable statement')
            returned = self.statement(statement)
        self.scopes.pop()
        return returned

    def statement(self, node):
        if isinstance(node, ast.Let):
            if node.type:
                if node.type.name not in TYPES:
                    self.unknown_type(node.type)
                self.require(node.value, node.type.name)
            elif self.expression(node.value) == UNIT:
                self.fail('E0300', node.value.span, 'expected a value, found unit')
            node.binding = self.declare(node.name, node.value.ty, node.mutable, node.name_span)
        elif isinstance(node, ast.Assign):
            binding = node.binding = self.resolve(node.name, node.name_span)
            if not binding.mutable:
                self.fail('E0302', node.name_span, f'cannot assign to immutable binding {node.name}',
                          (binding.span, 'declare it with let mut to allow assignment'))
            self.require(node.value, binding.ty)
        elif isinstance(node, ast.Print):
            if self.expression(node.value) == UNIT:
                self.fail('E0300', node.value.span, 'expected a value, found unit')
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
            result = self.function.result
            if node.value is None:
                if result:
                    self.fail('E0300', node.span, f'expected a {result.name} return value')
            elif result:
                self.require(node.value, result.name)
            else:
                self.fail('E0300', node.value.span, f'{self.function.name} does not return a value')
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
            return node.binding.ty
        if isinstance(node, ast.Unary):
            ty = 'i64' if node.op == '-' else 'bool'
            self.require(node.operand, ty)
            return ty
        if isinstance(node, ast.Call):
            return self.call(node)
        if node.op in ('==', '!='):
            ty = self.expression(node.left)
            if ty not in ('i64', 'bool'):
                self.fail('E0300', node.left.span, f'{node.op} compares i64 or bool, found {ty}')
            self.require(node.right, ty)
            return 'bool'
        operand = 'bool' if node.op in ('&&', '||') else 'i64'
        self.require(node.left, operand)
        self.require(node.right, operand)
        return 'i64' if node.op in ('+', '-', '*', '/', '%') else 'bool'

    def call(self, node):
        function = self.functions.get(node.name)
        if function is None:
            self.fail('E0202', node.name_span, f'unknown function {node.name}')
        wanted, found = len(function.params), len(node.args)
        if wanted != found:
            self.fail('E0301', node.name_span, f'{node.name} takes {wanted} arguments, found {found}',
                      (function.name_span, 'defined here'))
        for arg, param in zip(node.args, function.params):
            self.require(arg, param.type.name)
        return function.result.name if function.result else UNIT
