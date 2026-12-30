#!/usr/bin/env python3
"""Processor time of sqrt, of the functions in numbers.mend, and of the same work in C, in nanoseconds for one call.

    python3 lib/measure.py [--cc clang] [--runs 7] [--save FILE]

For matrices the number is for one multiplication and addition. The work around the call is measured too and taken off."""
import argparse
import csv
import resource
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CALLS = 10_000_000
SIZE, TIMES = 200, 60
# Function, smallest and largest input, name in C.
CASES = [('nothing', 0.5, 20.0, 'nothing'), ('sqrt', 0.5, 1000.0, 'sqrt'), ('exp', -20.0, 20.0, 'exp'), ('ln', 0.5, 1000.0, 'log'), ('tanh', -3.0, 3.0, 'tanh')]

MEND = '''
fn nothing(x: f64) -> f64 {{ return x }}
fn main() {{
    let step = ({high} - ({low})) / {calls}.0
    let mut total = 0.0
    let mut i = 0
    while i < {calls} {{ total = total + {name}({low} + f64(i) * step) i = i + 1 }}
    print(total)
}}
'''
C = '''#include <math.h>
#include <stdio.h>
static double nothing(double x) {{ return x; }}
int main(void) {{
    double step = ({high} - ({low})) / {calls}.0, total = 0;
    for (long long i = 0; i < {calls}; i++) total += {name}({low} + (double)i * step);
    printf("%.17g\\n", total);
}}
'''
MEND_MATRIX = f'''
fn fill(mut m: Matrix) {{ let mut i = 0 while i < m.values.len {{ m.values[i] = f64(i % 7) i = i + 1 }} }}
fn main() {{
    let mut a = matrix({SIZE}, {SIZE}) fill(mut a)
    let mut b = matrix({SIZE}, {SIZE}) fill(mut b)
    let mut out = matrix({SIZE}, {SIZE})
    let mut i = 0
    while i < {TIMES} {{ a.values[i] = 9.0 multiply(a, b, mut out) i = i + 1 }}
    print(sum(out.values))
}}
'''
C_MATRIX = f'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define N {SIZE}
static void multiply(const double *a, const double *b, double *out) {{
    memset(out, 0, N * N * sizeof *out);
    for (int row = 0; row < N; row++) for (int k = 0; k < N; k++) for (int column = 0; column < N; column++)
        out[row * N + column] += a[row * N + k] * b[k * N + column];
}}
int main(void) {{
    double *a = malloc(N * N * 8), *b = malloc(N * N * 8), *out = malloc(N * N * 8), total = 0;
    if (!a || !b || !out) return 1;
    for (int i = 0; i < N * N; i++) a[i] = b[i] = i % 7;
    for (int i = 0; i < {TIMES}; i++) {{ a[i] = 9; multiply(a, b, out); }}
    for (int i = 0; i < N * N; i++) total += out[i];
    printf("%.17g\\n", total);
}}
'''


def seconds(program):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    out = subprocess.check_output([str(program)], text=True)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, float(out)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument('--cc', default='cc')
    options.add_argument('--runs', type=int, default=7)
    options.add_argument('--save')
    args = options.parse_args()
    if args.save and Path(args.save).exists():
        sys.exit(f'{args.save} exists; results are never overwritten')
    library = (ROOT / 'lib/numbers.mend').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        programs = {}
        sources = {(name, 'Mend'): MEND.format(name=name, low=low, high=high, calls=CALLS) for name, low, high, _ in CASES}
        sources.update({(name, 'C'): C.format(name=c, low=low, high=high, calls=CALLS) for name, low, high, c in CASES})
        sources.update({('multiply', 'Mend'): MEND_MATRIX, ('multiply', 'C'): C_MATRIX})
        for (name, language), source in sources.items():
            path = Path(tmp) / f'{name}_{language}.{"mend" if language == "Mend" else "c"}'
            path.write_text(library + source if language == 'Mend' else source)
            if language == 'Mend':
                subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), '--cc', args.cc, 'build', str(path)], check=True, cwd=tmp, stdout=subprocess.DEVNULL)
                programs[name, language] = Path(tmp) / 'build' / path.stem
            else:
                subprocess.run([args.cc, '-std=c11', '-O2', str(path), '-lm', '-o', str(path.with_suffix(''))], check=True)
                programs[name, language] = path.with_suffix('')
        times, answers = {key: [] for key in programs}, {}
        for _ in range(args.runs):  # taking turns, so that a busy moment does not hit one program only
            for key, program in programs.items():
                time, answers[key] = seconds(program)
                times[key].append(time)
    for name in {name for name, _ in programs}:
        a, b = answers[name, 'Mend'], answers[name, 'C']
        if abs(a - b) > 1e-9 * abs(b) + 1e-6:
            sys.exit(f'{name}: Mend and C disagree: {a} and {b}')
    middle = {key: statistics.median(values) for key, values in times.items()}
    rows = []
    for name in [name for name, *_ in CASES if name != 'nothing'] + ['multiply']:
        for language in 'Mend', 'C':
            if name == 'multiply':
                each = middle[name, language] / (SIZE ** 3 * TIMES)
            else:
                each = (middle[name, language] - middle['nothing', language]) / CALLS
            rows.append((name, language, round(each * 1e9, 2)))
            print(f'{name:10}{language:6}{each * 1e9:8.2f} ns')
    if args.save:
        with open(args.save, 'x', newline='') as file:
            csv.writer(file).writerows([('function', 'language', 'nanoseconds'), *rows])


if __name__ == '__main__':
    main()
