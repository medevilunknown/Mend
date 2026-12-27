"""Anvil bootstrap compiler for Mend's first executable subset."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def compile_source(source):
    """Parse an entire program before emitting any executable code."""
    tokens = re.finditer(r'//[^\n]*|\s+|"(?:[^"\\\n]|\\.)*"|\w+|.', source)
    stream = iter((t.group(), t.start()) for t in tokens
                  if not t.group().isspace() and not t.group().startswith('//'))

    def expect(kind):
        token, pos = next(stream, (None, len(source)))
        if kind == 'literal' and token and token.startswith('"'):
            try:
                return json.loads(token).encode('utf8')
            except (ValueError, UnicodeError):
                pass
        elif token == kind:
            return
        line = source.count('\n', 0, pos) + 1
        col = pos - source.rfind('\n', 0, pos)
        raise ValueError(f'{line}:{col}: expected {kind or "end of file"}')

    for token in ('fn', 'main', '(', ')', '{'):
        expect(token)
    strings = []
    for token, pos in stream:
        if token == '}':
            break
        if token != 'print':
            raise ValueError(f'{source.count(chr(10),0,pos)+1}: expected print or closing brace')
        expect('(')
        strings.append(expect('literal'))
        expect(')')
    else:
        raise ValueError('missing closing brace')
    expect(None)
    lines = ['#include <stdio.h>', 'int main(void) {']
    for data in strings:
        # Fixed-width octal escapes keep input bytes out of C syntax.
        encoded = ''.join(f'\\{b:03o}' for b in data + b'\n')
        n = len(data) + 1
        lines.append(f'  if (fwrite("{encoded}", 1, {n}, stdout) != {n}) return 1;')
    return '\n'.join(lines + ['  return fflush(stdout) != 0;', '}'])


def main():
    parser = argparse.ArgumentParser(prog='anvil')
    parser.add_argument('action', choices=['check', 'build', 'run'])
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    try:
        if args.file.suffix != '.mend':
            raise ValueError('expected a .mend file')
        code = compile_source(args.file.read_text(encoding='utf8'))
        if args.action == 'check':
            return 0
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'program'
            subprocess.run(['cc', '-std=c11', '-x', 'c', '-', '-o', str(output)],
                           input=code.encode(), check=True)
            if args.action == 'run':
                return subprocess.run([str(output)]).returncode
            dest = Path('build') / args.file.stem
            dest.parent.mkdir(exist_ok=True)
            import shutil
            shutil.copy(output, dest)
            print(dest)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'{args.file}:{error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
