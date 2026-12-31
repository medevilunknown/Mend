"""Recursive descent parser. The grammar is in the Mend language specification."""
from __future__ import annotations

import re
import sys

from . import syntax as ast
from .lexer import INT_MAX, Token, tokenize
from .source import PACKAGES, Diagnostic, Span, in_library

# Bounds recursion here and in every later pass over the tree.
MAX_DEPTH = 128
# One level costs several Python frames, so the bounded depth above can still
# exceed the default interpreter limit of 1000.
sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))

# Weakest first. Comparisons do not chain.
LEVELS = (('||',), ('&&',), ('==', '!=', '<', '<=', '>', '>='), ('+', '-'), ('*', '/', '%'))
COMPARISON = 2
# Two arrays of this size already exceed the usual stack.
MAX_LENGTH = 2 ** 24
# A path that cannot leave the folders of headers, and cannot end the line of C that it is put in.
_HEADER = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_+.-]*(/[A-Za-z0-9_][A-Za-z0-9_+.-]*)*')


def parse(source):
    """The declarations of all files, as one program. Files that are imported are added to the source."""
    programs = []
    while len(programs) < len(source.files):
        number = len(programs)
        programs.append(Parser(source, number).program())
        for item in programs[-1].imports:
            if number and in_library(source.files[number].name) and not in_library(item.path):
                raise Diagnostic(source, 'E0500', item.path_span, 'a file of the library can only import others of the library, by name')
            source.request(number, item.path)
    program, *others = programs
    for other in others:
        program.imports += other.imports
        program.references += other.references
        program.externs += other.externs
        program.structs += other.structs
        program.enums += other.enums
        program.functions += other.functions
    return program


def _span(first, last):
    return Span(first.span.start, last.span.end)


def _show(kind):
    return {'end': 'end of file', 'name': 'identifier'}.get(kind, kind)


