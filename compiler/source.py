"""Source text, spans and diagnostics."""
from __future__ import annotations

import bisect
import os
from pathlib import Path
from typing import NamedTuple


class Span(NamedTuple):
    """Half-open range of character offsets. Dumps convert to UTF-8 byte offsets."""
    start: int
    end: int


# The module that the compiler has itself. No file is read for it.
SYSTEM = 'system'
# The folder of the packages of a program, next to its first file.
PACKAGES = 'packages'

# More would scroll the first ones away. JSON output lists every error.
MAX_SHOWN = 20


class Diagnostic(ValueError):
    """A rejected program. str() is line:column: message, with the file in front if it is not the first.

    Describes the first error. The checker can find more, which are in others.
    """

    def __init__(self, source, code, span, message, notes=()):
        self.source, self.code, self.span = source, code, span
        self.message, self.notes = message, notes
        self.others = []
        self.position = source.position(span.start)
        super().__init__(f'{source.at(span.start)}: {message}')

    @property
    def errors(self):
        return [self, *self.others]

    def render(self):
        """Show every error, up to a limit."""
        parts = [error._quoted() for error in self.errors[:MAX_SHOWN]]
        hidden = len(self.errors) - len(parts)
        if hidden:
            parts.append(f'{hidden} more error' + 's' * (hidden > 1))
        return '\n\n'.join(parts)

    def _quoted(self):
        parts = [self.source.quote(self.span, f'error[{self.code}]: {self.message}')]
        parts += [self.source.quote(span, 'note: ' + text) for span, text in self.notes]
        return '\n'.join(parts)

    def to_json(self):
        return {'schema': 'anvil-diagnostic/1', 'file': self.source.name,
                'errors': [error._entry() for error in self.errors]}

    def _entry(self):
        def place(span, message):
            return {'message': message, **self.source.place(span)}
        return {'severity': 'error', 'code': self.code, **place(self.span, self.message),
                'notes': [place(span, text) for span, text in self.notes]}


class File(NamedTuple):
    name: str    # a path from the folder of the first file, or a name in the library
    path: str    # for the terminal and for tools, which can open it
    start: int   # offset of its first character
    before: int  # lines in the files before it


