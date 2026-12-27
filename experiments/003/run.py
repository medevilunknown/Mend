"""Measure the CPU time of each program with and without the extra work, taking turns.

    python3 run.py RESULTS.csv    refuses to overwrite a file
"""
import csv
import os
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROGRAMS = {1: 'sieve', 2: 'walk', 3: 'sort', 4: 'pass'}
RUNS = 15
here = Path(__file__).resolve().parent


def main(out):
    cc = os.environ.get('CC', 'cc')
    version = subprocess.check_output([cc, '--version'], universal_newlines=True).splitlines()[0]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for number, name in PROGRAMS.items():
            pair = {}
            for variant in ('plain', 'extra'):
                pair[variant] = f'{tmp}/{name}-{variant}'
                subprocess.run([cc, '-std=gnu11', '-O2', f'-DPROGRAM={number}', *(['-DEXTRA'] if variant == 'extra' else []),
                                str(here / 'arrays.c'), '-o', pair[variant]], check=True)
            answers = {subprocess.check_output([p]) for p in pair.values()}  # also a warm-up
            assert len(answers) == 1, name
            times = {v: [] for v in pair}
            for run in range(RUNS):
                for variant in (sorted(pair) if run % 2 else sorted(pair, reverse=True)):
                    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
                    start = time.perf_counter()
                    subprocess.run([pair[variant]], check=True, stdout=subprocess.DEVNULL)
                    wall = (time.perf_counter() - start) * 1000
                    times[variant].append((resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before) * 1000)
                    rows.append([name, variant, run, f'{times[variant][-1]:.2f}', f'{wall:.2f}', platform.system(), platform.machine(), version])
            a, b = (statistics.median(times[v]) for v in ('plain', 'extra'))
            print(f'{name:6} {a:8.1f} ms {b:8.1f} ms  {100 * (b / a - 1):+.1f}%')
    with open(out, 'x', newline='', encoding='utf8') as file:
        csv.writer(file, lineterminator='\n').writerows([['program', 'variant', 'run', 'user_ms', 'wall_ms', 'system', 'machine', 'compiler'], *rows])


if __name__ == '__main__':
    main(sys.argv[1])
