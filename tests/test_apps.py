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


class Sort(unittest.TestCase):
    folder = APPS / 'sort'

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        built = anvil('build', cls.folder / 'sort.mend', '--with', cls.folder / 'bytes.c', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())
        c = Path(tmp.name) / 'c'
        subprocess.run([CC, '-std=c11', '-O2', str(cls.folder / 'others/sort.c'), str(cls.folder / 'bytes.c'), '-o', str(c)], check=True)
        cls.programs = {'Mend': [str(Path(tmp.name) / 'build/sort')], 'C': [str(c)],
                        'Python': [sys.executable, str(cls.folder / 'others/sort.py')]}

    def test_sorts_like_the_sort_of_the_system(self):
        rng = random.Random(1)
        words = [bytes(rng.choices(b'ab \t\x01\xff', k=rng.randrange(4))) for _ in range(5000)]
        inputs = [b'', b'\n', b'a', b'b\na', b'b\na\n', b'\n\nb\n\na', b'ab\na\nabc\na\n', b'a\x01\na\n', b'\xff\n\x01\na\n',
                  b'\n'.join(words), b'\n'.join(words[:1025]) + b'\n', b'\n'.join(sorted(words, reverse=True)),
                  # Exactly full before the last line feed, and grown several times.
                  b'b\n' + b'a' * 65534, b'b\n' + b'a' * 65533 + b'\n', bytes(rng.choices(b'ab\n', k=1_000_000))]
        for data in inputs:
            lines = data.split(b'\n')
            expected = b''.join(line + b'\n' for line in sorted(lines if lines[-1] else lines[:-1]))
            for name, command in {**self.programs, 'system': ['sort']}.items():
                with self.subTest(name, data=data[:20], size=len(data)):
                    done = subprocess.run(command, input=data, capture_output=True, env={**os.environ, 'LC_ALL': 'C'})
                    self.assertEqual((done.returncode, done.stderr), (0, b''))
                    self.assertTrue(done.stdout == expected, 'wrong order')

    def test_an_input_that_cannot_be_read_is_an_error(self):
        folder = os.open(self.folder, os.O_RDONLY)
        try:
            done = subprocess.run(self.programs['Mend'], stdin=folder, capture_output=True)
        finally:
            os.close(folder)
        self.assertEqual((done.returncode, done.stdout), (1, b''))
        self.assertIn(b'sort: ', done.stderr)

    def test_the_claims_hold_and_a_hidden_allocation_is_refused(self):
        done = anvil('run', self.folder / 'sort.mend', '--with', self.folder / 'bytes.c', '--test-claims', input=b'b\na\n')
        self.assertEqual((done.returncode, done.stdout), (0, b'a\nb\n'), done.stderr.decode())
        self.assertIn(b'no io held in 2 calls', done.stderr)
        source = (self.folder / 'sort.mend').read_text()
        changed = source.replace('    let mut i = start[a]\n', '    let copy = new bytes\n    let mut i = start[a]\n')
        self.assertNotEqual(changed, source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sort.mend'
            path.write_text(changed)
            checked = anvil('check', path)
        self.assertEqual(checked.returncode, 1)
        self.assertIn(b'after denies alloc', checked.stderr)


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


class NeuralNetwork(unittest.TestCase):
    folder = ROOT / 'experiments/007'

    def setUp(self):
        sys.path.insert(0, str(self.folder))
        self.addCleanup(sys.path.remove, str(self.folder))
        for name in ('run', 'reference'):  # other experiments use the same names
            sys.modules.pop(name, None)
        import reference
        import run
        self.reference, self.run_module = reference, run

    def test_agrees_with_automatic_differentiation(self):
        run, found = self.run_module, self.run_module.read(self.run_module.run(CC))
        for name, value in self.reference.results().items():
            with self.subTest(name):
                self.assertLess(run.distance(found[name], value) if isinstance(value, list) else abs(found[name] - value), 1e-12)
        self.assertLess(found['largest mistake'], 1e-8)
        self.assertEqual((found['right before'], found['right in training'], found['right']), (1088, 379, 1911))
        self.assertEqual(self.reference.baselines(), {'always outside': 1215, 'straight line': 1215})

    def test_a_wrong_slope_is_noticed(self):
        """Both checks have to find a mistake in the formulas, or they prove nothing."""
        run, text = self.run_module, (self.folder / 'network.mend').read_text()
        wrong = text.replace('/ (below * below)', '/ below').replace('round < 100', 'round < 5')
        self.assertEqual(wrong.count('/ (below * below)') + wrong.count('round < 100'), 0)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'network.mend').write_text(wrong)
            lines = subprocess.check_output([sys.executable, str(ROOT / 'compiler/anvil.py'), 'run', 'network.mend'], cwd=tmp, text=True).split()
        training, _, weights = self.reference.start()
        right = self.reference.slopes(self.reference.network, weights, training[0])
        self.assertGreater(run.distance([float(x) for x in lines[:33]], right), 0.01)
        self.assertGreater(float(lines[33]), 0.01)



class Classify(unittest.TestCase):
    folder = APPS / 'classify'

    def results(self, change=lambda text: text):
        text = (ROOT / 'lib/numbers.mend').read_text() + change((self.folder / 'classify.mend').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'classify.mend').write_text(text)
            done = anvil('run', 'classify.mend', cwd=tmp, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stdout.splitlines()
        return dict(zip(lines[::2], map(float, lines[1::2])))

    def test_learns_and_agrees_with_automatic_differentiation(self):
        sys.path.insert(0, str(self.folder))
        self.addCleanup(sys.path.remove, str(self.folder))
        sys.modules.pop('reference', None)
        import reference
        self.addCleanup(sys.modules.pop, 'reference')
        found = self.results()
        for name, value in reference.results().items():
            self.assertLess(abs(found[name] - value), 1e-12, name)
        self.assertLess(found['largest slope mistake'], 1e-9)
        # Every compiler and computer has to give exactly these digits.
        self.assertEqual(found['loss after 3000 rounds'], 0.06625863477003327)
        self.assertEqual((found['right, of 300 in training'], found['right, of 2000 unseen']), (300, 1915))

    def test_a_wrong_slope_is_noticed(self):
        def change(text):
            wrong = text.replace('(1.0 - h * h)', '(1.0 - h)').replace('round < 3000', 'round < 1')
            self.assertEqual(wrong.count('1.0 - h * h') + wrong.count('round < 3000'), 0)
            return wrong
        self.assertGreater(self.results(change)['largest slope mistake'], 0.001)


if __name__ == '__main__':
    unittest.main()
