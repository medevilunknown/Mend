"""Mend experiment 002: find a hidden allocation and name the calls that lead to it.

A research prototype. It reads C through the LLVM IR that clang prints. It is
not part of Anvil and nothing in the Mend language enforces its verdicts.

    python3 effects.py                  check update.c alone
    python3 effects.py --with-vendor    also read the dependency's source
    python3 effects.py --compare        write results.csv: analysis, clang and measurement
"""
import argparse
import csv
import os
import platform
import re
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import NamedTuple, Optional

HERE = Path(__file__).resolve().parent
CONTRACTS = ('update_in_place', 'update_recursive', 'update_direct', 'update_smooth', 'update_wind',
             'update_clamp', 'update_callback', 'update_dead_buffer')

# Assumptions about code we cannot read: True allocates, False does not.
MODELS = {name: True for name in ('malloc', 'calloc', 'realloc', 'aligned_alloc', 'posix_memalign', 'strdup')}
MODELS.update({name: False for name in ('free', 'memcpy', 'memmove', 'memset', '__memcpy_chk', '__memset_chk')})


class Call(NamedTuple):
    callee: Optional[str]  # None for a call through a pointer
    file: str
    line: int


class Verdict(NamedTuple):
    status: str            # VERIFIED, TRUSTED, UNKNOWN or VIOLATED
    chain: tuple           # calls from the contract function to the cause


def check(root, calls, models=MODELS):
    """Decide whether root can reach an allocation. Breadth first, so chains are shortest.

    VERIFIED  every reachable function was read and none allocates
    TRUSTED   the same, but relying on a model for some external function
    UNKNOWN   something reachable could not be read and has no model
    VIOLATED  an allocator is reachable; the path may still never execute
    """
    queue, seen = deque([(root, ())]), {root}
    unknown, trusted = None, False
    if root not in calls:
        raise KeyError(root)
    while queue:
        name, chain = queue.popleft()
        for call in calls[name]:
            path = chain + (call,)
            if call.callee in calls:
                if call.callee not in seen:
                    seen.add(call.callee)
                    queue.append((call.callee, path))
            elif call.callee is not None and call.callee.startswith('llvm.'):
                continue  # compiler intrinsics, not calls to a library
            elif models.get(call.callee):
                return Verdict('VIOLATED', path)
            elif call.callee in models:
                trusted = True
            else:
                unknown = unknown or path
    if unknown:
        return Verdict('UNKNOWN', unknown)
    return Verdict('TRUSTED' if trusted else 'VERIFIED', ())


# Just enough of LLVM's textual IR for C input. A production tool would use its API.
DEFINE = re.compile(r'^define .*?@"?([\w.$]+)"?\(.*!dbg !(\d+)')
CALL = re.compile(r'\bcall\b[^@%]*(?:@"?([\w.$]+)"?|%[\w.]+)\(.*!dbg !(\d+)')
LOCATION = re.compile(r'^!(\d+) = !DILocation\(line: (\d+)')


def call_graph(sources, optimize='-O0'):
    """Read functions and their calls. Static functions with equal names would collide."""
    graph = {}
    for source in sources:
        text = subprocess.check_output(['clang', '-std=c11', optimize, '-g', '-S', '-emit-llvm',
                                        '-o', '-', str(source)], text=True)
        lines = dict(m.groups() for m in map(LOCATION.match, text.splitlines()) if m)
        current = None
        for row in text.splitlines():
            define = DEFINE.match(row)
            if define:
                current = graph.setdefault(define.group(1), [])
            elif row == '}':
                current = None
            elif current is not None and re.search(r'\b(call|invoke)\b', row):
                call = CALL.search(row)
                if not call:
                    raise ValueError('cannot read call: ' + row.strip())
                if not (call.group(1) or '').startswith('llvm.dbg.'):
                    current.append(Call(call.group(1), Path(source).name, int(lines[call.group(2)])))
    return graph


