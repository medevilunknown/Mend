"""The files of a program: which names each one takes from others, and which it shows them.

After this pass a name means the same everywhere. In other files than the first it has the number of its file
behind it, as in half@1. No name in a program looks like that, so the later stages need not know about files.
"""
from __future__ import annotations

import re

from . import syntax as ast
from .layout import CONVERSIONS, ENUM, FILE, SCALARS, SQUARE_ROOT, UNIT
from .source import SYSTEM, Diagnostic, package

_UNIQUE = re.compile(rf'([A-Za-z_0-9]+)@([0-9]+|{SYSTEM})')
# What the module system has. Its unique names have the name of the module behind them.
STOP, EXPECT = f'stop@{SYSTEM}', f'expect@{SYSTEM}'
READ, WRITE = f'read@{SYSTEM}', f'write@{SYSTEM}'
IS_OPEN, PROBLEM = f'is_open@{SYSTEM}', f'problem@{SYSTEM}'
# The functions that open a file, by the number that the IR has for them.
OPENING = (f'open@{SYSTEM}', f'create@{SYSTEM}')
# The functions that give a file which is open from the start, in the order of their numbers in the system.
STANDARD = tuple(f'{name}@{SYSTEM}' for name in ('input', 'output', 'errors'))
SYSTEM_NAMES = {name.split('@')[0]: name for name in (STOP, EXPECT, FILE, *STANDARD, READ, WRITE, *OPENING, IS_OPEN, PROBLEM)}


def unique(name, number):
    return f'{name}@{number}' if number else name


def plain(name):
    """The name as it is written in its file."""
    return name.split('@')[0]


def in_c(name):
    """The name as a part of names in C. There a number cannot come first in any other one."""
    name, _, number = name.partition('@')
    return f'{number}_{name}' if number else name


def reader(source, names):
    """Makes text for people of text with unique names. A file is mentioned only if several define the name."""
    seen, several = {}, set()
    for name in names:
        if seen.setdefault(plain(name), name) != name:
            several.add(plain(name))

    def show(match):
        name, number = match.groups()
        return f'{name} of {SYSTEM if number == SYSTEM else source.files[int(number)].name}' if name in several else name
    kind = re.compile(ENUM + r'(?=[A-Za-z_])')
    return lambda text: _UNIQUE.sub(show, kind.sub('', text))


def declarations(program):
    return program.externs + program.structs + program.enums + program.functions


def names(program):
    """Every name for a reader: what the files declare, and what they take from the module system."""
    taken = [name.name for item in program.imports if item.path == SYSTEM for name in item.names]
    return [item.name for item in declarations(program)] + [SYSTEM_NAMES[name] for name in taken if name in SYSTEM_NAMES]


def resolve(program):
    """Make the names in the tree unique. Returns the errors, and the names of which something was already reported."""
    source = program.source
    if len(source.files) == 1 and not program.imports:
        return [], set()
    return _Resolver(program).run()


