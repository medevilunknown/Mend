"""lib/text.mend against Python, which reads and writes fractions exactly."""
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
BYTES = ROOT / 'apps/sort'
CC = os.environ.get('CC', 'cc')
decimal.getcontext().prec = 60
START = '''
import infinity, not_a_number from numbers
import Text, add_byte, add_bytes, add_fraction, add_integer, empty_text, make_room, read_number from text

@assume(no io, no alloc)
extern "bytes.h" fn read_input(mut bytes: [u8], from: i64, room: i64) -> i64

fn show(text: Text) {
    let mut i = 0
    while i < text.used {
        print(text.bytes[i])
        i = i + 1
    }
}
'''
# print writes the number with C, so a mistake in reading cannot hide behind the same mistake in writing.
READ = START + '''
fn main() {
    let mut input = empty_text()
    let mut size = 1
    while size > 0 {
        make_room(mut input, 65536)
        size = read_input(mut input.bytes, input.used, input.bytes.len - input.used)
        input.used = input.used + size
    }
    let mut from = 0
    let mut i = 0
    while i < input.used {
        if input.bytes[i] == u8(10) {
            let number = read_number(input.bytes, from, i)
            print(number.good)
            print(number.value)
            let mut text = empty_text()
            add_fraction(mut text, number.value)
            print(text.used)
            show(text)
            from = i + 1
        }
        i = i + 1
    }
}
'''


def run(main, *options, data=b'', action='run'):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'program.mend'
        path.write_text(main)
        for name in ('bytes.c', 'bytes.h'):
            (Path(tmp) / name).write_bytes((BYTES / name).read_bytes())
        done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), '--cc', CC, action, str(path), *options,
                               *(['--with', str(Path(tmp) / 'bytes.c')] if action == 'run' else [])],
                              input=data, capture_output=True)
    if done.returncode:
        raise AssertionError(done.stderr.decode()[-2000:])
    return done.stdout.decode().split()


def read(texts):
    """What Mend reads in each text, as (good, value, how it writes the value)."""
    words = iter(run(READ, data=b''.join(text + b'\n' for text in texts)))
    found = []
    for word in words:
        value = float(next(words))
        found.append((word == 'true', value, bytes(int(next(words)) for _ in range(int(next(words)))).decode()))
    return found


def written(x):
    """As print in Mend: rounded to the fewest digits that give x again.

    repr is one digit shorter for a few powers of two, where the shortest digits are not the nearest ones.
    """
    if 'e' in repr(x):
        return next(text for text in (f'{x:.{digits}e}' for digits in range(17)) if float(text) == x)
    return repr(x)[:-2] if repr(x).endswith('.0') else repr(x)


def bits(x):
    return struct.pack('<d', x)


def exactly(x):
    """Every decimal digit of a fraction."""
    top, bottom = x.numerator, x.denominator.bit_length() - 1
    digits = str(top * 5 ** bottom).rjust(bottom + 1, '0')
    return digits[:len(digits) - bottom] + '.' + digits[len(digits) - bottom:]