def explain(name, verdict):
    text = [f'{verdict.status:<9} {name}']
    for depth, call in enumerate(verdict.chain):
        callee = call.callee or 'a function pointer'
        text.append(f'{"  " * (depth + 1)}{call.file}:{call.line} calls {callee}')
    return '\n'.join(text)


def clang_verdicts():
    """Contract functions flagged by clang -Wfunction-effects, or None if unsupported."""
    probe = subprocess.run(['clang', '-Werror', '-Wfunction-effects', '-x', 'c', '-fsyntax-only', '-'],
                           input='void f(void) __attribute__((nonallocating));', text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if probe.returncode:
        return None
    done = subprocess.run(['clang', '-std=c11', '-Wfunction-effects', '-DCHECK_WITH_CLANG', '-fsyntax-only',
                           '-fno-color-diagnostics', 'update.c'], cwd=HERE, text=True, stderr=subprocess.PIPE)
    flagged = {int(n) for n in re.findall(r'update\.c:(\d+):\d+: warning', done.stderr)}
    result, current = {}, None
    for number, row in enumerate((HERE / 'update.c').read_text().splitlines(), 1):
        start = re.match(r'void (update_\w+)\(', row)
        current = start.group(1) if start else current
        if current:
            result[current] = result.get(current, False) or number in flagged
    return result


def measure(folder, optimize):
    """Count real allocations per call with a preloaded library."""
    mac = platform.system() == 'Darwin'
    library, program = folder / ('count.dylib' if mac else 'count.so'), folder / ('run' + optimize)
    subprocess.run(['clang', '-shared', '-fPIC', '-o', str(library), str(HERE / 'count.c')], check=True)
    subprocess.run(['clang', '-std=c11', optimize, *(str(HERE / f) for f in ('run.c', 'update.c', 'vendor.c')),
                    str(library), '-o', str(program)], check=True)
    preload = {'DYLD_INSERT_LIBRARIES' if mac else 'LD_PRELOAD': str(library)}
    out = subprocess.check_output([str(program)], env={**os.environ, **preload}, text=True)
    return {name: int(count) for name, count in map(str.split, out.splitlines())}


def compare():
    clang = clang_verdicts()
    with tempfile.TemporaryDirectory() as tmp:
        measured = {o: measure(Path(tmp), o) for o in ('-O0', '-O2')}
    graphs = {'source_only_O0': (['update.c'], '-O0'), 'source_only_O2': (['update.c'], '-O2'),
              'with_vendor_O0': (['update.c', 'vendor.c'], '-O0')}
    graphs = {k: call_graph([HERE / f for f in files], o) for k, (files, o) in graphs.items()}
    rows = []
    for case in measured['-O0']:
        name = case.split(':')[0]
        flagged = 'unavailable' if clang is None else 'warning' if clang[name] else 'no warning'
        rows.append([case, *(check(name, g).status for g in graphs.values()), flagged,
                     measured['-O0'][case], measured['-O2'][case]])
    return ['case', *graphs, 'clang_function_effects', 'allocations_O0', 'allocations_O2'], rows


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--with-vendor', action='store_true')
    cli.add_argument('--optimize', default='-O0', choices=['-O0', '-O2'])
    cli.add_argument('--compare', action='store_true')
    cli.add_argument('--out', type=Path, default=HERE / 'results.csv')
    args = cli.parse_args()
    if args.compare:
        header, rows = compare()
        with args.out.open('w', newline='') as out:
            csv.writer(out).writerows([header, *rows])
        for row in [header, *rows]:
            print(' | '.join(map(str, row)))
        return 0
    files = ['update.c'] + ['vendor.c'] * args.with_vendor
    graph = call_graph([HERE / f for f in files], args.optimize)
    verdicts = {name: check(name, graph) for name in CONTRACTS}
    print('\n'.join(explain(*item) for item in verdicts.items()))
    return int(any(v.status in ('VIOLATED', 'UNKNOWN') for v in verdicts.values()))


if __name__ == '__main__':
    sys.exit(main())
