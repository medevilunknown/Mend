"""Build the network with a C compiler, compare it with the Python reference and save what it learned.

    python3 run.py my-results.json cc
"""
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import reference

HERE = Path(__file__).resolve().parent
ANVIL = HERE.parent.parent / 'compiler/anvil.py'


def read(text):
    """The output of the Mend program."""
    lines = text.split()
    numbers = [float(line) for line in lines]
    return {'slopes': numbers[:33], 'largest mistake': numbers[33], 'errors': [numbers[34], *numbers[36:41]], 'right before': int(lines[35]),
            'right in training': int(lines[41]), 'right': int(lines[42]), 'weights': numbers[43:]}


def run(compiler):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, str(ANVIL), '--cc', compiler, 'build', str(HERE / 'network.mend')], cwd=tmp, check=True,
                       stdout=subprocess.DEVNULL)
        return subprocess.check_output([str(Path(tmp) / 'build/network')], text=True)


def distance(found, expected):
    """The largest difference between two lists of numbers."""
    return max(abs(a - b) for a, b in zip(found, expected)) if len(found) == len(expected) else float('inf')


def main():
    out, compiler = Path(sys.argv[1]), (sys.argv[2:] or ['cc'])[0]
    if out.exists():
        sys.exit(f'{out} exists, choose a new name')
    found, expected = read(run(compiler)), reference.results()
    compared = {name: distance(found[name], value) if isinstance(value, list) else found[name] - value for name, value in expected.items()}
    result = {'system': platform.system(), 'machine': platform.machine(),
              'compiler': subprocess.check_output([compiler, '--version'], text=True).splitlines()[0],
              'largest difference from reference': compared, 'baselines': reference.baselines(), 'found': found}
    out.write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps({name: result[name] for name in ('largest difference from reference', 'baselines')}, indent=1))
    print({name: value for name, value in found.items() if name not in ('slopes', 'weights')})


if __name__ == '__main__':
    main()
