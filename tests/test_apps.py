"""Build the applications in apps/ and compare them with what they should print."""
import os
import random
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANVIL = ROOT / 'compiler/anvil.py'
APPS = ROOT / 'apps'
CC = os.environ.get('CC', 'cc')


def anvil(*args, **options):
    return subprocess.run([sys.executable, str(ANVIL), '--cc', CC, *map(str, args)], capture_output=True, **options)


class WordCount(unittest.TestCase):
    folder = APPS / 'wc'

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        built = anvil('build', cls.folder / 'wc.mend', '--with', cls.folder / 'input.c', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())
        c = Path(tmp.name) / 'c'
        subprocess.run([CC, '-std=c11', '-O2', str(cls.folder / 'others/wc.c'), '-o', str(c)], check=True)
        cls.programs = {'Mend': [str(Path(tmp.name) / 'build/wc')], 'C': [str(c)],
                        'Python': [sys.executable, str(cls.folder / 'others/wc.py')]}

    def test_counts(self):
        rng = random.Random(1)
        inputs = [b'', b'\n', b'one', b' one  two\nthree\n', b'a\tb\vc\fd\re\n', bytes(range(256)),
                  b'x' * 65536 + b'y z', b'x' * 65535 + b' y', b'x' * 65536 + b' y', b' ' * 65536 + b'y',
                  bytes(rng.choices(b'ab \n\t\xff\x00', k=200_000))]
        for data in inputs:
            expected = f'{data.count(10)}\n{len(data.split())}\n{len(data)}\n'.encode()
            for name, command in self.programs.items():
                with self.subTest(name, data=data[:20], size=len(data)):
                    done = subprocess.run(command, input=data, capture_output=True)
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (0, expected, b''))

    def test_an_input_that_cannot_be_read_is_an_error(self):
        folder = os.open(self.folder, os.O_RDONLY)
        try:
            done = subprocess.run(self.programs['Mend'], stdin=folder, capture_output=True)
        finally:
            os.close(folder)
        self.assertEqual((done.returncode, done.stdout), (1, b''))
        self.assertIn(b'wc: ', done.stderr)

    def test_output_inside_the_counting_is_refused(self):
        source = (self.folder / 'wc.mend').read_text()
        changed = source.replace('        let byte = i64(block[i])\n', '        let byte = i64(block[i])\n        print(byte)\n')
        self.assertNotEqual(changed, source)
        checked = self.check(changed)
        self.assertEqual(checked.returncode, 1)
        self.assertIn(b'E0400', checked.stdout + checked.stderr)

    def check(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'wc.mend'
            path.write_text(source)
            return anvil('check', path)


class Zlib(unittest.TestCase):
    def test_round_trip(self):
        found = subprocess.run([CC, '-x', 'c', '-', '-lz', '-o', os.devnull], capture_output=True,
                               input=b'#include <zlib.h>\nint main(void) { return !zlibVersion(); }')
        if found.returncode:
            self.skipTest('zlib is not installed for the C compiler')
        folder = APPS / 'zlib'
        done = anvil('run', folder / 'roundtrip.mend', '--with', folder / 'bytes.c', '--lib', 'z', '--test-claims')
        data = bytes(97 + i * i % 26 for i in range(4000))
        self.assertEqual((done.returncode, done.stdout.decode()),
                         (0, f'{len(zlib.decompress(zlib.compress(data)))}\ntrue\ntrue\ntrue\n'), done.stderr.decode())
        self.assertEqual(done.stderr.count(b'no io held in 1 call'), 3)


class LanguageModel(unittest.TestCase):
    def test_agrees_with_the_reference(self):
        folder = ROOT / 'experiments/006'
        sys.path.insert(0, str(folder))
        try:
            import corpus
            import reference
            import run
        finally:
            sys.path.remove(str(folder))
        with tempfile.TemporaryDirectory() as tmp:
            program = run.build(CC, tmp)
            tested = corpus.TEST['jobs'][:20_000]
            for name, training in run.cases().items():
                with self.subTest(name):
                    self.assertEqual(run.differences(run.run(program, training, tested), reference.results(training, tested)), [])
            # Predicting nothing is not an error.
            self.assertEqual(run.run(program, b'ab', b'')['pairs'], 0)


if __name__ == '__main__':
    unittest.main()
