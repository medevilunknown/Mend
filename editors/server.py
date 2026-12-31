"""A language server: errors while typing, and what a name is and where it comes from.

mendlang serve starts it. It speaks the Language Server Protocol over standard input and output, and uses the
compiler as it is. Every open file is checked as a program of its own, together with what it imports. Text that
is not saved yet counts, also in files that others import.
"""
from __future__ import annotations

import bisect
import json
import os
import queue
import re
import sys
import threading
import traceback
from pathlib import Path
from urllib.parse import unquote, urlsplit

from compiler import anvil, checker, effects, layout, modules, parsing, syntax
from compiler.layout import CONVERSIONS, FILE, SCALARS, UNIT, element_of
from compiler.lexer import KEYWORDS
from compiler.source import PACKAGES, SYSTEM, Diagnostic, Source, Span, _read

# Numbers of the protocol.
PARSE, INVALID, NO_METHOD, PARAMS, INTERNAL, EARLY = -32700, -32600, -32601, -32602, -32603, -32002
ERROR, FUNCTION, STRUCT, FIELD, ENUM, CASE = 1, 12, 23, 8, 10, 22
# Kinds of suggestions, which have other numbers.
CALLED, PART, VARIABLE, FILES, WORD, MADE, ONE_OF, CHOICE = 3, 5, 6, 9, 14, 22, 13, 20
CAPABILITIES = {'textDocumentSync': {'openClose': True, 'change': 1}, 'hoverProvider': True, 'definitionProvider': True,
                'referencesProvider': True, 'documentSymbolProvider': True, 'completionProvider': {'triggerCharacters': ['.']}}


# Stands for the word at the cursor in a copy of the text, and what can complete the code around it.
HERE = 'here_'
ENDINGS = ('', '()', ' = 0', ': 0', ' { }')
# Words at the start of a statement or a value. The others belong to declarations.
WORDS = sorted(KEYWORDS - {'fn', 'struct', 'enum', 'import', 'pub'})
CLOSING = {'(': ')', '[': ']', '{': '}'}


class Refused(Exception):
    """The answer to a request that is an error."""


class Text:
    """Positions in one file as editors count them: lines from 0, and columns in UTF-16 code units."""

    def __init__(self, text):
        self.text = text
        self.lines = [0] + [end.end() for end in re.finditer(r'\r\n|\n|\r', text)]

    def position(self, offset):
        line = bisect.bisect_right(self.lines, offset) - 1
        return {'line': line, 'character': _units(self.text[self.lines[line]:offset])}

    def offset(self, line, column):
        """The nearest offset. Editors can ask for a column after the end of a line."""
        if line >= len(self.lines):
            return len(self.text)
        at = self.lines[line]
        end = self.lines[line + 1] - 1 if line + 1 < len(self.lines) else len(self.text)
        while at < end and column > 0:
            column -= _units(self.text[at])
            at += 1
        return at


def _units(text):
    return len(text) + sum(letter > '\uffff' for letter in text)