def cases():
    rng = random.Random(1)
    some = [x for x in (struct.unpack('<d', rng.randbytes(8) if hasattr(rng, 'randbytes') else bytes(rng.choices(range(256), k=8)))[0]
                        for _ in range(1500)) if math.isfinite(x)]
    some += [5e-324, 1e-323, 2.2250738585072014e-308, 2.225073858507201e-308, sys.float_info.max, 1e22, 1e23, 9007199254740993.0,
             9.5, 0.001, 0.0001, 0.00001, 123456789012345680.0, 1e16, 1e15, 9999999999999998.0, 0.0, -0.0]
    some += [2.0 ** n for n in range(-1074, 1024, 7)] + [10.0 ** n for n in range(-320, 309, 3)]
    yield from map(repr, some)
    for _ in range(1500):  # as they are in tables
        yield f'{rng.uniform(-1000, 1000):.{rng.randrange(18)}f}'
        yield str(rng.randrange(-10 ** rng.randint(1, 25), 10 ** 25) if rng.random() < .3 else rng.randrange(10 ** rng.randint(1, 19)))
        yield f'{rng.randrange(10 ** rng.randint(1, 30))}e{rng.randint(-345, 300)}'
    for x in [abs(x) for x in some[:200]] + [5e-324, 2.2250738585072014e-308, 1.0, 9007199254740992.0]:
        # The middle between two neighbours, and as little as possible to each side of it.
        middle = (Fraction(x) + Fraction(math.nextafter(x, math.inf) if hasattr(math, 'nextafter') else after(x))) / 2
        text = exactly(middle)
        yield from (text, text + '0' * 50 + '1', text[:-1] + '4' + '9' * 50)
    for _ in range(700):
        # 18 digits as close as possible to such a middle, and a middle with 17 digits.
        x = 10 ** rng.uniform(-6, 18)
        digits, power = f'{decimal.Decimal(x) + decimal.Decimal(after(x) - x) / 2:.17e}'.split('e')
        digits = int(digits.replace('.', ''))
        yield from (f'{digits + more}e{int(power) - 17}' for more in (-1, 0, 1))
        n, places = rng.randrange(2 ** 53 + 1, 2 ** 54, 2), rng.randint(0, 3)
        yield f'{decimal.Decimal(n) / 2 ** places:f}'
    yield from ('1' * 400, '0.' + '0' * 400 + '1', '0' * 900 + '1.5', '1' + '0' * 330 + 'e-330', '0.' + '0' * 330 + '1e331',
                '1e-99999999999999999999', '0e99999999999999999999', '179769313486231580793728971405301e277')


def after(x):
    return struct.unpack('<d', struct.pack('<q', struct.unpack('<q', struct.pack('<d', x))[0] + 1))[0]


class Text(unittest.TestCase):
    def test_reads_and_writes_the_nearest_fraction(self):
        texts = list(cases())
        self.assertGreater(len(texts), 6000)
        for text, (good, value, shown) in zip(texts, read([text.encode() for text in texts])):
            with self.subTest(text[:60]):
                expected = float(text)
                if math.isinf(expected):
                    self.assertFalse(good)
                    continue
                self.assertTrue(good)
                self.assertEqual(bits(value), bits(expected))
                self.assertEqual(shown, written(expected))

    def test_what_is_a_number(self):
        good = [b'1', b' 1', b'1\t ', b'+1', b'-1', b'1.', b'.5', b'-.5', b'1e3', b'1E+3', b'1.e-3', b'007', b'-0']
        bad = [b'', b' ', b'-', b'+', b'.', b'-.', b'e3', b'.e3', b'1e', b'1e+', b'1e3.5', b'1.2.3', b'1,5', b'1 2', b'--1', b'+-1', b'1x',
               b'x1', b'nan', b'inf', b'0x10', b'1_000', b'- 1', b'1\0', b'\xd9\xa1', b'1e309', b'-1e309', b'1e99999999999999999999']
        found = read(good + bad)
        self.assertEqual([number[0] for number in found], [True] * len(good) + [False] * len(bad))
        self.assertEqual([number[1] for number in found[:len(good)]], [float(text) for text in good])

    def test_integers_and_special_fractions(self):
        values = [0, 7, -7, 10, 100, -1234567890, 2 ** 63 - 1, -2 ** 63 + 1]
        main = START + '''
fn one(n: i64) { let mut text = empty_text() add_integer(mut text, n) show(text) print(u8(10)) }
fn other(x: f64) { let mut text = empty_text() add_fraction(mut text, x) show(text) print(u8(10)) }
fn main() { ''' + ' '.join(f'one({n})' for n in values) + ''' one(-9223372036854775807 - 1)
    other(infinity()) other(-infinity()) other(not_a_number()) other(-0.0) }'''
        found = bytes(map(int, run(main))).decode().split()
        self.assertEqual(found, [*map(str, values), str(-2 ** 63), 'inf', '-inf', 'nan', '-0'])

    def test_text_grows(self):
        found = run(START + '''
fn main() {
    let mut text = empty_text()
    let mut i = 0
    while i < 200 {
        add_byte(mut text, u8(i))
        i = i + 1
    }
    let part = [u8(1), u8(2), u8(3)]
    add_bytes(mut text, part, 1, 3)
    add_bytes(mut text, new [1000 of u8(9)], 0, 1000)
    show(text)
}''')
        self.assertEqual(list(map(int, found)), [*range(200), 2, 3, *[9] * 1000])


if __name__ == '__main__':
    unittest.main()
