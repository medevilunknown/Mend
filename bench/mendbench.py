"""Mend Bench: compare Mend programs with the same algorithms in C, Rust and Python.

    python3 bench/mendbench.py --out bench/results/NAME

Writes NAME.csv with every run and NAME.json with the host, tools, flags and
medians. Needs macOS or Linux, Python 3.9 and a C compiler. Refuses to
overwrite results. Rust is included if rustc is installed, or left out with
--without rust rust-checked. Python is far slower, so it runs fewer times.
Takes about five minutes, or one with --without python. --only runs the named
workloads.
"""
import argparse
import csv
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKLOADS = {'primes': b'78498\n', 'collatz': b'524\n', 'fib': b'102334155\n',
             'sieve': b'2323834\n', 'particles': b'1998045363\n'}
# Anvil passes the same -std and -O2 flags to the same compiler.
FLAGS = ['-std=c11', '-O2']
# Rust always checks indexes. rust-checked also stops on overflow, which release builds do not by default.
RUST = ['--edition=2021', '-Copt-level=2']
VARIANTS = ('mend', 'c-checked', 'c', 'rust-checked', 'rust', 'python')
METRICS = ('wall_ms', 'cpu_ms', 'peak_rss_kib', 'minor_faults', 'binary_bytes')
UNAVAILABLE = ('instructions', 'cache_misses', 'energy')


def build(workload, variant, folder, anvil, cc):
    """Return the command that runs a workload."""
    exe = folder / f'{workload}-{variant}'
    if variant == 'python':
        return [sys.executable, '-I', '-S', str(HERE / f'workloads/{workload}.py')]
    if variant == 'mend':
        code = subprocess.check_output([sys.executable, str(anvil), 'emit-c',
                                        str(HERE / f'workloads/{workload}.mend')])
        subprocess.run([cc, *FLAGS, '-x', 'c', '-', '-o', str(exe)], input=code, check=True)
    elif variant.startswith('rust'):
        checks = '-Coverflow-checks=' + ('on' if variant == 'rust-checked' else 'off')
        subprocess.run(['rustc', *RUST, checks, str(HERE / f'workloads/{workload}.rs'), '-o', str(exe)], check=True)
    else:
        define = ['-DCHECKED'] if variant == 'c-checked' else []
        subprocess.run([cc, *FLAGS, *define, str(HERE / f'workloads/{workload}.c'), '-o', str(exe)], check=True)
    return [str(exe)]


def run(command, expected):
    """Run once and return METRICS. A wrong answer or status is an error, not a data point."""
    with tempfile.TemporaryFile() as out:
        actions = [(os.POSIX_SPAWN_DUP2, out.fileno(), 1)]
        start = time.perf_counter_ns()
        pid = os.posix_spawn(command[0], command, os.environ, file_actions=actions)
        _, status, usage = os.wait4(pid, 0)
        wall = (time.perf_counter_ns() - start) / 1e6
        out.seek(0)
        found = out.read()
    if status or found != expected:
        raise RuntimeError(f'{command}: status {status}, output {found!r}, expected {expected!r}')
    # ru_maxrss is bytes on macOS and KiB on Linux.
    rss = usage.ru_maxrss // 1024 if sys.platform == 'darwin' else usage.ru_maxrss
    return (round(wall, 3), round((usage.ru_utime + usage.ru_stime) * 1000, 3), rss,
            usage.ru_minflt, None if len(command) > 1 else os.stat(command[0]).st_size)


def first_line(command, cwd=None):
    try:
        done = subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, cwd=cwd)
        return done.strip().splitlines()[0]
    except (OSError, subprocess.CalledProcessError, IndexError):
        return None


def cpu_name():
    if sys.platform == 'darwin':
        return first_line(['sysctl', '-n', 'machdep.cpu.brand_string'])
    rows = Path('/proc/cpuinfo').read_text().splitlines() if Path('/proc/cpuinfo').exists() else []
    return next((r.split(':', 1)[1].strip() for r in rows if r.startswith('model name')), None)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--out', type=Path, help='result path without a suffix')
    cli.add_argument('--runs', type=int, default=10)
    cli.add_argument('--python-runs', type=int, default=3)
    cli.add_argument('--without', nargs='+', default=[], choices=VARIANTS, help='variants to leave out')
    cli.add_argument('--only', nargs='+', default=list(WORKLOADS), choices=WORKLOADS, metavar='WORKLOAD', help='workloads to run')
    cli.add_argument('--anvil', type=Path, default=HERE.parent / 'compiler/anvil.py')
    cli.add_argument('--cc', default='cc')
    args = cli.parse_args()
    outputs = [args.out.with_name(args.out.name + s) for s in ('.csv', '.json')] if args.out else []
    if any(p.exists() for p in outputs):
        cli.error('results exist, choose a new name')
    variants = [v for v in VARIANTS if v not in args.without and (shutil.which('rustc') or not v.startswith('rust'))]
    if not variants or min(args.runs, args.python_runs) < 1:
        cli.error('choose at least one available variant and positive run counts')
    if len(set(args.only)) != len(args.only):
        cli.error('duplicate workloads would repeat sample identifiers')
    limits = {v: args.python_runs if v == 'python' else args.runs for v in variants}
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for workload in args.only:
            expected = WORKLOADS[workload]
            built = {v: build(workload, v, Path(tmp), args.anvil, args.cc) for v in variants}
            for variant in variants:
                run(built[variant], expected)  # one unmeasured launch for every variant
            for index in range(max(limits.values())):
                shift = index % len(variants)
                for variant in variants[shift:] + variants[:shift]:
                    if index >= limits[variant]:
                        continue
                    rows.append((workload, index + 1, variant, *run(built[variant], expected)))
    medians = {}
    for workload in args.only:
        medians[workload] = {}
        for variant in variants:
            samples = [r[3:] for r in rows if (r[0], r[2]) == (workload, variant)]
            summary = medians[workload][variant] = {
                name: None if None in values else statistics.median(values)
                for name, values in zip(METRICS, zip(*samples))}
            summary['cpu_ms_min'], summary['cpu_ms_max'] = min(s[1] for s in samples), max(s[1] for s in samples)
            print(f'{workload:<9} {variant:<12}', '  '.join(f'{k} {v:g}' for k, v in summary.items() if v is not None))
    if outputs:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with outputs[0].open('w', newline='') as out:
            csv.writer(out).writerows([('workload', 'run', 'variant', *METRICS), *rows])
        outputs[1].write_text(json.dumps({
            'schema': 'mend-bench/0', 'date': time.strftime('%Y-%m-%d'), 'runs': args.runs, 'runs_by_variant': limits,
            'workloads': args.only, 'excluded': args.without,
            'unavailable_variants': [v for v in VARIANTS if v not in variants and v not in args.without],
            'flags': FLAGS, 'rust_flags': RUST, 'warm_up_runs': 1, 'load_average': os.getloadavg(), 'revision': first_line(['git', 'rev-parse', 'HEAD'], HERE),
            'host': {'system': platform.system(), 'release': platform.release(),
                     'machine': platform.machine(), 'cpu': cpu_name(), 'cpus': os.cpu_count()},
            'tools': {'cc': first_line([args.cc, '--version']), 'rustc': first_line(['rustc', '--version']),
                      'python': platform.python_version()},
            'medians': medians, 'unavailable': dict.fromkeys(UNAVAILABLE)}, indent=1) + '\n')


if __name__ == '__main__':
    main()