class Program:
    """An open file with everything it imports."""

    def __init__(self, server, uri, text=None):
        """With a text, that one stands for the text of the file, and the contracts are not checked."""
        self.server, self.path = server, server.paths[uri]
        self.asked = set()      # the files it depends on, also those that do not exist
        self.source = self.tree = self.module = self.uses = self.everywhere = self.found = None
        self.texts, self.errors, self.uris = {}, [], {0: uri}
        try:
            self.tree = self.parse(server.open[uri] if text is None else text)
            self.source = self.tree.source
            checker.check(self.tree, library=True)
            if text is not None:
                return
            _, self.module = anvil.unchecked(self.tree)
            effects.enforce(self.tree, self.module)
        except Diagnostic as error:
            self.source, self.errors = error.source, error.errors
        except Exception:
            # A mistake in the compiler. The editor keeps working.
            traceback.print_exc()

    def parse(self, text):
        """An imported file writes its paths from the folder of the main file, which is its own folder or one above."""
        data = text.encode('utf8', 'surrogatepass')
        if self.path is None:
            return parsing.parse(Source('untitled.mend', data, self.read, self.server.library))
        first = None
        for folder in self.folders():
            tree = parsing.parse(Source(str(folder / self.path.name), data, self.read, self.server.library))
            first = first or tree
            if all(self.settled(tree.source, item) for item in tree.imports):
                return tree
        return first

    @staticmethod
    def settled(source, item):
        """Whether another folder would not give this import a better meaning."""
        number = source.number(item.span.start)
        return item.path == SYSTEM or source.target(number, item.path) is not None or source.clash(number, item.path)

    def packages(self):
        """The names of the packages that this file can import."""
        folders = [] if self.path is None else self.folders()
        found = {path.stem for folder in folders for path in (folder / PACKAGES).glob('*/*.mend') if path.stem == path.parent.name}
        return found - {self.tree.source.own}

    def folders(self):
        yield self.path.parent
        for root in self.server.roots:
            if root in self.path.parents:
                yield from (folder for folder in self.path.parents if folder != self.path.parent and (folder == root or root in folder.parents))

    def read(self, folder, name):
        path = Path(folder) / name
        if self.path is None and Path(folder) != self.server.library:
            return None
        self.asked.add(path)
        uri = self.server.uri(path)
        return self.server.open[uri].encode('utf8', 'surrogatepass') if uri in self.server.open else _read(folder, name)

    def uri(self, number):
        if number not in self.uris:
            self.uris[number] = self.server.uri(Path(self.source.files[number].path))
        return self.uris[number]

    def text(self, number):
        if number not in self.texts:
            start, end = self.source.extent(number)
            self.texts[number] = Text(self.source.text[start:end])
        return self.texts[number]

    def place(self, span):
        number = self.source.number(span.start)
        start, text = self.source.starts[number], self.text(number)
        return {'uri': self.uri(number), 'range': {'start': text.position(span.start - start), 'end': text.position(span.end - start)}}

    def diagnostics(self):
        """The errors by file."""
        found = {}
        for error in self.errors:
            where = self.place(error.span)
            entry = {'range': where['range'], 'severity': ERROR, 'code': error.code, 'source': 'mend', 'message': error.message}
            if error.notes:
                entry['relatedInformation'] = [{'location': self.place(span), 'message': text} for span, text in error.notes]
            found.setdefault(where['uri'], []).append(entry)
        return found

    def use(self, line, column):
        """The name at a position and what it means, or None. The end of a name still belongs to it."""
        if self.tree is None:
            return None
        if self.uses is None:
            self.uses = Names(self.tree).uses
        at, near = self.text(0).offset(line, column), None
        for span, meaning in self.uses:
            if span.start <= at < span.end:
                return span, meaning
            if span.end == at:
                near = span, meaning
        return near

    def hover(self, line, column):
        use = self.use(line, column)
        if not use:
            return None
        text = self.describe(use[1])
        return text and {'contents': {'kind': 'markdown', 'value': text}, 'range': self.place(use[0])['range']}

    def definition(self, line, column):
        use = self.use(line, column)
        where = use and _declared(use[1])
        return where and self.place(where)

    def meaning(self, line, column):
        """What identifies the thing that is named at a position in every program: where it is declared, or its text if the compiler has it itself."""
        use = self.use(line, column)
        return use and self.identity(use[1])

    def identity(self, meaning):
        return meaning if isinstance(meaning, str) else self.place(_declared(meaning))

    def named(self, meaning, declaration):
        """The places in all files of the program that name it."""
        if self.tree is None:
            return []
        if self.everywhere is None:
            self.everywhere = Names(self.tree, everywhere=True).uses
        found = [self.place(span) for span, other in self.everywhere if self.identity(other) == meaning]
        return [where for where in found if declaration or where != meaning]

    def symbols(self):
        if self.tree is None:
            return None
        found = []
        for item in sorted(modules.declarations(self.tree), key=lambda item: item.span.start):
            if self.source.number(item.span.start) == 0:
                kind, inside = FUNCTION, []
                if isinstance(item, syntax.Struct):
                    kind = STRUCT
                    inside = self.fields(item)
                elif isinstance(item, syntax.Enum):
                    kind = ENUM
                    inside = [{'name': case.name, 'kind': CASE, **self.ranges(case.span, _name(case)), 'children': self.fields(case)} for case in item.cases]
                found.append({'name': modules.plain(item.name), 'kind': kind, **self.ranges(item.span, item.name_span), 'children': inside})
        return found

    def fields(self, item):
        """The symbols inside a structure or a case."""
        return [{'name': field.name, 'kind': FIELD, 'detail': self.written(field.type.span), **self.ranges(field.span, _name(field))}
                for field in item.fields]

    def ranges(self, whole, name):
        return {'range': self.place(whole)['range'], 'selectionRange': self.place(name)['range']}

    def written(self, span):
        return self.source.text[span.start:span.end].strip()

    def describe(self, meaning):
        """Markdown: the declaration as it is written, the comment above it, and the effects of a function."""
        if isinstance(meaning, Span):
            return None
        parts = [_code(self.declaration(meaning))]
        if isinstance(meaning, (syntax.Function, syntax.Struct, syntax.Enum, syntax.Case, syntax.Extern)):
            parts += [self.comment(meaning), self.effects(meaning)]
        return '\n\n'.join(part for part in parts if part)

    def declaration(self, meaning):
        if isinstance(meaning, str):
            return meaning
        if isinstance(meaning, checker.Binding):
            word = ('mut ' if meaning.mutable else 'move ' if meaning.taken else '') if meaning.param else 'let mut ' if meaning.mutable else 'let '
            return word + meaning.name + (f': {self.shown(meaning.ty)}' if meaning.ty else '')
        if isinstance(meaning, syntax.Case):
            enum = next(enum for enum in self.tree.enums if meaning in enum.cases)
            return f'{modules.plain(enum.name)}.{self.written(meaning.span)}'
        end = meaning.body.span.start if isinstance(meaning, syntax.Function) else meaning.span.end
        return self.written(Span(meaning.span.start, end))

    def suggestions(self):
        """What can stand in the place of HERE."""
        names = Names(self.tree)
        for node in names.nodes:
            if isinstance(node, syntax.Field) and node.name == HERE:
                enum = names.enum(node)
                return [self.item(case.name, case) for case in enum.cases] if enum else self.parts(names, node.base.ty)
            if isinstance(node, syntax.Match) and any(arm.name == HERE for arm in node.arms):
                given = [arm.name for arm in node.arms]
                return [self.item(case.name, case) for case in names.cases(node) if case.name not in given] + [_word('else')] * (node.otherwise is None)
            for arm in node.arms if isinstance(node, syntax.Match) else ():
                given = [part.name for part in arm.parts]
                if HERE in given:
                    case = names.case(names.cases(node), arm.name)
                    return [self.item(field.name, field) for field in (case.fields if case else ()) if field.name not in given]
            if isinstance(node, syntax.Make) and any(init.name == HERE for init in node.fields):
                given = [init.name for init in node.fields]
                if node.case is not None:
                    case = names.made(node)
                    return [self.item(field.name, field) for field in (case.fields if case else ()) if field.name not in given]
                return [item for item in self.parts(names, node.name) if item['label'] not in given]
            if isinstance(node, syntax.Call) and any(isinstance(arg, syntax.Name) and arg.name == HERE for arg in node.args) \
                    and isinstance(names.items.get(node.name), syntax.Struct):
                return self.parts(names, node.name)
            if isinstance(node, syntax.Import) and node.path == HERE:
                return [{'label': name, 'kind': FILES} for name in sorted({SYSTEM, *(path.stem for path in self.server.library.glob('*.mend')), *self.packages()})]
            if isinstance(node, syntax.Import) and any(name.name == HERE for name in node.names):
                return self.importable(names, node)
        for node in names.nodes:
            if isinstance(node, syntax.Type) and modules.plain(node.name) == HERE:
                return self.types(names) + [_word(name) for name in SCALARS]
        for node in names.nodes:
            if isinstance(node, (syntax.Name, syntax.Call, syntax.Make, syntax.Assign)) and modules.plain(node.name) == HERE:
                return self.values(names, node.span.start)
        return []

    def item(self, label, meaning):
        kind = VARIABLE if isinstance(meaning, checker.Binding) else MADE if isinstance(meaning, syntax.Struct) \
            else ONE_OF if isinstance(meaning, syntax.Enum) else CHOICE if isinstance(meaning, syntax.Case) else PART if isinstance(meaning, syntax.Param) else CALLED
        found = {'label': label, 'kind': kind, 'detail': self.declaration(meaning)}
        comment = self.comment(meaning) if kind in (CALLED, MADE, ONE_OF, CHOICE) and not isinstance(meaning, str) else ''
        return {**found, 'documentation': {'kind': 'markdown', 'value': comment}} if comment else found

    def parts(self, names, ty):
        """The fields of a type."""
        struct = names.items.get(ty)
        if isinstance(struct, syntax.Struct):
            return [self.item(field.name, field) for field in struct.fields]
        name = 'bytes' if ty == 'str' else 'len' if ty and element_of(ty) else None
        return [{'label': name, 'kind': PART, 'detail': PARTS[name]}] if name else []

    def importable(self, names, node):
        given = {name.name for name in node.names}
        if node.path == SYSTEM:
            found = [(name, BUILT_IN.get(unique, 'File')) for name, unique in modules.SYSTEM_NAMES.items()]
        else:
            number = self.source.target(0, node.path)
            found = [(modules.plain(item.name), item) for item in names.items.values()
                     if self.source.number(item.span.start) == number and not isinstance(item, syntax.Extern) and item.public]
        return [self.item(name, item) for name, item in found if name not in given]

    def types(self, names):
        return [self.item(name, item) for name, item in names.top() if isinstance(item, (syntax.Struct, syntax.Enum))] \
            + [_word(name) for name, item in names.top() if item == FILE]

    def values(self, names, at):
        found = {word: _word(word) for word in WORDS}
        found.update({name: _word(name) for name in CONVERSIONS})
        found['sqrt'] = self.item('sqrt', BUILT_IN['sqrt'])
        found.update({name: self.item(name, item) for name, item in names.top()
                      if item != FILE and not (isinstance(item, syntax.Function) and item.test)})
        found.update({binding.name: self.item(binding.name, binding) for binding in names.bindings(at)})
        return list(found.values())

    def shown(self, text):
        return modules.reader(self.source, modules.names(self.tree))(text)

    def comment(self, item):
        """The lines right above a declaration that have only a comment."""
        lines = self.source.text[self.source.file(item.span.start).start:item.span.start].split('\n')[:-1]
        found = []
        while lines and lines[-1].lstrip().startswith('//'):
            found.append(lines.pop().strip()[2:].strip())
        return '\n'.join(reversed(found))

    def effects(self, item):
        if self.module is None or not isinstance(item, syntax.Function):
            return None
        if self.found is None:
            self.found = effects.summarize(self.module)
        names = list(self.found.get(item.name, ()))
        if effects.UNKNOWN in names:
            names[names.index(effects.UNKNOWN)] = 'unknown, because it calls C'
        return 'Effects: ' + (', '.join(names) or 'none')


