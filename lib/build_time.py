"""What it costs to import the library: time to check and build a program that prints one number.

python3 lib/build_time.py                                  with the compiler of this repository
python3 lib/build_time.py --compiler old=OTHER/anvil.py    also with another one, taking turns

Wall time in milliseconds, the median of --runs. The first round is not counted.
"""
import argparse
import csv
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRAMS = {'no import': 'fn main() { print(1) }',
            'imported, not used': 'import sum from numbers import empty_text from text fn main() { print(1) }',
            'sum used': 'import sum from numbers fn main() { print(sum([1.0, 2.0])) }'}


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument('--compiler', action='append', default=[], metavar='NAME=PATH', help='anvil.py or an anvil executable. Can be repeated')
    options.add_argument('--cc', default='cc')
    options.add_argument('--runs', type=int, default=9)
    options.add_argument('--save')
    args = options.parse_args()
    if args.save and Path(args.save).exists():
        sys.exit(f'{args.save} exists; results are never overwritten')
    commands = [('this repository', [sys.executable, str(ROOT / 'compiler/anvil.py')])]
    for name, _, path in (word.partition('=') for word in args.compiler):
        path = Path(path)
        commands.append((name, [sys.executable] * (path.suffix == '.py') + [str(path.resolve())]))
    times = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in PROGRAMS.items():
            (Path(tmp) / f'{name}.mend').write_text(text)
        for run in range(args.runs + 1):
            for label, command in commands[::-1] if run % 2 else commands:
                for program in PROGRAMS:
                    for action in 'check', 'build':
                        start = time.perf_counter()
                        subprocess.run([*command, action, '--cc', args.cc, '--library', str(ROOT / 'lib'), f'{program}.mend'],
                                       cwd=tmp, check=True, stdout=subprocess.DEVNULL)
                        if run:
                            times.setdefault((label, action, program), []).append((time.perf_counter() - start) * 1000)
    rows = [(*key, round(statistics.median(values), 1)) for key, values in sorted(times.items())]
    for row in rows:
        print('{:20}{:8}{:20}{:8.1f} ms'.format(*row))
    if args.save:
        with open(args.save, 'x', newline='') as file:
            csv.writer(file).writerows([('compiler', 'action', 'program', 'milliseconds'), *rows])


if __name__ == '__main__':
    main()
