"""Build the model, compare it with the Python reference, choose the mixture on validation data and test it.

    python3 run.py my-results.json cc
"""
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import corpus
import reference

HERE = Path(__file__).resolve().parent
ANVIL = HERE.parent.parent / 'compiler/anvil.py'
BIT = 2 ** 24


def build(compiler, folder):
    subprocess.run([sys.executable, str(ANVIL), '--cc', compiler, 'build', str(HERE / 'model.mend'),
                    '--with', str(HERE / 'input.c')], cwd=folder, check=True, stdout=subprocess.DEVNULL)
    return Path(folder) / 'build/model'


def run(program, training, tested):
    """What the Mend program finds, in the form that the reference uses."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in ('training', training), ('tested', tested):
            (Path(tmp) / name).write_bytes(data)
        # The shell opens the second file as number 3.
        done = subprocess.run(['sh', '-c', 'exec "$0" < training 3< tested', str(program)], cwd=tmp, stdout=subprocess.PIPE, check=True)
    numbers = [int(line) for line in done.stdout.split()]
    pairs, right, *losses = numbers[:10]
    return {'pairs': pairs, 'right': right, 'bits': [x / BIT / max(pairs, 1) for x in losses], 'total': numbers[10],
            'best': numbers[11:267], 'follows': numbers[267:]}


def differences(found, expected):
    """The names of the results that differ. Every count must be equal, and each loss within 0.0001 bits.

    The Mend program rounds. It matters most for the mixture that adapts least, whose smallest weight is only 1024
    of its units: 0.000035 bits in the worst case here.
    """
    wrong = [name for name in expected if name != 'bits' and found[name] != expected[name]]
    return wrong + ['bits'] * any(abs(a - b) > 1e-4 for a, b in zip(found['bits'], expected['bits']))


def cases():
    """Inputs that are likely to go wrong, for training. The block of the program has 65,536 bytes."""
    rng = random.Random(1)
    return {'empty': b'', 'one byte': b'a', 'every byte': bytes(range(256)), 'one block': b'ab' * 32768,
            'a pair across two blocks': b'a' * 65535 + b'bc' + b'a' * 65535 + b'd', 'random': rng.randbytes(200_000),
            'jobs': corpus.TRAINING}


def main():
    out, compiler = Path(sys.argv[1]), (sys.argv[2:] or ['cc'])[0]
    if out.exists():
        sys.exit(f'{out} exists, choose a new name')
    checks, found = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        program = build(compiler, tmp)
        size = os.path.getsize(program)
        jobs = {f'learn {name}': (data, corpus.TEST['jobs'][:5000]) for name, data in cases().items()}
        jobs.update({f'{part} {kind}': (corpus.TRAINING, data)
                     for part, sets in (('validation', corpus.VALIDATION), ('test', corpus.TEST)) for kind, data in sets.items()})
        run(program, b'', b'')  # the first start of a new program is slow on macOS
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda job: run(program, *job), jobs.values()))
        for (name, (training, tested)), result in zip(jobs.items(), results):
            checks[name] = differences(result, reference.results(training, tested)) or 'same'
            found[name] = {'bytes': len(tested), 'top one': round(result['right'] / result['pairs'], 4),
                           'bits per byte': dict(zip(reference.NAMES, (round(x, 4) for x in result['bits'])))}
    adaptive = reference.NAMES[3:]
    chosen = min(adaptive, key=lambda name: sum(found[f'validation {kind}']['bits per byte'][name] for kind in corpus.VALIDATION))
    version = subprocess.check_output([compiler, '--version'], text=True).splitlines()[0]
    out.write_text(json.dumps({
        'system': platform.system(), 'machine': platform.machine(), 'compiler': version, 'executable bytes': size,
        'training bytes': len(corpus.TRAINING), 'compared with reference': checks, 'chosen on validation': chosen,
        'results': {name: value for name, value in found.items() if not name.startswith('learn')}}, indent=1) + '\n')
    for name, value in checks.items():
        print(f'{name:<32}{value}')
    print(f'\nchosen on validation: {chosen}\n')
    print(f'{"bits per byte":<14}' + ''.join(f'{name:>15}' for name in (*reference.NAMES[:3], chosen)) + '   top one')
    for kind in corpus.TEST:
        result = found[f'test {kind}']
        print(f'{kind:<14}' + ''.join(f'{result["bits per byte"][name]:>15.4f}' for name in (*reference.NAMES[:3], chosen))
              + f'{result["top one"]:>10.2%}')
    sys.exit(any(value != 'same' for value in checks.values()))


if __name__ == '__main__':
    main()