def _word(word):
    return {'label': word, 'kind': WORD}


def _code(text):
    return f'```mend\n{text}\n```'


def _name(declaration):
    """Where the name of a parameter, a field or a case is."""
    return Span(declaration.span.start, declaration.span.start + len(declaration.name))


def _declared(meaning):
    """Where that is, or None for what the compiler has itself."""
    if isinstance(meaning, str):
        return None
    if isinstance(meaning, (checker.Binding, Span)):
        return meaning if isinstance(meaning, Span) else meaning.span
    return _name(meaning) if isinstance(meaning, (syntax.Param, syntax.Case)) else meaning.name_span


def _built_in():
    """The functions of the compiler, by their unique name, as they could be written."""
    tables = {**{name: (((ty, ''),), result) for name, (ty, result) in checker.BUILT_IN.items()}, **checker.SYSTEM}
    found = {}
    for name, (params, result) in tables.items():
        given = ', '.join(f'{word} {modules.plain(ty)}'.strip() for ty, word in params)
        found[name] = f'fn {modules.plain(name)}({given})' + ('' if result == UNIT else f' -> {modules.plain(result)}')
    return found


BUILT_IN = _built_in()
PARTS = {'len': 'len: i64', 'bytes': 'bytes: [u8]'}


def attempts(text, at):
    """Copies of the text with HERE for the word at the cursor, which may be programs. The first ones keep the most."""
    start, end = at, at
    while start and (text[start - 1].isalnum() or text[start - 1] == '_'):
        start -= 1
    while end < len(text) and (text[end].isalnum() or text[end] == '_'):
        end += 1
    if text[start:start + 1].isdigit() or text[start - 1:start] == '.' and text[:start - 1][-1:].isdigit() and not _part(text[:start - 1]):
        return
    for ending in ENDINGS:
        yield text[:start] + HERE + ending + text[end:]
    opened = []
    for symbol in re.findall(r'//[^\n]*|"(?:[^"\\\n]|\\.)*"|[][(){}]', text[:start]):
        if symbol in CLOSING:
            opened.append(CLOSING[symbol])
        elif symbol in CLOSING.values() and opened:
            opened.pop()
    # The rest of the line is missing: close its brackets, and begin its block or give its value.
    line = []
    while opened[len(line):] and opened[-1 - len(line)] != '}':
        line.append(opened[-1 - len(line)])
    for ending in ('', ': 0'):
        for after in ('', ' {', ' = 0'):
            yield text[:start] + HERE + ending + ''.join(line) + after + text[end:]
    # More is missing: leave out what follows, and close everything.
    for ending in ENDINGS:
        yield text[:start] + HERE + ending + ' ' + ' '.join(reversed(opened)) + '\n'
    # In the fields of a case, which are followed by a block.
    yield text[:start] + HERE + ''.join(line) + ' { } ' + ' '.join(reversed(opened[:len(opened) - len(line)])) + '\n'