class Source:
    """The text of a program: one file after the other, with a line break between them.

    Offsets count through all files, so a span is enough to know the file. The first file has the main function.
    """

    def __init__(self, name, data, read=None, library=None):
        """read gives the bytes of a file, from its folder and its path there, or None. library is a folder.

        Without read, only files that were added can be imported.
        """
        self.name, self.read, self.library = name, read, library
        self.text, self.files, self.lines, self.starts = '', [], [], []
        self.numbers = {}   # of each file, by its name
        self.named = {}     # the name of the file for an import without quotes, or None
        self.clashes = set()
        self.folder = Path(name).parent
        # A package that is checked alone finds others around it. Its files have the names that it uses for them.
        whole = Path(os.path.abspath(self.folder))
        self.own = whole.name if whole.parent.name == PACKAGES else None
        self.around = whole.parent.parent
        self.roots = {}     # the folder that has the folder packages, for each package
        self.add(Path(name).name, data, name)

    @classmethod
    def open(cls, path, library=None):
        """A program on disk. Its other files are found from the folder of the first one."""
        return cls(str(path), path.read_bytes(), _read, library)

    def request(self, number, path):
        """Add the file that an import in this file means, unless it is here already or cannot be read."""
        if not in_library(path):
            name = self._inside(number) + path
            self._enter(self._first([(name, self.roots.get(package(name), self.folder), name)]))
        elif self._of_library(number):
            if path != SYSTEM:
                self._enter(self._first([(path, self.library, path + '.mend')]))
        elif path not in self.named:
            self.named[path] = self._choose(path)

    def _choose(self, name):
        """Find a name without quotes in the library or in the packages, but not in both."""
        found = self._first([(name, self.library, name + '.mend')]) if name != SYSTEM else (name, None, None)
        inside = f'{PACKAGES}/{name}/{name}.mend'
        places = [(inside, self.folder, inside)]
        if self.own:
            places.append((name + '.mend', self.folder, name + '.mend') if name == self.own else (inside, self.around, inside))
        other = self._first(places)
        if found and other:
            self.clashes.add(name)
            return None
        return self._enter(found or other)

    def _first(self, places):
        """The first of these files that is here or can be read: its name, its folder and its bytes."""
        for name, folder, path in places:
            if name in self.numbers:
                return name, folder, None
            data = self.read(folder, path) if self.read and folder is not None else None
            if data is not None:
                return name, folder, (data, str(Path(folder) / path))
        return None

    def _enter(self, found):
        """Add what _first found, and return its name."""
        if not found:
            return None
        name, folder, text = found
        if text:
            if package(name):
                self.roots[package(name)] = folder
            self.add(name, *text)
        return name

    def _of_library(self, number):
        """Whether a file is one of the library. The first one never counts as that."""
        return number > 0 and in_library(self.files[number].name)

    def _inside(self, number):
        """What the names of the files in the same package start with."""
        inside = number and package(self.files[number].name)
        return f'{PACKAGES}/{inside}/' if inside else ''

    def target(self, number, path):
        """The number of the file that an import in this file means, or None."""
        if not in_library(path):
            path = self._inside(number) + path
        elif not self._of_library(number):
            path = self.named.get(path)
        return self.numbers.get(path)

    def clash(self, number, name):
        """Whether an import in this file could mean the library or a package."""
        return name in self.clashes and not self._of_library(number)

    def missing(self, number, name):
        """Why an imported file is not here."""
        first = self.files[0].name
        if not in_library(name):
            inside = package(self.files[number].name)
            return f'cannot read {name} in the folder of ' + (f'{PACKAGES}/{inside}/{inside}.mend' if number and inside else first)
        library = 'there is no library' if self.library is None else f'the library folder {self.library} has no {name}.mend'
        if self._of_library(number):
            return f'cannot find {name}: {library}'
        return f'cannot find {name}: {library}, and the folder of {first} has no {PACKAGES}/{name}/{name}.mend'

    def add(self, name, data, path=None):
        """Put a file behind the others."""
        if self.files:
            self.text += '\n'
        start = len(self.text)
        self.numbers.setdefault(name, len(self.files))
        self.files.append(File(name, path or name, start, len(self.lines)))
        self.starts.append(start)
        try:
            self.text += data.decode('utf8')
        except UnicodeDecodeError as error:
            self.text += data[:error.start].decode('utf8')
            self._index(start)
            at = len(self.text)
            raise Diagnostic(self, 'E0004', Span(at, at), 'source is not valid UTF-8') from None
        self._index(start)

    def _index(self, start):
        self.lines.append(start)
        find, at = self.text.find, start
        while True:
            at = find('\n', at) + 1
            if not at:
                break
            self.lines.append(at)
        self.ascii = self.text.isascii()

    def extent(self, number):
        """Where a file starts and ends."""
        after = self.starts[number + 1:number + 2]
        return self.starts[number], after[0] - 1 if after else len(self.text)

    def number(self, offset):
        return bisect.bisect_right(self.starts, offset) - 1

    def file(self, offset):
        return self.files[self.number(offset)]

    def flat(self, offset):
        """One-based line and column. Lines count through all files, columns count Unicode scalar values."""
        line = bisect.bisect_right(self.lines, offset)
        return line, offset - self.lines[line - 1] + 1

    def position(self, offset):
        """One-based line and column in the file."""
        line, column = self.flat(offset)
        return line - self.file(offset).before, column

    def at(self, offset):
        """The position for people. Only other files than the first are named."""
        file, where = self.file(offset), '%d:%d' % self.position(offset)
        return f'{file.name}:{where}' if file.start else where

    def place(self, span):
        """The position for tools. The span counts bytes in the file."""
        file, (line, column) = self.file(span.start), self.position(span.start)
        first = self._bytes(file.start)
        found = {'line': line, 'column': column, 'span': [at - first for at in self.byte_span(span)]}
        return {**found, 'file': file.path} if file.start else found

    def parts(self):
        """For output with spans that count through all files: where each one starts, in bytes."""
        if len(self.files) == 1:
            return {}
        return {'files': [{'name': file.name, 'start': self._bytes(file.start)} for file in self.files]}

    def _bytes(self, offset):
        return offset if self.ascii else len(self.text[:offset].encode('utf8'))

    def byte_span(self, span):
        if self.ascii:
            return [span.start, span.end]
        start = self._bytes(span.start)
        return [start, start + len(self.text[span.start:span.end].encode('utf8'))]

    def quote(self, span, message):
        name, (line, column) = self.file(span.start).path, self.position(span.start)
        begin = span.start - column + 1
        text = self.text[begin:].split('\n', 1)[0].rstrip('\r')
        width = max(1, min(span.end, begin + len(text)) - span.start)
        # Reuse tabs so the caret lines up in a terminal.
        pad = ''.join('\t' if c == '\t' else ' ' for c in text[:column - 1])
        gutter = f'{line:>3} | '
        return (f'{name}:{line}:{column}: {message}\n{gutter}{text}\n'
                f'{" " * (len(gutter) - 2)}| {pad}{"^" * width}')


def in_library(name):
    """Whether an import means a file of the library. The paths of all others end in .mend."""
    return not name.endswith('.mend')


def package(name):
    """The package that a file belongs to, from the name of the file, or None."""
    return name.split('/')[1] if name.startswith(PACKAGES + '/') else None


def _read(folder, name):
    """The bytes of a file, or None. Letters have to match exactly, also on systems that ignore their case."""
    folder = Path(folder)
    try:
        for part in name.split('/'):
            if part not in os.listdir(folder):
                return None
            folder = folder / part
        return folder.read_bytes()
    except OSError:
        return None
