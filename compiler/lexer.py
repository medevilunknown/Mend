"""Convert source text to tokens with spans."""
from __future__ import annotations

import re
from typing import Any, NamedTuple

from .source import Diagnostic, Span

KEYWORDS = frozenset(('fn', 'let', 'mut', 'print', 'if', 'else', 'while', 'return', 'true', 'false',
                      'struct', 'new', 'move', 'import', 'pub', 'enum', 'match'))
INT_MAX = 2 ** 63 - 1

_TOKEN = re.compile(r'''
    (?P<skip>(?:[ \t\r\n]+|//[^\n]*)+)
  | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<float>[0-9][A-Za-z_0-9]*\.[0-9][A-Za-z_0-9]*(?:(?<=[eE])[+-][0-9][A-Za-z_0-9]*)?)
  | (?P<int>[0-9][A-Za-z_0-9]*)
  | (?P<string>")
  | (?P<symbol>->|==|!=|<=|>=|&&|\|\||[-+*/%<>!=(){}\[\],:.@])
''', re.VERBOSE)
_FLOAT = re.compile(r'(?:0|[1-9][0-9]*)\.[0-9]+(?:[eE][+-]?[0-9]+)?')
_CHUNK = re.compile(r'[^"\\\x00-\x1f]*')
_HEX4 = re.compile(r'[0-9A-Fa-f]{4}')
_ESCAPES = {'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t'}


class Token(NamedTuple):
    kind: str   # name, int, float, string, end, or the keyword or symbol itself
    value: Any
    span: Span


def tokenize(source, number=0):
    """The tokens of one file."""
    text, tokens = source.text, []
    at, end = source.extent(number)
    while at < end:
        match = _TOKEN.match(text, at, end)
        if not match:
            message = 'Mend has no semicolons, remove it' if text[at] == ';' else 'unexpected character'
            raise Diagnostic(source, 'E0001', Span(at, at + 1), message)
        kind, word, span = match.lastgroup, match.group(), Span(at, match.end())
        at = match.end()
        if kind == 'skip':
            continue
        if kind == 'name':
            tokens.append(Token(word if word in KEYWORDS else 'name', word, span))
        elif kind == 'symbol':
            tokens.append(Token(word, word, span))
        elif kind == 'float':
            tokens.append(Token('float', _fraction(source, word, span), span))
        elif kind == 'int':
            tokens.append(Token('int', _integer(source, word, span), span))
        else:
            value, at = _string(source, span.start)
            tokens.append(Token('string', value, Span(span.start, at)))
    tokens.append(Token('end', None, Span(at, at)))
    return tokens


def _integer(source, word, span):
    if not word.isdigit():
        raise Diagnostic(source, 'E0003', span, 'invalid integer literal')
    if len(word) > 1 and word[0] == '0':
        raise Diagnostic(source, 'E0003', span, 'integer literal has a leading zero')
    # 2**63 is allowed through so the parser can accept it directly after a minus sign.
    if len(word) > 19 or int(word) > INT_MAX + 1:
        raise Diagnostic(source, 'E0003', span, 'integer literal does not fit in i64')
    return int(word)


def _fraction(source, word, span):
    if not _FLOAT.fullmatch(word):
        raise Diagnostic(source, 'E0003', span, 'invalid number literal, write it like 0.5 or 1.5e-7')
    value = float(word)
    if value == float('inf'):
        raise Diagnostic(source, 'E0003', span, 'number literal does not fit in f64')
    return value


def _string(source, start):
    text, at, parts = source.text, start + 1, []

    def bad(begin, end, message):
        raise Diagnostic(source, 'E0002', Span(begin, min(end, len(text))), message)

    def unit(begin):
        match = _HEX4.match(text, begin + 2)
        if not match:
            bad(begin, begin + 2, 'expected four hexadecimal digits after \\u')
        return int(match.group(), 16)

    while True:
        chunk = _CHUNK.match(text, at)
        parts.append(chunk.group())
        at = chunk.end()
        if at == len(text) or text[at] == '\n':
            bad(start, start + 1, 'unterminated string literal')
        if text[at] == '"':
            return ''.join(parts), at + 1
        if text[at] != '\\':
            bad(at, at + 1, 'control character in string literal, use an escape')
        escape = text[at + 1:at + 2]
        if escape in _ESCAPES and escape:
            parts.append(_ESCAPES[escape])
            at += 2
        elif escape == 'u':
            begin, code = at, unit(at)
            at += 6
            if 0xD800 <= code < 0xDC00 and text.startswith('\\u', at):
                low = unit(at)
                if 0xDC00 <= low < 0xE000:
                    code = 0x10000 + ((code - 0xD800) << 10) + low - 0xDC00
                    at += 6
            if 0xD800 <= code < 0xE000:
                bad(begin, begin + 6, 'unpaired surrogate escape')
            parts.append(chr(code))
        else:
            bad(at, at + 1, 'unknown escape sequence')