def _part(text):
    """Whether the text ends in a name such as p1, and not in a number."""
    return re.search(r'[A-Za-z_][A-Za-z_0-9]*$', text)


class Names:
    """Every name in the first file, or in all files, with its meaning: a declaration, a binding, the start of a file as a span, or text for what is built in."""

    def __init__(self, tree, everywhere=False):
        self.source, self.tree, self.uses, self.nodes = tree.source, tree, [], []
        self.items = {}
        self.taken = {}     # the field of a case that a name in a match stands for, by its span
        for item in modules.declarations(tree):
            self.items.setdefault(item.name, item)
        # Without recursion, because a chain of statements can be long.
        left = [node for node in tree.imports + modules.declarations(tree) if everywhere or self.source.number(node.span.start) == 0]
        while left:
            node = left.pop()
            self.nodes.append(node)
            self.visit(node)
            for name, value in vars(node).items():
                if name not in ('ty', 'binding', 'types'):
                    left += [part for part in (value if isinstance(value, list) else [value]) if isinstance(part, syntax.Node)]

    def add(self, span, meaning):
        if meaning is not None:
            self.uses.append((span, meaning))

    def named(self, name):
        return self.items.get(name) or BUILT_IN.get(name)

    def top(self):
        """The names that the first file declares or imports, as it writes them, with their meaning."""
        found = {name: item for name, item in self.items.items() if self.source.number(item.span.start) == 0}
        for node in self.tree.imports:
            if self.source.number(node.span.start) == 0:
                number = self.source.target(0, node.path)
                for name in node.names:
                    unique = modules.SYSTEM_NAMES.get(name.name) if node.path == SYSTEM else number and modules.unique(name.name, number)
                    meaning = unique if unique == FILE else self.named(unique)
                    if meaning:
                        found[name.alias or name.name] = meaning
        return found.items()

    def bindings(self, at):
        """The parameters and variables that can be used at an offset, the outer ones first."""
        found = []
        for node in self.nodes:
            if isinstance(node, syntax.Function) and node.span.start <= at < node.span.end:
                found += [param.binding for param in node.params]
            elif isinstance(node, syntax.Block) and node.span.start <= at < node.span.end:
                found += [item.binding for item in node.statements if isinstance(item, syntax.Let) and item.span.end <= at]
            elif isinstance(node, syntax.Arm) and node.body.span.start <= at < node.body.span.end:
                found += [part.binding for part in node.parts]
        return sorted(filter(None, found), key=lambda binding: binding.span.start)

    def field(self, struct, name):
        struct = self.items.get(struct)
        return next((field for field in struct.fields if field.name == name), None) if isinstance(struct, syntax.Struct) else None

    def enum(self, node):
        """The enumeration in front of the dot of State.start, or None if it is something else."""
        found = self.items.get(node.owner) if isinstance(node.base, syntax.Name) and node.base.binding is None else None
        return found if isinstance(found, syntax.Enum) else None

    def cases(self, match):
        ty = match.value.ty
        enum = self.items.get(ty[len(layout.ENUM):] if layout.is_enum(ty) else ty)
        return enum.cases if isinstance(enum, syntax.Enum) else []

    def case(self, cases, name):
        return next((case for case in cases if case.name == name), None)

    def made(self, node):
        """The case of a new value such as Found.at(place: 1)."""
        enum = self.items.get(node.name)
        return self.case(enum.cases, node.case) if isinstance(enum, syntax.Enum) else None

    def visit(self, node):
        if isinstance(node, syntax.Name):
            self.add(node.span, node.binding)
        elif isinstance(node, (syntax.Let, syntax.Assign)):
            self.add(node.name_span, node.binding)
        elif isinstance(node, syntax.Param):
            self.add(_name(node), node.binding or node)
        elif isinstance(node, syntax.Type):
            self.add(node.span, self.named(node.name))
        elif isinstance(node, (syntax.Call, syntax.Function, syntax.Struct, syntax.Enum, syntax.Extern)):
            self.add(node.name_span, self.named(node.name))
        elif isinstance(node, syntax.Make):
            self.add(node.name_span, self.named(node.name))
            case = self.made(node) if node.case is not None else None
            if case:
                self.add(node.case_span, case)
            for init in node.fields:
                found = next((field for field in case.fields if field.name == init.name), None) if case else self.field(node.name, init.name)
                self.add(init.name_span, found)
        elif isinstance(node, syntax.Case):
            self.add(_name(node), node)
        elif isinstance(node, syntax.Part):
            # It is a new variable, and it names the field.
            self.add(node.span, node.binding)
            self.add(node.span, self.taken.get(node.span))
        elif isinstance(node, syntax.Match):
            for arm in node.arms:
                case = self.case(self.cases(node), arm.name)
                self.add(arm.name_span, case)
                self.taken.update((part.span, field) for part in arm.parts for field in (case.fields if case else ()) if field.name == part.name)
        elif isinstance(node, syntax.Field) and self.enum(node):
            enum = self.enum(node)
            self.add(node.base.span, enum)
            self.add(node.name_span, self.case(enum.cases, node.name))
        elif isinstance(node, syntax.Field) and node.ty:
            self.add(node.name_span, self.field(node.base.ty, node.name) or PARTS.get(node.name))
        elif isinstance(node, syntax.Import):
            self.imported(node)

    def imported(self, node):
        number = self.source.target(self.source.number(node.span.start), node.path)
        if number is not None:
            start = self.source.starts[number]
            self.add(node.path_span, Span(start, start))
        for name in node.names:
            if node.path == SYSTEM:
                meaning = BUILT_IN.get(modules.SYSTEM_NAMES.get(name.name))
            else:
                meaning = None if number is None else self.items.get(modules.unique(name.name, number))
            for span in (name.name_span, name.alias_span):
                if span:
                    self.add(span, meaning)