class Parser:
    def __init__(self, source, number):
        self.source = source
        self.start = source.starts[number]
        self.tokens = tokenize(source, number)
        self.at = 0
        self.token = self.tokens[0]
        self.nesting = 0
        self.references = []

    def refer(self, node):
        """Remember a node with the name of a type or a function."""
        self.references.append(node)
        return node

    def fail(self, message, span=None, code='E0100'):
        raise Diagnostic(self.source, code, span or self.token.span, message)

    def advance(self):
        token = self.token
        if token.kind != 'end':
            self.at += 1
            self.token = self.tokens[self.at]
        return token

    def accept(self, kind):
        return self.advance() if self.token.kind == kind else None

    def expect(self, kind):
        if self.token.kind != kind:
            self.fail('expected ' + _show(kind))
        return self.advance()

    def enter(self):
        self.nesting += 1
        if self.nesting > MAX_DEPTH:
            self.too_deep(self.token.span)

    def leave(self):
        self.nesting -= 1

    def too_deep(self, span):
        self.fail(f'nesting exceeds {MAX_DEPTH} levels', span, 'E0101')

    def program(self):
        imports, externs, structs, enums, functions = [], [], [], [], []
        while self.token.kind != 'end':
            if self.token.kind == 'import':
                if externs or structs or enums or functions:
                    self.fail('imports stand at the top of a file')
                imports.append(self.imported())
            elif self.token.kind == 'struct':
                structs.append(self.struct(self.token, False))
            elif self.token.kind == 'enum':
                enums.append(self.enum(self.token, False))
            elif self.token.kind == 'fn':
                functions.append(self.function(self.token, []))
            elif self.token.kind == 'pub':
                start = self.token
                if self.tokens[self.at + 1].kind == 'struct':
                    structs.append(self.struct(start, True))
                elif self.tokens[self.at + 1].kind == 'enum':
                    enums.append(self.enum(start, True))
                else:
                    functions.append(self.function(start, []))
            elif self.at_word('extern'):
                externs.append(self.extern(self.token, []))
            elif self.token.kind == '@':
                start = self.advance()
                if self.at_word('test'):
                    functions.append(self.test(start))
                elif self.at_word('deny'):
                    functions.append(self.function(start, self.denied()))
                elif self.at_word('assume'):
                    assume = self.effects(claims=True)
                    if self.token.kind == 'fn':
                        self.fail('a Mend function is checked, so it takes @deny instead of @assume')
                    if self.token.kind == 'pub':
                        self.fail('a C function is private to its file, write a pub fn that calls it')
                    if not self.at_word('extern'):
                        self.fail('expected extern')
                    externs.append(self.extern(start, assume))
                else:
                    self.fail('expected deny, assume or test after @')
            else:
                self.fail('expected fn, struct, enum or extern')
        return ast.Program(Span(self.start, self.token.span.end), imports, externs, structs, enums, functions, self.source, self.references)

    def test(self, start):
        self.advance()
        if self.at_word('extern'):
            self.fail('a C function cannot be a test, write a test that calls it')
        contract = self.accept('@')
        if contract and not self.at_word('deny'):
            self.fail('expected deny after @')
        return self.function(start, self.denied() if contract else [], True)

    def denied(self):
        deny = self.effects()
        if self.at_word('extern'):
            self.fail('a C function cannot be checked, so it takes @assume instead of @deny')
        if self.token.kind == '@' and self.tokens[self.at + 1].value == 'test':
            self.fail('write @test before the contract')
        return deny

    def imported(self):
        start, names = self.advance(), []
        while not names or self.accept(','):
            name = self.expect('name')
            alias = self.expect('name') if self.at_word('as') and self.advance() else None
            names.append(ast.Imported(_span(name, alias or name), name.value, name.span, alias and alias.value, alias and alias.span))
        if not self.at_word('from'):
            self.fail('expected from and a library name or the path of a file')
        self.advance()
        if self.token.kind not in ('name', 'string'):
            self.fail('expected a library name or the path of a file in quotes')
        path = self.advance()
        if path.kind == 'string' and not (_HEADER.fullmatch(path.value) and path.value.endswith('.mend')):
            self.fail('a file to import is a relative path such as rows.mend, without ..', path.span, 'E0500')
        if path.kind == 'string' and path.value.startswith(PACKAGES + '/'):
            self.fail('import a package by its name, without quotes. Its other files are its own', path.span, 'E0500')
        return ast.Import(_span(start, path), names, path.value, path.span)

    def at_word(self, word):
        """Whether a word follows that is special only here, and a name everywhere else."""
        return self.token.kind == 'name' and self.token.value == word

    def extern(self, start, assume):
        self.advance()
        if self.token.kind != 'string':
            self.fail('expected the name of a C header in quotes')
        header = self.advance()
        if not _HEADER.fullmatch(header.value):
            self.fail('a header is a relative path such as stdlib.h', header.span)
        self.expect('fn')
        name, params, end, result = self.signature()
        return ast.Extern(_span(start, result or end), assume, header.value, name.value, name.span, params, result)

    def signature(self):
        name = self.expect('name')
        self.expect('(')
        params = self.declarations(')')
        end = self.expect(')')
        return name, params, end, self.type() if self.accept('->') else None

    def struct(self, start, public):
        if public:
            self.expect('pub')
        self.expect('struct')
        name = self.expect('name')
        self.expect('{')
        if self.token.kind == '}':
            self.fail('a structure needs at least one field')
        fields = self.declarations('}', marked=False)
        return ast.Struct(_span(start, self.expect('}')), public, name.value, name.span, fields)

    def enum(self, start, public):
        if public:
            self.expect('pub')
        self.expect('enum')
        name, cases = self.expect('name'), []
        self.expect('{')
        if self.token.kind == '}':
            self.fail('an enumeration needs at least one case')
        while self.token.kind != '}':
            case, fields, end = self.expect('name'), [], None
            if self.accept('('):
                if self.token.kind == ')':
                    self.fail('a case without fields has no parentheses')
                fields, end = self.declarations(')', marked=False), self.expect(')')
            cases.append(ast.Case(_span(case, end or case), case.value, fields))
            if not self.accept(','):
                break
        return ast.Enum(_span(start, self.expect('}')), public, name.value, name.span, cases)

    def declarations(self, end, marked=True):
        """Names with their types, up to a closing token. Those of a function can be marked with mut or move."""
        found = []
        while self.token.kind != end:
            mutable = marked and self.accept('mut') is not None
            taken = marked and not mutable and self.accept('move') is not None
            name = self.expect('name')
            self.expect(':')
            ty = self.type()
            found.append(ast.Param(_span(name, ty), name.value, mutable, taken, ty))
            if not self.accept(','):
                break
        return found

    def function(self, start, deny, test=False):
        public = self.accept('pub') is not None
        if public and self.token.kind == '@':
            self.fail('write pub after the contract, right before fn')
        if public and self.at_word('extern'):
            self.fail('a C function is private to its file, write a pub fn that calls it')
        self.expect('fn')
        name, params, _, result = self.signature()
        body = self.block()
        return ast.Function(_span(start, body), test, deny, public, name.value, name.span, params, result, body)

    def effects(self, claims=False):
        """The effects after deny, or after assume, where each has a no in front."""
        self.advance()
        self.expect('(')
        effects = []
        while not effects or self.token.kind != ')':
            if claims:
                if not self.at_word('no'):
                    self.fail('expected no and an effect, as in @assume(no io)')
                self.advance()
            name = self.expect('name')
            effects.append(ast.Effect(name.span, name.value))
            if not self.accept(','):
                break
        self.expect(')')
        return effects

    def type(self):
        start = self.token
        if not self.accept('['):
            token = self.expect('name')
            return self.refer(ast.Type(token.span, token.value))
        self.enter()
        after = self.tokens[self.at + 1] if self.token.kind == 'name' else self.token
        if self.token.kind not in ('int', 'name', '[') or 'of' in (self.token.value, after.value):
            self.fail('the length of an array must be an integer literal')
        length = self.length() if self.token.kind == 'int' else None
        element = self.type()
        self.leave()
        return ast.ArrayType(_span(start, self.expect(']')), length, element)

    def length(self):
        """The length of an array and the word of. That word is not reserved."""
        token = self.advance()
        if not 1 <= token.value <= MAX_LENGTH:
            self.fail(f'an array has 1 to {MAX_LENGTH} elements', token.span, 'E0306')
        if not self.at_of():
            self.fail('expected of')
        self.advance()
        return token.value

    def at_of(self, ahead=0):
        token = self.tokens[self.at + ahead]
        return token.kind == 'name' and token.value == 'of'

    def block(self):
        self.enter()
        start = self.expect('{')
        statements = []
        while self.token.kind not in ('}', 'end'):
            statements.append(self.statement())
        end = self.expect('}')
        self.leave()
        return ast.Block(_span(start, end), statements)

    def statement(self):
        start = self.token
        if self.accept('let'):
            mutable = self.accept('mut') is not None
            name = self.expect('name')
            ty = self.type() if self.accept(':') else None
            self.expect('=')
            value = self.given()
            return ast.Let(_span(start, value), name.value, name.span, mutable, ty, value)
        if self.accept('print'):
            self.expect('(')
            value = self.expression()
            return ast.Print(_span(start, self.expect(')')), value)
        if start.kind == 'if':
            return self.conditional()
        if start.kind == 'match':
            return self.match()
        if self.accept('while'):
            condition = self.expression()
            body = self.block()
            return ast.While(_span(start, body), condition, body)
        if self.accept('return'):
            if self.token.kind == '}':
                return ast.Return(start.span, None)
            value = self.given()
            return ast.Return(_span(start, value), value)
        if self.accept('name'):
            if self.token.kind == '(':
                call = self.call(start)
                if isinstance(call, ast.Make):
                    self.fail('a value is not a statement', call.span)
                return ast.CallStatement(call.span, call)
            if self.token.kind in ('[', '.'):
                place, _ = self.postfix(ast.Name(start.span, start.value), 1)
                self.expect('=')
                value = self.given()
                return ast.AssignPlace(_span(start, value), place, value)
            if not self.accept('='):
                self.fail('expected =, [, . or ( after identifier')
            value = self.given()
            return ast.Assign(_span(start, value), start.value, start.span, value)
        self.fail('expected a statement or }')

    def conditional(self):
        start = self.expect('if')
        condition = self.expression()
        then = self.block()
        last, otherwise = then, None
        if self.accept('else'):
            if self.token.kind == 'if':
                self.enter()
                nested = self.conditional()
                self.leave()
                otherwise = ast.Block(nested.span, [nested])
            else:
                otherwise = self.block()
            last = otherwise
        return ast.If(_span(start, last), condition, then, otherwise)

    def match(self):
        start = self.expect('match')
        value = self.expression()
        self.enter()
        self.expect('{')
        arms, otherwise = [], None
        while self.token.kind not in ('}', 'end'):
            if self.accept('else'):
                otherwise = self.block()
                if self.token.kind != '}':
                    self.fail('else is the last part of a match')
                break
            if self.token.kind != 'name':
                self.fail('expected the name of a case, else or }')
            name = self.advance()
            if self.token.kind == '.':
                self.fail('in a match, a case is written without its type')
            parts = []
            if self.accept('('):
                while not parts or self.token.kind != ')':
                    part = self.expect('name')
                    if self.token.kind == ':':
                        self.fail('in a match, the fields of a case are written without values')
                    parts.append(ast.Part(part.span, part.value))
                    if not self.accept(','):
                        break
                self.expect(')')
            body = self.block()
            arms.append(ast.Arm(_span(name, body), name.value, name.span, parts, body))
        end = self.expect('}')
        self.leave()
        return ast.Match(_span(start, end), value, arms, otherwise)

    # Expression methods return (node, tree depth). Operator chains build deep
    # trees without recursion, so nesting alone does not bound later passes.
    def expression(self):
        return self.binary(0)[0]

    def given(self):
        """An expression, or a variable that is given away."""
        return self.marked()[0] if self.token.kind == 'move' else self.expression()

    def binary(self, level):
        if level == len(LEVELS):
            return self.unary()
        left, depth = self.binary(level + 1)
        while self.token.kind in LEVELS[level]:
            op = self.advance().kind
            right, right_depth = self.binary(level + 1)
            left = ast.Binary(_span(left, right), op, left, right)
            depth = max(depth, right_depth) + 1
            if depth > MAX_DEPTH:
                self.too_deep(left.span)
            if level == COMPARISON:
                if self.token.kind in LEVELS[level]:
                    self.fail('comparisons cannot be chained, use && or parentheses')
                break
        return left, depth

    def unary(self):
        start = self.token
        if start.kind == '-' and self.tokens[self.at + 1].kind in ('int', 'float'):
            self.advance()
            number = self.advance()
            return (ast.Int if number.kind == 'int' else ast.Float)(_span(start, number), -number.value), 1
        if start.kind == 'new':
            return self.new()
        if start.kind not in ('-', '!'):
            return self.postfix(*self.primary(), made=True)
        self.advance()
        self.enter()
        operand, depth = self.unary()
        self.leave()
        if depth >= MAX_DEPTH:
            self.too_deep(start.span)
        return ast.Unary(_span(start, operand), start.kind, operand), depth + 1

    def new(self):
        start = self.advance()
        node, depth = self.array(start) if self.token.kind == '[' else self.primary()
        if isinstance(node, ast.New):
            return node, depth
        node, depth = self.postfix(node, depth, made=True)
        if depth >= MAX_DEPTH:
            self.too_deep(start.span)
        return ast.New(_span(start, node), None, node), depth + 1

    def postfix(self, node, depth, made=False):
        """The parts of a value. With made, it can also be a new value of a case with fields."""
        while self.token.kind in ('[', '.'):
            if self.token.kind == '[':
                index, index_depth, end = self.subscript()
                node, depth = ast.Index(_span(node, end), node, index), max(depth, index_depth) + 1
            else:
                self.advance()
                if self.token.kind != 'name':
                    self.fail('expected the name of a field')
                name = self.advance()
                if made and self.token.kind == '(' and isinstance(node, ast.Name):
                    node, depth = self.call(Token('name', node.name, node.span), name), self.call_depth
                    continue
                base, node, depth = node, ast.Field(_span(node, name), node, name.value, name.span), depth + 1
                if isinstance(base, ast.Name):
                    node.owner = base.name
                    self.refer(node)
            if depth > MAX_DEPTH:
                self.too_deep(node.span)
        return node, depth

    def subscript(self):
        self.enter()
        self.expect('[')
        index, depth = self.binary(0)
        self.leave()
        return index, depth, self.expect(']')

    def primary(self):
        token = self.token
        if self.accept('int'):
            if token.value > INT_MAX:
                self.fail('integer literal does not fit in i64', token.span, 'E0003')
            return ast.Int(token.span, token.value), 1
        if self.accept('float'):
            return ast.Float(token.span, token.value), 1
        if self.accept('string'):
            return ast.Str(token.span, token.value), 1
        if self.accept('true') or self.accept('false'):
            return ast.Bool(token.span, token.kind == 'true'), 1
        if self.accept('name'):
            if self.token.kind == '(':
                return self.call(token), self.call_depth
            return ast.Name(token.span, token.value), 1
        if self.accept('('):
            self.enter()
            result = self.binary(0)
            self.leave()
            self.expect(')')
            return result
        if token.kind == '[':
            return self.array()
        self.fail('expected an expression')

    def array(self, new=None):
        """An array. After the word new, its length can be any expression."""
        self.enter()
        start = self.expect('[')
        if self.token.kind == ']':
            self.fail('an array needs at least one element')
        if not new and self.token.kind == 'int' and self.at_of(1):
            length = self.length()
            value, depth = self.binary(0)
            node = ast.Fill(_span(start, self.expect(']')), length, value)
        else:
            items, depth, node = [], 0, None
            while self.token.kind != ']':
                item, item_depth = self.binary(0)
                depth = max(depth, item_depth)
                if self.at_of() and new and not items:
                    self.advance()
                    value, value_depth = self.binary(0)
                    node, depth = ast.New(_span(new, self.expect(']')), item, value), max(depth, value_depth)
                    break
                if self.at_of():
                    self.fail('the length of an array must be an integer literal, or write new before the array', item.span)
                items.append(item)
                if not self.accept(','):
                    break
            node = node or ast.Array(_span(start, self.expect(']')), items)
        self.leave()
        if depth >= MAX_DEPTH:
            self.too_deep(start.span)
        return node, depth + 1

    def marked(self):
        """A variable or a part of one after mut or move."""
        start = self.advance()
        if self.token.kind != 'name':
            self.fail(f'expected the variable to {"change" if start.kind == "mut" else "give away"} after {start.kind}')
        name = self.advance()
        place, depth = self.postfix(ast.Name(name.span, name.value), 1)
        if depth >= MAX_DEPTH:
            self.too_deep(start.span)
        return (ast.Lend if start.kind == 'mut' else ast.Move)(_span(start, place), place), depth + 1

    def call(self, name, case=None):
        self.enter()
        self.expect('(')
        args, depth = [], 0
        named = self.token.kind == 'name' and self.tokens[self.at + 1].kind == ':'
        if case and not named:
            self.fail(f'expected the name of a field and :, as in {name.value}.{case.value}(field: 1)')
        while self.token.kind != ')':
            if named:
                field = self.expect('name')
                self.expect(':')
            value, value_depth = self.marked() if self.token.kind in (('move',) if named else ('mut', 'move')) else self.binary(0)
            args.append(ast.Init(_span(field, value), field.value, field.span, value) if named else value)
            depth = max(depth, value_depth)
            if not self.accept(','):
                break
        end = self.expect(')')
        self.leave()
        if depth >= MAX_DEPTH:
            self.too_deep(name.span)
        self.call_depth = depth + 1
        whole = _span(name, end)
        if named:
            return self.refer(ast.Make(whole, name.value, name.span, case and case.value, case and case.span, args))
        return self.refer(ast.Call(whole, name.value, name.span, args))
