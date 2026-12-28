"""Make the same four mistakes in Mend, C, Rust and Python, and record what happens.

    python3 bench/mistakes.py --out bench/results/NAME.json

Every program prints "before", makes one mistake and prints what it got. The
mistake depends on the number of command line arguments or on a loop, so a
compiler cannot see it coming. Needs a C compiler. Rust is skipped without rustc.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from mendbench import FLAGS, RUST, cpu_name, first_line  # noqa: E402

MEND = {
    'overflow': 'fn main() { print("before") let mut n = 9223372036854775806 let mut i = 0\n'
                'while i < 3 { n = n + 1 i = i + 1 }\nprint(n) }',
    'division': 'fn main() { print("before") let mut n = 3 let mut i = 0\n'
                'while i < 3 { n = n - 1 i = i + 1 }\nprint(10 / n) }',
    'index': 'fn main() { print("before") let list = [1, 2, 3] let mut i = 0\n'
             'while i < 5 { i = i + 1 }\nprint(list[i]) }',
    'recursion': 'fn down(n: i64) -> i64 { return down(n + 1) + 1 }\nfn main() { print("before")\nprint(down(0)) }',
}
C_START = ('#include <stdint.h>\n#include <stdio.h>\n'
           'static int64_t down(volatile int64_t n) { return down(n + 1) + n; }\n'
           'int main(int argc, char **argv) { (void)argv; (void)down; puts("before"); fflush(stdout);\n')
C = {
    'overflow': 'int64_t n = INT64_MAX - 1; n += argc + 1; printf("%lld\\n", (long long)n); }',
    'division': 'int64_t n = argc - 1; printf("%lld\\n", (long long)(10 / n)); }',
    'index': 'int64_t list[3] = {1, 2, 3}; printf("%lld\\n", (long long)list[argc + 4]); }',
    'recursion': 'printf("%lld\\n", (long long)down(argc)); }',
}
RUST_START = ('use std::hint::black_box;\n#[allow(dead_code, unconditional_recursion)]\n'
              'fn down(n: i64) -> i64 { down(black_box(n).wrapping_add(1)).wrapping_add(n) }\n'
              'fn main() { println!("before"); let _argc = std::env::args().count() as i64;\n')
RUST_CODE = {
    'overflow': 'let n = i64::MAX - 1 + (_argc + 1); println!("{n}"); }',
    'division': 'println!("{}", 10 / (_argc - 1)); }',
    'index': 'let list = [1i64, 2, 3]; println!("{}", list[(_argc + 4) as usize]); }',
    'recursion': 'println!("{}", down(_argc)); }',
}
PYTHON_START = 'import sys\ndef down(n): return down(n + 1) + 1\nprint("before")\n'
PYTHON = {
    'overflow': 'print(2**63 - 2 + len(sys.argv) + 1)',
    'division': 'print(10 // (len(sys.argv) - 1))',
    'index': 'print([1, 2, 3][len(sys.argv) + 4])',
    'recursion': 'print(down(0))',
}
LANGUAGES = ('mend', 'c', 'rust-checked', 'rust', 'python')


def build(language, mistake, folder, cc):
    """Return the command that runs one program."""
    exe = folder / f'{language}-{mistake}'
    source = folder / f'{exe.name}.txt'
    if language == 'mend':
        source.write_text(MEND[mistake])
        source = source.rename(source.with_suffix('.mend'))
        code = subprocess.check_output([sys.executable, str(HERE.parent / 'compiler/anvil.py'), 'emit-c', str(source)])
        subprocess.run([cc, *FLAGS, '-x', 'c', '-', '-o', str(exe)], input=code, check=True)
    elif language == 'c':
        subprocess.run([cc, *FLAGS, '-w', '-x', 'c', '-', '-o', str(exe)],
                       input=(C_START + C[mistake]).encode(), check=True)
    elif language == 'python':
        source.write_text(PYTHON_START + PYTHON[mistake])
        return [sys.executable, '-I', '-S', str(source)]
    else:
        source.write_text(RUST_START + RUST_CODE[mistake])
        checks = '-Coverflow-checks=' + ('on' if language == 'rust-checked' else 'off')
        subprocess.run(['rustc', *RUST, checks, '--crate-name=mistake', str(source), '-o', str(exe)],
                       check=True, stderr=subprocess.DEVNULL)
    return [str(exe)]


def observe(language, mistake, folder, cc):
    command = build(language, mistake, folder, cc)
    done = subprocess.run(command, capture_output=True, timeout=60)
    lines = done.stdout.decode(errors='replace').splitlines()
    errors = done.stderr.decode(errors='replace').replace(str(folder) + os.sep, '').strip().splitlines()
    continued = len(lines) > 1
    # -N is death by signal N, which gives the reader nothing unless the program wrote something first.
    outcome = 'continued' if continued else 'stopped with a message' if errors else 'killed without a message'
    return {'language': language, 'mistake': mistake, 'outcome': outcome, 'status': done.returncode,
            'kept_output': lines[:1] == ['before'], 'result': lines[1] if continued else None,
            'message': errors if len(errors) < 4 else [errors[0], '...', errors[-1]]}


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--out', type=Path)
    cli.add_argument('--cc', default='cc')
    args = cli.parse_args()
    if args.out and args.out.exists():
        cli.error('results exist, choose a new name')
    rustc = first_line(['rustc', '--version'])
    languages = [n for n in LANGUAGES if rustc or not n.startswith('rust')]
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda pair: observe(*pair, Path(tmp), args.cc),
                             [(n, m) for m in MEND for n in languages]))
    for row in rows:
        print(f'{row["mistake"]:<10}{row["language"]:<14}{row["outcome"]:<26}status {row["status"]:<5}'
              f'{row["result"] or " / ".join(row["message"])}')
    if args.out:
        args.out.write_text(json.dumps({
            'schema': 'mend-mistakes/0', 'date': time.strftime('%Y-%m-%d'), 'flags': FLAGS, 'rust_flags': RUST,
            'host': {'system': platform.system(), 'machine': platform.machine(), 'cpu': cpu_name()},
            'tools': {'cc': first_line([args.cc, '--version']), 'rustc': rustc, 'python': platform.python_version()},
            'rows': rows}, indent=1) + '\n')


if __name__ == '__main__':
    main()
