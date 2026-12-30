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
    name: str    # as in an import: a path from the folder of the first file, or a name in the library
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
        self.add(Path(name).name, data, name)

    @classmethod
    def open(cls, path, library=None):
        """A program on disk. Its other files are found from the folder of the first one."""
        return cls(str(path), path.read_bytes(), _read, library)

    def request(self, name):
        """Add an imported file, unless it is here already or cannot be read."""
        if name == SYSTEM:
            return
        folder, path = (self.library, name + '.mend') if in_library(name) else (Path(self.name).parent, name)
        if self.read and folder is not None and all(file.name != name for file in self.files):
            data = self.read(folder, path)
            if data is not None:
                self.add(name, data, str(Path(folder) / path))

    def missing(self, name):
        """Why an imported file is not here."""
        if not in_library(name):
            return f'cannot read {name} in the folder of {self.files[0].name}'
        if self.library is None:
            return f'cannot import {name}, because there is no library'
        return f'cannot read {name}.mend in the library folder {self.library}, choose another one with --library'

    def add(self, name, data, path=None):
        """Put a file behind the others."""
        if self.files:
            self.text += '\n'
        start = len(self.text)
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
