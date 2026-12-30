"""Time wc, sort and summary against the same programs in an earlier commit of this repository.

    python3 apps/compare.py COMMIT my-results.csv

Each version is built with its own compiler. The two take turns, and have to give the same output.
"""
import csv
import hashlib
import importlib.util
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = 31


def module(name):
    """The run.py of an application. All of them have the same name."""
    sys.path.insert(0, str(ROOT / 'apps/wc'))  # which the others import
    spec = importlib.util.spec_from_file_location(f'{name}_run', ROOT / 'apps' / name / 'run.py')
    found = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(found)
    return found


def build(root, name, folder, cc):
    """The path of the program. Before Mend could read, each program brought one C file."""
    app = root / 'apps' / name
    helpers = [part for path in sorted(app.glob('*.c')) for part in ('--with', str(path))]
    folder.mkdir()
    subprocess.run([sys.executable, str(root / 'compiler/anvil.py'), 'build', str(app / f'{name}.mend'), *helpers, '--cc', cc],
                   cwd=folder, check=True, stdout=subprocess.DEVNULL)
    return str(folder / 'build' / name)


def main():
    if len(sys.argv) != 3 or Path(sys.argv[2]).exists():
        sys.exit('name a commit, and a results file that does not exist yet')
    commit = subprocess.check_output(['git', 'rev-parse', '--verify', f'{sys.argv[1]}^{{commit}}'], cwd=ROOT, text=True).strip()
    cc = os.environ.get('CC', 'cc')
    version = subprocess.check_output([cc, '--version'], text=True).splitlines()[0]
    measure, rows = module('wc').measure, []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        archive = subprocess.check_output(['git', 'archive', '--format=tar', commit], cwd=ROOT)
        with tarfile.open(fileobj=BytesIO(archive)) as files:
            files.extractall(tmp / 'before')
        for name in 'wc', 'sort', 'summary':
            path = tmp / f'{name}.txt'
            path.write_bytes(module(name).text())
            programs = [('before', build(tmp / 'before', name, tmp / f'{name}-before', cc)), ('now', build(ROOT, name, tmp / f'{name}-now', cc))]
            times, outputs = {'before': [], 'now': []}, set()
            for run in range(RUNS + 1):
                for when, program in programs[::1 if run % 2 else -1]:
                    output, ms, mb = measure([program], path)
                    outputs.add(hashlib.sha256(output).hexdigest())
                    if run:  # the first launch includes operating system checks
                        times[when].append(ms)
                        rows.append((name, when, run, f'{ms:.2f}', f'{mb:.1f}', platform.system(), platform.machine(), version, commit[:12]))
            if len(outputs) != 1:
                sys.exit(f'{name}: the two versions disagree')
            before, now = (sorted(times[when])[RUNS // 2] for when in ('before', 'now'))
            print(f'{name:<8} before {before:7.1f} ms, now {now:7.1f} ms, {100 * (now / before - 1):+.1f}%', flush=True)
    with open(sys.argv[2], 'x', newline='') as file:
        csv.writer(file).writerows([('program', 'version', 'run', 'cpu_ms', 'peak_mb', 'system', 'machine', 'compiler', 'before'), *rows])


if __name__ == '__main__':
    main()