class Server:
    def __init__(self, output, library):
        self.output, self.library = output, library
        self.roots, self.started, self.stopped = [], False, False
        # By URI: the text of each open file, its version and path, and its program.
        self.open, self.versions, self.paths, self.programs = {}, {}, {}, {}
        self.uris = {}              # the URI that the editor uses, by path
        self.waiting = set()        # open files to check again
        self.shown = {}             # by open file, the errors its program has in each file
        self.stale = set()          # files whose errors have to be sent, also if none are left

    def uri(self, path):
        return self.uris.get(path) or path.as_uri()

    def send(self, message):
        data = json.dumps({'jsonrpc': '2.0', **message}, ensure_ascii=False).encode('utf8', 'backslashreplace')
        self.output.write(b'Content-Length: %d\r\n\r\n' % len(data) + data)
        self.output.flush()

    def refuse(self, number, code, text):
        self.send({'id': number, 'error': {'code': code, 'message': text}})

    def run(self, inbox):
        """Handle messages until the end and return the status. While more of them wait, nothing is checked."""
        while True:
            message = inbox.get()
            if message is None or isinstance(message, dict) and message.get('method') == 'exit':
                return 0 if self.stopped else 1
            self.handle(message)
            if inbox.empty():
                self.refresh()

    def handle(self, message):
        if isinstance(message, ValueError):
            return self.refuse(None, PARSE, 'the message is not JSON')
        if not isinstance(message, dict) or not isinstance(message.get('method'), str):
            # An answer needs no answer. The server asks nothing.
            answer = isinstance(message, dict) and ('result' in message or 'error' in message)
            return None if answer else self.refuse(None, INVALID, 'the message has no method')
        method, params, request = message['method'], message.get('params'), 'id' in message
        action = REQUESTS.get(method) if request else NOTIFICATIONS.get(method)
        try:
            if request and self.stopped:
                raise Refused(INVALID, 'the server is shutting down')
            if not self.started and method != 'initialize':
                raise Refused(EARLY, 'the first request is initialize')
            if action is None:
                raise Refused(NO_METHOD, f'there is no {method} here')
            result = action(self, params)
        except Refused as error:
            if request:
                self.refuse(message['id'], *error.args)
        except Exception:
            traceback.print_exc()
            if request:
                self.refuse(message['id'], INTERNAL, 'the server made a mistake')
        else:
            if request:
                self.send({'id': message['id'], 'result': result})

    def initialize(self, params):
        params = params if isinstance(params, dict) else {}
        folders = [folder['uri'] for folder in params.get('workspaceFolders') or []] or [params.get('rootUri')]
        self.roots = [path for path in map(_path, filter(None, folders)) if path]
        self.started = True
        return {'capabilities': CAPABILITIES, 'serverInfo': {'name': 'mend'}}

    def shutdown(self, params):
        self.stopped = True

    def opened(self, params):
        document = _get(params, 'textDocument', dict)
        uri = _get(document, 'uri', str)
        path = self.paths[uri] = _path(uri)
        if path:
            self.uris[path] = uri
        self.update(uri, _get(document, 'text', str), _get(document, 'version', int))

    def changed(self, params):
        document, changes = _get(params, 'textDocument', dict), _get(params, 'contentChanges', list)
        uri = _get(document, 'uri', str)
        if uri in self.open and changes:
            self.update(uri, _get(changes[-1], 'text', str), _get(document, 'version', int))

    def update(self, uri, text, version):
        self.open[uri], self.versions[uri] = text, version
        self.waiting.add(uri)
        self.depending(self.paths[uri])

    def closed(self, params):
        uri = _get(_get(params, 'textDocument', dict), 'uri', str)
        if uri in self.open:
            for table in (self.open, self.versions, self.programs):
                table.pop(uri, None)
            path = self.paths.pop(uri)
            self.uris.pop(path, None)
            self.waiting.discard(uri)
            self.stale |= {uri, *self.shown.pop(uri, ())}
            self.depending(path)

    def on_disk(self, params):
        for change in _get(params, 'changes', list):
            self.depending(_path(_get(change, 'uri', str)))

    def depending(self, path):
        """Check the programs again that have this file, or that looked for it."""
        self.waiting |= {uri for uri, program in self.programs.items() if path in program.asked}

    def refresh(self):
        """Check what changed and send the errors."""
        for uri in sorted(self.waiting):
            program = self.programs[uri] = Program(self, uri)
            before, self.shown[uri] = self.shown.get(uri, {}), program.diagnostics()
            self.stale |= {uri, *before, *self.shown[uri]}
        self.waiting.clear()
        for uri in sorted(self.stale):
            found = []
            for program in self.shown.values():
                found += [error for error in program.get(uri, ()) if error not in found]
            version = {'version': self.versions[uri]} if uri in self.versions else {}
            self.send({'method': 'textDocument/publishDiagnostics', 'params': {'uri': uri, **version, 'diagnostics': found}})
        self.stale.clear()

    def program(self, params):
        uri = _get(_get(params, 'textDocument', dict), 'uri', str)
        self.refresh()
        return self.programs.get(uri)

    def at(self, params):
        where = _get(params, 'position', dict)
        return self.program(params), _get(where, 'line', int), _get(where, 'character', int)

    def hover(self, params):
        program, line, column = self.at(params)
        return program and program.hover(line, column)

    def definition(self, params):
        program, line, column = self.at(params)
        return program and program.definition(line, column)

    def references(self, params):
        program, line, column = self.at(params)
        meaning = program and program.meaning(line, column)
        if not meaning:
            return None
        context = params.get('context')
        declaration = not isinstance(context, dict) or context.get('includeDeclaration') is not False
        # Files that no open file imports are not known.
        found = {}
        for other in self.programs.values():
            for where in other.named(meaning, declaration):
                start = where['range']['start']
                found[where['uri'], start['line'], start['character']] = where
        return [found[key] for key in sorted(found)]

    def completion(self, params):
        program, line, column = self.at(params)
        if program is None:
            return None
        uri = _get(_get(params, 'textDocument', dict), 'uri', str)
        text = self.open[uri]
        for attempt in attempts(text, Text(text).offset(line, column)):
            finished = Program(self, uri, attempt)
            if finished.tree is not None:
                return finished.suggestions()
        return []

    def symbols(self, params):
        program = self.program(params)
        return program and program.symbols()


