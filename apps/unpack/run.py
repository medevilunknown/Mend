"""Time unpack in Mend against the same steps in C, and against zlib.

    python3 run.py my-results.csv

Every program must give the text that was packed. Building needs zlib.
"""
import csv
import hashlib
import os
import platform
import random
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'wc'))  # which has a run.py too
from run import measure, without_checks  # noqa: E402

ANVIL = HERE.parent.parent / 'compiler/anvil.py'
RUNS = 11
LINES = 1_000_000


def text():
    """Made-up lines of one to eight words, the same on every computer. Many start alike."""
    rng = random.Random(1)
    words = [bytes(rng.choices(b'abcdefghijklmnopqrstuvwxyz', k=rng.randint(1, 10))) for _ in range(500)]
    return b''.join(b' '.join(rng.choices(words, k=rng.randint(1, 8))) + b'\n' for _ in range(LINES))


def packed(data):
    packer = zlib.compressobj(6, zlib.DEFLATED, 31)
    return packer.compress(data) + packer.flush()


def build(tmp):
    """The programs, as (name, compiler version, command)."""
    cc = os.environ.get('CC', 'cc')
    others = HERE / 'others'
    subprocess.run([sys.executable, str(ANVIL), 'build', str(HERE / 'unpack.mend'), '--cc', cc], cwd=tmp, check=True, stdout=subprocess.DEVNULL)
    version = subprocess.check_output([cc, '--version'], text=True).splitlines()[0]
    yield 'Mend', version, [str(tmp / 'build/unpack')]
    code = subprocess.check_output([sys.executable, str(ANVIL), 'emit-c', str(HERE / 'unpack.mend')], text=True)
    subprocess.run([cc, '-std=c11', '-O2', '-w', '-x', 'c', '-', '-o', str(tmp / 'unchecked')], input=without_checks(code), text=True, check=True)
    yield 'Mend, checks removed', version, [str(tmp / 'unchecked')]
    subprocess.run([cc, '-std=c11', '-O2', '-DNO_BITS', str(others / 'unpack.c'), '-o', str(tmp / 'nobits')], check=True)
    yield 'C, no bit operations', version, [str(tmp / 'nobits')]
    subprocess.run([cc, '-std=c11', '-O2', str(others / 'unpack.c'), '-o', str(tmp / 'c')], check=True)
    yield 'C', version, [str(tmp / 'c')]
    subprocess.run([cc, '-std=c11', '-O2', str(others / 'zlib.c'), '-lz', '-o', str(tmp / 'zlib')], check=True)
    library = subprocess.check_output([str(tmp / 'zlib'), 'version'], text=True).strip()
    yield 'C with zlib', f'{version}, zlib {library}', [str(tmp / 'zlib')]
    yield 'Python', platform.python_version(), [sys.executable, str(others / 'unpack.py')]


def main():
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        sys.exit('name a results file that does not exist yet')
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / 'input.gz'
        data = text()
        path.write_bytes(packed(data))
        expected = hashlib.sha256(data).digest()
        print(f'{len(data) / 1e6:.1f} MB, packed {path.stat().st_size / 1e6:.1f} MB')
        programs = list(build(tmp))
        for run in range(RUNS + 1):
            turn = run % len(programs)
            for name, version, command in programs[turn:] + programs[:turn]:
                output, ms, mb = measure(command, path)
                if hashlib.sha256(output).digest() != expected:
                    sys.exit(f'{name} gives something else')
                if run:  # the first launch includes operating system checks
                    rows.append((name, run, f'{ms:.2f}', f'{mb:.1f}', platform.system(), platform.machine(), version))
    with open(sys.argv[1], 'x', newline='') as file:
        csv.writer(file).writerows([('language', 'run', 'cpu_ms', 'peak_mb', 'system', 'machine', 'version'), *rows])
    for name, version, _ in programs:
        times = sorted(float(row[2]) for row in rows if row[0] == name)
        memory = sorted(float(row[3]) for row in rows if row[0] == name)
        print(f'{name:<22}{times[RUNS // 2]:>8.1f} ms  ({times[0]:.1f} to {times[-1]:.1f}){memory[RUNS // 2]:>8.1f} MB  {version}')


if __name__ == '__main__':
    main()
