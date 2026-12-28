"""Time wc in Mend against the same program in other languages.

    python3 run.py my-results.csv

Languages whose compiler is missing are left out. Every program must print the same numbers.
Two extra rows show where the time goes: the C that Anvil writes with its checks taken out, which
is not something Mend offers, and the C program when the compiler may not handle several bytes at once.
"""
import csv
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANVIL = HERE.parent.parent / 'compiler/anvil.py'
RUNS = 11
MEGABYTES = 64


def text():
    """One megabyte of made-up words, the same on every computer, repeated."""
    rng = random.Random(1)
    out = bytearray()
    while len(out) < 1 << 20:
        out += bytes(rng.choices(b'abcdefghijklmnopqrstuvwxyz', k=rng.randint(1, 10)))
        out += rng.choice((b' ', b' ', b' ', b' ', b' ', b'\n', b'  ', b'\t'))
    return bytes(out[:1 << 20]) * MEGABYTES


def without_checks(code):
    """The C from Anvil without the tests for overflow and for an index out of range."""
    for name, result in ('add', '(int64_t)((uint64_t)a + (uint64_t)b)'), ('index', '(size_t)index'):
        code, count = re.subn(rf'(static inline \w+ anvil_{name}\([^)]*\) {{\n).*?\n}}\n', rf'\1  return {result};\n}}\n',
                              code, flags=re.S)
        if count != 1:
            sys.exit(f'cannot find anvil_{name} in the generated C')
    return code


def build(tmp):
    """The programs that can be built here, as (name, compiler version, command)."""
    others = HERE / 'others'
    cc = os.environ.get('CC', 'cc')
    subprocess.run([sys.executable, str(ANVIL), 'build', str(HERE / 'wc.mend'), '--with', str(HERE / 'input.c'),
                    '--cc', cc], cwd=tmp, check=True, stdout=subprocess.DEVNULL)
    version = subprocess.check_output([cc, '--version'], text=True).splitlines()[0]
    yield 'Mend', version, [str(tmp / 'build/wc')]
    subprocess.run([cc, '-std=c11', '-O2', str(others / 'wc.c'), '-o', str(tmp / 'c')], check=True)
    yield 'C', version, [str(tmp / 'c')]
    code = subprocess.check_output([sys.executable, str(ANVIL), 'emit-c', str(HERE / 'wc.mend')], text=True)
    subprocess.run([cc, '-std=c11', '-O2', '-w', f'-I{HERE}', '-x', 'c', '-', str(HERE / 'input.c'), '-o',
                    str(tmp / 'unchecked')], input=without_checks(code), text=True, check=True)
    yield 'Mend, checks removed', version, [str(tmp / 'unchecked')]
    subprocess.run([cc, '-std=c11', '-O2', '-fno-tree-vectorize', '-fno-tree-slp-vectorize', str(others / 'wc.c'),
                    '-o', str(tmp / 'scalar')], check=True)
    yield 'C, one byte at a time', version, [str(tmp / 'scalar')]
    if shutil.which('rustc'):
        subprocess.run(['rustc', '--edition=2021', '-O', str(others / 'wc.rs'), '-o', str(tmp / 'rust')], check=True)
        yield 'Rust', subprocess.check_output(['rustc', '--version'], text=True).strip(), [str(tmp / 'rust')]
    if shutil.which('go'):
        subprocess.run(['go', 'build', '-o', str(tmp / 'go'), str(others / 'wc.go')], check=True)
        yield 'Go', subprocess.check_output(['go', 'version'], text=True).strip(), [str(tmp / 'go')]
    yield 'Python', platform.python_version(), [sys.executable, str(others / 'wc.py')]


def measure(command, path):
    """(output, milliseconds of processor time, peak memory in MB) of one run."""
    with open(path, 'rb') as file:
        process = subprocess.Popen(command, stdin=file, stdout=subprocess.PIPE)
        output = process.stdout.read()
        _, status, used = os.wait4(process.pid, 0)
    process.stdout.close()
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode:
        sys.exit(f'{command[0]} failed')
    unit = 1 << 20 if platform.system() == 'Darwin' else 1 << 10
    return output, (used.ru_utime + used.ru_stime) * 1000, used.ru_maxrss / unit


def main():
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        sys.exit('name a results file that does not exist yet')
    rows, outputs = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / 'input.txt'
        path.write_bytes(text())
        programs = list(build(tmp))
        for run in range(RUNS + 1):
            turn = run % len(programs)
            for name, version, command in programs[turn:] + programs[:turn]:
                output, ms, mb = measure(command, path)
                outputs.add(output)
                if run:  # the first launch includes operating system checks
                    rows.append((name, run, f'{ms:.2f}', f'{mb:.1f}', platform.system(), platform.machine(), version))
    if len(outputs) != 1:
        sys.exit(f'the programs disagree: {outputs}')
    with open(sys.argv[1], 'x', newline='') as file:
        csv.writer(file).writerows([('language', 'run', 'cpu_ms', 'peak_mb', 'system', 'machine', 'version'), *rows])
    for name, version, _ in programs:
        times = sorted(float(row[2]) for row in rows if row[0] == name)
        memory = sorted(float(row[3]) for row in rows if row[0] == name)
        print(f'{name:<22}{times[RUNS // 2]:>8.1f} ms  ({times[0]:.1f} to {times[-1]:.1f}){memory[RUNS // 2]:>8.1f} MB  {version}')


if __name__ == '__main__':
    main()
