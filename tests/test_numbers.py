"""lib/numbers.mend and sqrt against exact arithmetic, and with different compilers against itself."""
import decimal
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = (ROOT / 'lib/numbers.mend').read_text()
IMPORT = 'import Matrix, dot, exp, largest, ln, loss, matrix, multiply, softmax, sum, tanh, transposed from numbers\n'
CC = os.environ.get('CC', 'cc')
decimal.getcontext().prec = 60


def run(main, action=('--cc', CC, 'run')):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'program.mend'
        path.write_text(IMPORT + main)
        return subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), *action, str(path)], capture_output=True, text=True)


def numbers(main, *action):
    done = run(main, *action)
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return [float(line) for line in done.stdout.split()]


def written(x):
    """As a Mend literal, which needs a point."""
    text = repr(float(x))
    return text.replace('e', '.0e') if 'e' in text and '.' not in text else text


def each(function, values):
    items = ', '.join(map(written, values))
    return f'fn main() {{ let list = [{items}] let mut i = 0 while i < list.len {{ print({function}(list[i])) i = i + 1 }} }}'


def distance(found, exact):
    """How far a result is from the exact one, in steps between neighbouring fractions."""
    return abs(decimal.Decimal(found) - exact) / decimal.Decimal(math.ulp(float(exact)))


def exact_tanh(x):
    if x == 0:
        return x
    a, b = x.exp(), (-x).exp()
    return (a - b) / (a + b)


RANDOM = random.Random(1)
ALL = [abs(x) for x in (struct.unpack('<d', RANDOM.getrandbits(64).to_bytes(8, 'little'))[0] for _ in range(1500)) if math.isfinite(x)]
NEAR_ONE = [1 + RANDOM.uniform(-1, 1) * 10 ** -RANDOM.uniform(0, 15) for _ in range(500)]
SMALL = [RANDOM.choice((-1, 1)) * 10 ** -RANDOM.uniform(0, 20) for _ in range(500)]
CASES = {
    'sqrt': [*ALL, *NEAR_ONE, *range(300), 5e-324, 1e-323, 2.2250738585072014e-308, sys.float_info.max, 4 - 2 ** -51, 1 - 2 ** -53,
             # Squares, and their neighbours, are the closest to a wrong last digit.
             *(math.nextafter(n * n, to) for n in (3.0, 94906265.0, 67108865.0) for to in (0, n * n, math.inf))],
    'exp': [*(RANDOM.uniform(-745, 709.7) for _ in range(1200)), *(RANDOM.uniform(-1, 1) for _ in range(600)), *SMALL, 0.0, 709.782712893384, -745.1332191019411,
            -708.4, -720.5],
    'ln': [*ALL, *NEAR_ONE, *(RANDOM.uniform(0.5, 3) for _ in range(500)), 5e-324, sys.float_info.max, 1.4142135623730951, 0.7071067811865476],
    'tanh': [*(RANDOM.uniform(-20, 20) for _ in range(500)), *(RANDOM.uniform(-1, 1) for _ in range(1000)), *SMALL, 0.35, -0.35, 0.0],
}
EXACT = {'sqrt': decimal.Decimal.sqrt, 'exp': decimal.Decimal.exp, 'ln': decimal.Decimal.ln, 'tanh': exact_tanh}
# The largest distance allowed. One half is the best that is possible.
MOST = {'sqrt': '0.5', 'exp': '1', 'ln': '1', 'tanh': '3'}