class _Resolver:
    def __init__(self, program):
        self.program, self.source = program, program.source
        self.errors, self.unknown = [], set()
        count = len(self.source.files)
        # For each file: its imports, the first declaration of each name, and what each name means.
        self.imports = [[] for _ in range(count)]
        self.declared = [{} for _ in range(count)]
        self.meanings = [{} for _ in range(count)]

    def fail(self, code, span, message, *notes):
        self.errors.append(Diagnostic(self.source, code, span, message, notes))

    def number(self, node):
        return self.source.number(node.span.start)

    def run(self):
        for item in self.program.imports:
            self.imports[self.number(item)].append(item)
        for item in sorted(declarations(self.program), key=lambda item: item.span.start):
            number = self.number(item)
            self.declared[number].setdefault(item.name, item)
            self.meanings[number][item.name] = unique(item.name, number)
            if number and item.name == 'main' and isinstance(item, ast.Function):
                self.fail('E0204', item.name_span, 'only the first file has a main function, remove this one or give it another name')
            if number and isinstance(item, ast.Extern) and package(self.source.files[number].name):
                self.fail('E0506', item.name_span, f'a package cannot call C, so {item.name} cannot be declared here')
        self.circles()
        for number, imports in enumerate(self.imports):
            places = {}
            for item in imports:
                if self.source.clash(number, item.path):
                    self.fail('E0505', item.path_span, f'{item.path} is in the library and in packages, give the package another name')
                elif item.path != SYSTEM and self.source.target(number, item.path) is None:
                    self.fail('E0500', item.path_span, self.source.missing(number, item.path))
                for name in item.names:
                    self.take(number, item.path, name, places)
        for item in self.program.structs + self.program.enums + self.program.functions:
            if item.public:
                self.public(item)
        self.rename()
        return self.errors, self.unknown

    def circles(self):
        """Report every import that closes a circle. Without recursion, because a chain of files can be long."""
        done, opened = set(), []
        for root in range(len(self.imports)):
            stack = [] if root in done else [(root, iter(self.imports[root]))]
            opened = [root]
            while stack:
                number, rest = stack[-1]
                item = next(rest, None)
                if item is None:
                    done.add(number)
                    opened.pop()
                    stack.pop()
                    continue
                target = self.source.target(number, item.path)
                if target in opened:
                    circle = [self.source.files[n].name for n in opened[opened.index(target):] + [target]]
                    self.fail('E0501', item.path_span, f'{circle[0]} imports itself' if len(circle) == 2 else
                              'files import each other in a circle: ' + ', '.join(circle))
                elif target is not None and target not in done:
                    opened.append(target)
                    stack.append((target, iter(self.imports[target])))

    def take(self, number, path, name, places):
        """Give one imported name its meaning. places has the names imported before it, and where."""
        local, span = (name.alias, name.alias_span) if name.alias else (name.name, name.name_span)
        target = self.source.target(number, path)
        item = None if target is None else self.wanted(target, path, name)
        found = self.built_in(name) if path == SYSTEM else item and unique(item.name, target)
        if local in CONVERSIONS or (isinstance(item, (ast.Struct, ast.Enum)) or found == FILE) and (local in SCALARS or local == UNIT):
            self.fail('E0203', span, f'{local} is a built-in type')
            return
        if local == SQUARE_ROOT:
            self.fail('E0203', span, f'{local} is a built-in function')
            return
        earlier = self.declared[number].get(local)
        earlier = earlier.name_span if earlier else places.get(local)
        places.setdefault(local, span)
        if earlier:
            self.fail('E0203', span, f'{local} is already used in this file, write as and another name after it',
                      (earlier, 'also defined here'))
        if earlier or not found:
            # A use may mean either one, or nothing that is known.
            self.unknown.add(self.meanings[number].setdefault(local, unique(local, number)))
        else:
            self.meanings[number][local] = found

    def built_in(self, name):
        """The unique name of something in the module system, or None after reporting that it is not there."""
        if name.name not in SYSTEM_NAMES:
            self.absent(SYSTEM, name, SYSTEM_NAMES)
        return SYSTEM_NAMES.get(name.name)

    def absent(self, path, name, others):
        near = nearest(name.name, others)
        self.fail('E0502', name.name_span, f'{path} has no function or type {name.name}' + (f', did you mean {near}?' if near else ''))

    def wanted(self, target, path, name):
        """The declaration that an import names, or None after reporting that there is none."""
        item = self.declared[target].get(name.name)
        if item is None:
            origin = next((other.path for other in self.imports[target] for taken in other.names
                           if (taken.alias or taken.name) == name.name and other.path != path), None)
            if origin:
                self.fail('E0502', name.name_span, f'{path} only imports {name.name}, import it from {origin}')
            else:
                self.absent(path, name, [n for n, item in self.declared[target].items() if _public(item)])
        elif not _public(item):
            hint = ('a C function is private to its file, write a pub fn that calls it' if isinstance(item, ast.Extern)
                    else 'only tests of its own file can call a test' if isinstance(item, ast.Function) and item.test
                    else 'write pub before it to let other files use it')
            self.fail('E0503', name.name_span, f'{name.name} is private to {path}', (item.name_span, hint))
        return item

    def public(self, item):
        """Other files have to be able to write the types of what they can use."""
        kind, seen = {ast.Struct: 'structure', ast.Enum: 'enumeration'}.get(type(item), 'function'), set()
        fields = [field for case in item.cases for field in case.fields] if kind == 'enumeration' else item.fields if kind == 'structure' else item.params
        types = [field.type for field in fields]
        for node in types + ([item.result] if kind == 'function' and item.result else []):
            while isinstance(node, ast.ArrayType):
                node = node.element
            inside = self.declared[self.number(item)].get(node.name)
            if isinstance(inside, (ast.Struct, ast.Enum)) and not inside.public and node.name not in seen:
                seen.add(node.name)
                self.fail('E0504', node.span, f'the public {kind} {item.name} mentions {node.name}, which is private',
                          (inside.name_span, 'write pub before it'))

    def rename(self):
        for item in declarations(self.program):
            built_in = item.name in SCALARS or item.name == UNIT if isinstance(item, (ast.Struct, ast.Enum)) else item.name in CONVERSIONS
            if not built_in and item.name != SQUARE_ROOT:
                item.name = unique(item.name, self.number(item))
        for node in self.program.references:
            if isinstance(node, ast.Field):
                number = self.number(node)
                node.owner = self.meanings[number].get(node.owner) or unique(node.owner, number)
                continue
            if node.name not in (SCALARS if isinstance(node, ast.Type) else (*CONVERSIONS, SQUARE_ROOT)):
                number = self.number(node)
                node.name = self.meanings[number].get(node.name) or unique(node.name, number)


def _public(item):
    return not isinstance(item, ast.Extern) and item.public


def nearest(name, others):
    """The name that needs the fewest letters added, removed or replaced, if they are few."""
    best, least = None, max(1, len(name) // 3) + 1
    for other in others:
        row = list(range(len(other) + 1))
        for n, letter in enumerate(name, 1):
            before, row[0] = row[0], n
            for m, wanted in enumerate(other, 1):
                before, row[m] = row[m], min(row[m] + 1, row[m - 1] + 1, before + (letter != wanted))
        if row[-1] < least:
            best, least = other, row[-1]
    return best
