"""Time summary in Mend against other languages.

    python3 run.py my-results.csv

Rust is left out if its compiler is missing. Every program must give the same table.
"""
import csv
import hashlib
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'wc'))  # which has a run.py too
from run import measure, without_checks  # noqa: E402

ROOT = HERE.parent.parent
ANVIL = ROOT / 'compiler/anvil.py'
RUNS = 11
LINES = 500_000
PARTS = ('lib/numbers.mend', 'lib/text.mend', 'apps/summary/summary.mend')


def text():
    """A made-up table, the same on every computer: whole numbers, prices, words, gaps and fractions with all their digits."""
    rng = random.Random(1)
    towns, notes = ('Pune', 'Delhi', '"Goa, India"', 'Leh'), ('', 'ok', 'late')
    lines = (f'{i},{rng.choice(towns)},{rng.uniform(0, 2000):.2f},{rng.gauss(0, 1):.4f},{rng.choice(notes)},{rng.random()!r}\n'
             for i in range(LINES))
    return ('id,town,price,change,note,reading\n' + ''.join(lines)).encode()


def build(tmp):
    """The programs that can be built here, as (name, compiler version, command)."""
    cc = os.environ.get('CC', 'cc')
    source = tmp / 'summary.mend'
    source.write_text(''.join((ROOT / part).read_text() for part in PARTS))
    shutil.copy(HERE / 'input.h', tmp)
    subprocess.run([sys.executable, str(ANVIL), 'build', str(source), '--with', str(HERE / 'input.c'),
                    '--cc', cc], cwd=tmp, check=True, stdout=subprocess.DEVNULL)
    version = subprocess.check_output([cc, '--version'], text=True).splitlines()[0]
    yield 'Mend', version, [str(tmp / 'build/summary')]
    code = subprocess.check_output([sys.executable, str(ANVIL), 'emit-c', str(source)], text=True)
    subprocess.run([cc, '-std=c11', '-O2', '-w', f'-I{HERE}', '-x', 'c', '-', str(HERE / 'input.c'), '-o',
                    str(tmp / 'unchecked'), '-lm'], input=without_checks(code), text=True, check=True)
    yield 'Mend, checks removed', version, [str(tmp / 'unchecked')]
    subprocess.run([cc, '-std=c11', '-O2', str(HERE / 'others/summary.c'), str(HERE / 'input.c'), '-o', str(tmp / 'c'), '-lm'], check=True)
    yield 'C', version, [str(tmp / 'c')]
    if shutil.which('rustc'):
        subprocess.run(['rustc', '--edition=2021', '-O', str(HERE / 'others/summary.rs'), '-o', str(tmp / 'rust')], check=True)
        yield 'Rust', subprocess.check_output(['rustc', '--version'], text=True).strip(), [str(tmp / 'rust')]
    yield 'Python', platform.python_version(), [sys.executable, str(HERE / 'others/summary.py')]


def main():
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        sys.exit('name a results file that does not exist yet')
    rows, outputs = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / 'input.csv'
        path.write_bytes(text())
        print(f'{path.stat().st_size / 1e6:.1f} MB, {LINES} lines')
        programs = list(build(tmp))
        for run in range(RUNS + 1):
            turn = run % len(programs)
            for name, version, command in programs[turn:] + programs[:turn]:
                output, ms, mb = measure(command, path)
                outputs.add(hashlib.sha256(output).hexdigest())
                if run:  # the first launch includes operating system checks
                    rows.append((name, run, f'{ms:.2f}', f'{mb:.1f}', platform.system(), platform.machine(), version))
    if len(outputs) != 1:
        sys.exit('the programs disagree')
    with open(sys.argv[1], 'x', newline='') as file:
        csv.writer(file).writerows([('language', 'run', 'cpu_ms', 'peak_mb', 'system', 'machine', 'version'), *rows])
    for name, version, _ in programs:
        times = sorted(float(row[2]) for row in rows if row[0] == name)
        memory = sorted(float(row[3]) for row in rows if row[0] == name)
        print(f'{name:<22}{times[RUNS // 2]:>8.1f} ms  ({times[0]:.1f} to {times[-1]:.1f}){memory[RUNS // 2]:>8.1f} MB  {version}')


if __name__ == '__main__':
    main()