class Numbers(unittest.TestCase):
    def test_what_holds_for_all_values(self):
        """The tests in the library itself, for text too."""
        files = [str(ROOT / f'lib/{name}.mend') for name in ('numbers', 'text')]
        done = subprocess.run([str(ROOT / 'mendlang'), 'test', '--cc', CC, *files], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ''), done.stdout[-2000:])
        self.assertIn('12 passed', done.stdout)
        self.assertIn('5 passed', done.stdout)

    def test_accuracy(self):
        for name, values in CASES.items():
            values = [x for x in values if name != 'ln' or x > 0]
            with self.subTest(name):
                found = numbers(each(name, values))
                self.assertEqual(len(found), len(values))
                worst = max((distance(y, EXACT[name](decimal.Decimal(float(x)))), x) for x, y in zip(values, found))
                self.assertLessEqual(worst[0], decimal.Decimal(MOST[name]), worst[1])
        self.assertEqual(numbers(each('sqrt', CASES['sqrt'])), [math.sqrt(x) for x in CASES['sqrt']])

    def test_same_digits_everywhere(self):
        """Without optimization, with it, and in the interpreter."""
        for name, values in CASES.items():
            main = each(name, values[::25])
            native = run(main)
            self.assertEqual(native.returncode, 0, native.stderr)
            self.assertEqual(run(main, ('interpret',)).stdout, native.stdout, name)
            with tempfile.TemporaryDirectory() as tmp:
                code = run(main, ('emit-c',)).stdout
                for level in '-O0', '-O3':
                    exe = str(Path(tmp) / 'program')
                    subprocess.run([CC, '-std=c11', level, '-w', '-x', 'c', '-', '-o', exe, '-lm'], input=code, text=True, check=True)
                    self.assertEqual(subprocess.check_output([exe], text=True), native.stdout, (name, level))

    def test_edges(self):
        inf, nan = '(1.0 / 0.0)', '(0.0 / 0.0)'
        cases = {f'sqrt({inf})': 'inf', f'sqrt({nan})': 'nan', 'sqrt(-1.0)': 'nan', 'sqrt(-0.0)': '-0.0',
                 f'exp({inf})': 'inf', f'exp(-{inf})': '0.0', f'exp({nan})': 'nan', 'exp(710.0)': 'inf', 'exp(-746.0)': '0.0',
                 f'ln({inf})': 'inf', f'ln({nan})': 'nan', 'ln(0.0)': '-inf', 'ln(-1.0)': 'nan', 'ln(1.0)': '0.0',
                 f'tanh({inf})': '1.0', f'tanh(-{inf})': '-1.0', f'tanh({nan})': 'nan', 'exp(0.0)': '1.0'}
        done = run('fn main() { ' + ' '.join(f'print({call})' for call in cases) + ' }')
        self.assertEqual(done.stdout.split(), list(cases.values()), done.stderr)

    def test_lists(self):
        rng = random.Random(2)
        hard = [1e16, 1.0, -1e16, 1e-9, 3.5, -2.25] + [rng.uniform(-1, 1) * 10 ** rng.randint(-8, 8) for _ in range(200)]
        scores = [1000.0, 1001.0, 998.5, -1000.0]
        found = numbers(f'fn main() {{ print(sum([{", ".join(map(written, hard))}])) print(sum(new [0 of 1.0])) print(sum([1.0e308, 1.0e308])) '
                        f'print(dot([1.0, 2.0, 3.0], [4.0, 5.0, 6.0])) let mut s = [{", ".join(map(written, scores))}] softmax(mut s) '
                        'print(s[0]) print(s[1]) print(s[2]) print(s[3]) print(sum(s)) '
                        'print(loss([1000.0, 0.0], 1)) print(loss([1.0, 2.0, 0.5], 0)) }')
        exact = float(sum(map(Fraction, hard)))
        self.assertLessEqual(abs(found[0] - exact), math.ulp(exact))
        self.assertEqual(found[1:4], [0.0, math.inf, 32.0])
        total = sum(decimal.Decimal(x - 1001).exp() for x in scores)
        for x, y in zip(scores, found[4:8]):
            self.assertLess(abs(y - float(decimal.Decimal(x - 1001).exp() / total)), 1e-15)
        self.assertLess(abs(found[8] - 1), 1e-15)
        self.assertEqual(found[9], 1000.0)
        self.assertLess(abs(found[10] - math.log(sum(math.exp(x - 1) for x in (1, 2, 0.5)))), 1e-15)

    def test_matrices(self):
        rng = random.Random(3)
        rows, inner, columns = 7, 5, 6
        a = [[rng.randint(-99, 99) / 8 for _ in range(inner)] for _ in range(rows)]
        b = [[rng.randint(-99, 99) / 8 for _ in range(columns)] for _ in range(inner)]

        def table(m):
            values = ', '.join(written(x) for row in m for x in row)
            return f'Matrix(rows: {len(m)}, columns: {len(m[0])}, values: new [{values}])'
        main = (f'fn main() {{ let a = {table(a)} let b = {table(b)} let mut c = matrix(a.rows, b.columns) multiply(a, b, mut c) multiply(a, b, mut c) '
                'let t = transposed(c) let mut i = 0 while i < t.values.len { print(t.values[i]) i = i + 1 } print(t.rows) }')
        product = [[sum(a[i][k] * b[k][j] for k in range(inner)) for j in range(columns)] for i in range(rows)]
        self.assertEqual(numbers(main), [product[i][j] for j in range(columns) for i in range(rows)] + [columns])

    def test_wrong_sizes_stop_the_program(self):
        sizes = 'expect(a.columns == b.rows'
        for body, place, why in (
                ('print(dot([1.0], [1.0, 2.0]))', 'expect(a.len == b.len)', 'expected 1 == 2'),
                ('let m = matrix(-1, 2)', 'expect(rows >= 0', 'expectation failed'),
                ('let mut c = matrix(2, 2) multiply(matrix(2, 3), matrix(2, 2), mut c)', sizes, 'expectation failed'),
                ('let mut c = matrix(2, 3) multiply(matrix(2, 2), matrix(2, 2), mut c)', sizes, 'expectation failed'),
                ('print(largest(new [0 of 1.0]))', 'let mut found = list[0]', 'index out of range')):
            with self.subTest(body):
                done = run(f'fn main() {{ {body} }}')
                self.assertEqual((done.returncode, done.stdout), (101, ''))
                line = LIBRARY[:LIBRARY.index(place)].count('\n') + 1
                self.assertIn(f'trap: {why} at numbers:{line}:', done.stderr)


if __name__ == '__main__':
    unittest.main()
