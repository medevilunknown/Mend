"""Time the same Mend program with and without one hidden copy, with each C compiler given.

    python3 run.py my-results.csv cc gcc-15
"""
import csv
import platform
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANVIL = HERE.parent.parent / 'compiler/anvil.py'
RUNS = 15


def user_seconds():
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime


def main():
    out, compilers = Path(sys.argv[1]), sys.argv[2:] or ['cc']
    if out.exists():
        sys.exit(f'{out} exists, choose a new name')
    rows, outputs = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        built = []
        for compiler in compilers:
            version = subprocess.check_output([compiler, '--version'], text=True).splitlines()[0]
            for program in ('direct', 'copied'):
                exe = Path(tmp) / f'{len(built)}'
                code = subprocess.check_output([sys.executable, str(ANVIL), 'emit-c', str(HERE / f'{program}.mend')])
                subprocess.run([compiler, '-std=c11', '-O2', '-x', 'c', '-', '-o', str(exe)], input=code, check=True)
                built.append((program, version, exe))
        for run in range(RUNS + 1):
            turn = run % len(built)
            for program, version, exe in built[turn:] + built[:turn]:
                before = user_seconds()
                outputs.add(subprocess.check_output([str(exe)]))
                if run:  # the first launch includes operating system checks
                    rows.append((program, run, round((user_seconds() - before) * 1000, 2),
                                 platform.system(), platform.machine(), version))
    if len(outputs) != 1:
        sys.exit(f'the programs disagree: {outputs}')
    with out.open('w', newline='') as file:
        csv.writer(file).writerows([('program', 'run', 'user_ms', 'system', 'machine', 'compiler'), *rows])
    for program, version, _ in built:
        times = sorted(r[2] for r in rows if (r[0], r[5]) == (program, version))
        print(f'{program:<8}{times[RUNS // 2]:>8.1f} ms  ({times[0]:.1f} to {times[-1]:.1f})  {version}')


if __name__ == '__main__':
    main()
