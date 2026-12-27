"""Source text, spans and diagnostics."""
from __future__ import annotations

import bisect
from typing import NamedTuple


class Span(NamedTuple):
    """Half-open range of character offsets. Dumps convert to UTF-8 byte offsets."""
    start: int
    end: int


# More would scroll the first ones away. JSON output lists every error.
MAX_SHOWN = 20


class Diagnostic(ValueError):
    """A rejected program. str() is line:column: message.

    Describes the first error. The checker can find more, which are in others.
    """

    def __init__(self, source, code, span, message, notes=()):
        self.source, self.code, self.span = source, code, span
        self.message, self.notes = message, notes
        self.others = []
        self.position = source.position(span.start)
        super().__init__('%d:%d: %s' % (*self.position, message))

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
            line, column = self.source.position(span.start)
            return {'message': message, 'line': line, 'column': column,
                    'span': self.source.byte_span(span)}
        return {'severity': 'error', 'code': self.code, **place(self.span, self.message),
                'notes': [place(span, text) for span, text in self.notes]}


class Source:
    def __init__(self, name, data):
        self.name = name
        try:
            self.text = data.decode('utf8')
        except UnicodeDecodeError as error:
            self.text = data[:error.start].decode('utf8')
            self._index()
            at = len(self.text)
            raise Diagnostic(self, 'E0004', Span(at, at), 'source is not valid UTF-8') from None
        self._index()

    def _index(self):
        self.lines = [0]
        find, at = self.text.find, 0
        while True:
            at = find('\n', at) + 1
            if not at:
                break
            self.lines.append(at)
        self.ascii = self.text.isascii()

    def position(self, offset):
        """One-based line and column. Columns count Unicode scalar values."""
        line = bisect.bisect_right(self.lines, offset)
        return line, offset - self.lines[line - 1] + 1

    def byte_span(self, span):
        if self.ascii:
            return [span.start, span.end]
        start = len(self.text[:span.start].encode('utf8'))
        return [start, start + len(self.text[span.start:span.end].encode('utf8'))]

    def quote(self, span, message):
        line, column = self.position(span.start)
        begin = self.lines[line - 1]
        text = self.text[begin:].split('\n', 1)[0].rstrip('\r')
        width = max(1, min(span.end, begin + len(text)) - span.start)
        # Reuse tabs so the caret lines up in a terminal.
        pad = ''.join('\t' if c == '\t' else ' ' for c in text[:column - 1])
        gutter = f'{line:>3} | '
        return (f'{self.name}:{line}:{column}: {message}\n{gutter}{text}\n'
                f'{" " * (len(gutter) - 2)}| {pad}{"^" * width}')