REQUESTS = {'initialize': Server.initialize, 'shutdown': Server.shutdown, 'textDocument/hover': Server.hover,
            'textDocument/definition': Server.definition, 'textDocument/references': Server.references, 'textDocument/documentSymbol': Server.symbols,
            'textDocument/completion': Server.completion}
NOTIFICATIONS = {'textDocument/didOpen': Server.opened, 'textDocument/didChange': Server.changed,
                 'textDocument/didClose': Server.closed, 'workspace/didChangeWatchedFiles': Server.on_disk}


def _get(params, name, kind):
    value = params.get(name) if isinstance(params, dict) else None
    if not isinstance(value, kind):
        raise Refused(PARAMS, f'{name} is missing')
    return value


def _path(uri):
    """The path of a file, or None for text that is not in one."""
    parts = urlsplit(uri)
    path = unquote(parts.path)
    return Path(os.path.normpath(path)) if parts.scheme == 'file' and path.startswith('/') else None


def receive(stream, inbox):
    """Put every message into the inbox, a ValueError for one that is not JSON, and None at the end."""
    try:
        while True:
            size = None
            while True:
                line = stream.readline()
                if not line:
                    return
                name, _, value = line.partition(b':')
                if name.strip().lower() == b'content-length':
                    size = int(value)
                if not line.strip():
                    break
            data = stream.read(size)
            if len(data) < size:
                return
            try:
                inbox.put(json.loads(data.decode('utf8')))
            except ValueError as error:
                inbox.put(error)
    except (ValueError, TypeError):
        # Without its length, nothing says where the next message starts.
        print('mendlang: a message without a correct Content-Length', file=sys.stderr)
    finally:
        inbox.put(None)


def serve(library):
    """Speak with one editor until it ends the connection. Returns the exit status."""
    inbox, output = queue.Queue(), sys.stdout.buffer
    # Anything printed by mistake must not end up between the messages.
    sys.stdout = sys.stderr
    # Not sys.stdin: Python wants to close that at the end, while the thread may still be waiting for it.
    threading.Thread(target=receive, args=(open(0, 'rb', closefd=False), inbox), daemon=True).start()
    try:
        return Server(output, library).run(inbox)
    except BrokenPipeError:
        return 1
