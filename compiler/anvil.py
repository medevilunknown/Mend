"""Anvil bootstrap. Parse Mend to a sequence of constant UTF-8 prints."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def parse(source):
    """Resolve immutable bindings before lowering to an output-only IR."""
    tokens = re.finditer(r'//[^\n]*|\s+|"(?:[^"\\\n]|\\.)*"|[A-Za-z_]\w*|.', source)
    stream = iter((t.group(), t.start()) for t in tokens
                  if not t.group().isspace() and not t.group().startswith('//'))
    end = (None, len(source))

    def fail(pos, message):
        line = source.count('\n', 0, pos) + 1
        col = pos - source.rfind('\n', 0, pos)
        raise ValueError(f'{line}:{col}: {message}')

    def expect(expected):
        token, pos = next(stream, end)
        if token != expected:
            fail(pos, f'expected {expected or "end of file"}')

    def literal(token, pos):
        if token and token.startswith('"'):
            try:
                return json.loads(token).encode('utf8')
            except (ValueError, UnicodeError):
                pass
        fail(pos, 'expected a valid UTF-8 string literal')

    for token in ('fn', 'main', '(', ')', '{'):
        expect(token)
    names = {}
    prints = []
    while True:
        op, pos = next(stream, end)
        if op == '}':
            break
        if op == 'let':
            name, loc = next(stream, end)
            if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', name or '') or name in ('let', 'fn', 'print'):
                fail(loc, 'expected identifier')
            if name in names:
                fail(loc, f'duplicate binding {name}')
            expect('=')
            names[name] = literal(*next(stream, end))
        elif op == 'print':
            expect('(')
            arg, loc = next(stream, end)
            if arg in names:
                prints.append(names[arg])
            elif arg and arg.isidentifier():
                fail(loc, f'unknown binding {arg}')
            else:
                prints.append(literal(arg, loc))
            expect(')')
        else:
            fail(pos, 'expected let, print or closing brace')
    expect(None)
    return tuple(prints)


def emit_c(strings):
    lines = ['#include <stdio.h>', 'int main(void) {']
    for data in strings:
        # Fixed-width octal escapes keep input bytes out of C syntax.
        encoded = ''.join(f'\\{b:03o}' for b in data + b'\n')
        n = len(data) + 1
        lines.append(f'  if (fwrite("{encoded}", 1, {n}, stdout) != {n}) return 1;')
    return '\n'.join(lines + ['  return fflush(stdout) != 0;', '}'])


def compile_source(source):
    return emit_c(parse(source))


def main():
    parser = argparse.ArgumentParser(prog='anvil')
    parser.add_argument('action', choices=['check', 'build', 'run', 'emit-c'])
    parser.add_argument('file', type=Path)
    parser.add_argument('--cc', default=os.environ.get('CC', 'cc'),
                        help='C11 compiler executable, defaults to CC or cc')
    args = parser.parse_args()
    try:
        if args.file.suffix != '.mend':
            raise ValueError('expected a .mend file')
        ir = parse(args.file.read_text(encoding='utf8'))
        if args.action == 'check':
            return 0
        code = emit_c(ir)
        if args.action == 'emit-c':
            print(code)
            return 0
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'program'
            subprocess.run([args.cc, '-std=c11', '-x', 'c', '-', '-o', str(output)],
                           input=code.encode(), check=True)
            if args.action == 'run':
                return subprocess.run([str(output)]).returncode
            dest = Path('build') / args.file.stem
            dest.parent.mkdir(exist_ok=True)
            shutil.copy(output, dest)
            print(dest)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'{args.file}:{error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
