"""Build the applications in apps/ and compare them with what they should print."""
import csv
import gzip
import io
import json
import os
import random
import shutil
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


class Rules(unittest.TestCase):
    def test_what_holds_for_every_input(self):
        """The tests in the applications themselves."""
        files = [*(str(APPS / f'{name}/{name}.mend') for name in ('wc', 'sort', 'summary', 'unpack')), str(ROOT / 'shared/csv/csv.mend')]
        done = subprocess.run([str(ROOT / 'mendlang'), 'test', '--cc', CC, *files], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ''), done.stdout[-2000:])
        self.assertEqual([line for line in done.stdout.splitlines() if line.endswith(' passed') and line[0].isdigit()],
                         ['2 passed', '3 passed', '2 passed', '3 passed', '3 passed'])

    def test_packages_are_as_recorded(self):
        """The copies in the programs are those of shared, so a change there has to be added to each."""
        for name in 'summary', 'columns':
            with self.subTest(name):
                done = subprocess.run([str(ROOT / 'mendlang'), 'packages'], cwd=APPS / name, capture_output=True, text=True)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, 'csv is as recorded\n', ''))
                self.assertEqual((APPS / name / 'packages/csv/csv.mend').read_bytes(), (ROOT / 'shared/csv/csv.mend').read_bytes())


class WordCount(unittest.TestCase):
    folder = APPS / 'wc'

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        built = anvil('build', cls.folder / 'wc.mend', cwd=tmp.name)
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
        self.assertIn(b'cannot read: ', done.stderr)

    def test_the_interpreter_counts_too(self):
        done = anvil('interpret', self.folder / 'wc.mend', input=b' one  two\nthree\n')
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b'2\n3\n16\n', b''))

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
        built = anvil('build', cls.folder / 'sort.mend', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())
        c = Path(tmp.name) / 'c'
        subprocess.run([CC, '-std=c11', '-O2', str(cls.folder / 'others/sort.c'), str(cls.folder / 'others/bytes.c'), '-o', str(c)], check=True)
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
        self.assertIn(b'cannot read: ', done.stderr)

    def test_a_hidden_allocation_is_refused(self):
        source = (self.folder / 'sort.mend').read_text()
        changed = source.replace('    let mut i = start[a]\n', '    let copy = new bytes\n    let mut i = start[a]\n')
        self.assertNotEqual(changed, source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sort.mend'
            path.write_text(changed)
            checked = anvil('check', path)
        self.assertEqual(checked.returncode, 1)
        self.assertIn(b'after denies alloc', checked.stderr)


class Summary(unittest.TestCase):
    folder = APPS / 'summary'

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        built = anvil('build', cls.folder / 'summary.mend', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())
        c = Path(tmp.name) / 'c'
        subprocess.run([CC, '-std=c11', '-O2', str(cls.folder / 'others/summary.c'), str(cls.folder / 'others/input.c'), '-o', str(c), '-lm'], check=True)
        cls.mend = [str(Path(tmp.name) / 'build/summary')]
        cls.programs = {'Mend': cls.mend, 'C': [str(c)]}
        if shutil.which('rustc'):
            rust = Path(tmp.name) / 'rust'
            subprocess.run(['rustc', '--edition=2021', '-O', str(cls.folder / 'others/summary.rs'), '-o', str(rust)], check=True)
            cls.programs['Rust'] = [str(rust)]
        cls.programs['Python'] = [sys.executable, str(cls.folder / 'others/summary.py')]

    def summary(self, data):
        done = subprocess.run(self.mend, input=data, capture_output=True)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        return done.stdout

    def test_a_small_table(self):
        head = b'column,numbers,empty,other,sum,average,smallest,largest\n'
        self.assertEqual(self.summary(b''), head)
        self.assertEqual(self.summary(b'\xef\xbb\xbf"na,me",age,x\r\nBob,30,0.5\r\n"Al ""x""\nb",41,-2\r\n\r\nZ,\r\nY,"7",1e400'),
                         head + b'"na,me",0,0,4,,,,\nage,3,1,0,78,26,7,41\nx,2,1,1,-1.5,-0.75,-2,0.5\n')
        self.assertEqual(self.summary(b'a\n24.96\n24.96\n24.96\n'), head + b'a,3,0,0,74.88,24.96,24.96,24.96\n')
        # Plain addition would give 0.
        self.assertEqual(self.summary(b'a\n1e100\n1\n-1e100\n'), head + b'a,3,0,0,1,0.3333333333333333,-1e+100,1e+100\n')

    def test_agrees_with_the_csv_module_of_python(self):
        rng = random.Random(1)
        inputs = [b'a', b'a\n', b'\n\na,b\n1\n', b'a\n""\n', b'a,\n,\n', b'"a\r\nb","c""d"\r\n1,2\r\n', b'a\n 5\t\n+.5\n5.\n.\n1 2\n',
                  # Rounding the sum must not put the average below or above all numbers.
                  b'a\n24.96\n24.96\n24.96\n', b'a\n-24.96\n-24.96\n-24.96\n',
                  b'a\n1e308\n1e308\n', b'a\n-0\n', b'a\nx"y\n', b'\xff,\xc3\xa9\n1,2\n', b'\xef\xbb\xbf\n1\n',
                  # Cells and lines across the end of a block, and cells and headers that make memory grow.
                  b'a,b\n' + b'x' * 65530 + b',12345678\n', b'a\n"' + b'""' * 70000 + b'"\n7\n',
                  ','.join(map(str, range(1000))).encode() + b'\n' + b','.join([b'2.5'] * 999) + b'\n']
        cells = ['', ' ', '1', '-2.5', '1e3', 'x', '"3"', '""', '"a,b"', '"say ""hi"""', '"two\nlines"', '"\r\n"', 'nan', '0x1', '1.7976931348623157e308']
        for _ in range(150):
            columns, end = rng.randint(1, 5), rng.choice(('\n', '\r\n'))
            lines = [','.join(rng.choice(cells) if rng.random() < .6 else repr(rng.uniform(-9, 9) * 10 ** rng.randint(-9, 18))
                              for _ in range(columns if line == 0 else rng.randint(1, columns))) for line in range(rng.randint(1, 40))]
            inputs.append((end.join(lines) + rng.choice(('', end))).encode())
        for data in inputs:
            results = {name: subprocess.run(command, input=data, capture_output=True) for name, command in self.programs.items()}
            for name, done in results.items():
                with self.subTest(name, data=data[:60], size=len(data)):
                    self.assertEqual((done.returncode, done.stderr), (0, b''))
                    self.assertEqual(done.stdout, results['Python'].stdout)

    def test_a_broken_table_is_an_error(self):
        for data, message in ((b'a,b\n1,2\n\n1,2,3\n', b'line 4: more cells than the first line has'),
                              (b'a\n"x"y\n', b'line 2: text after a closing quote'),
                              (b'a\n"x"\ry\n', b'line 2: text after a closing quote'),
                              (b'a\n"x"\r"y"\n', b'line 2: text after a closing quote'),
                              (b'a\n"x\ny\n\n', b'line 2: a quote that is never closed')):
            for name, command in self.programs.items():
                if name != 'Python':  # its module accepts some of these
                    with self.subTest(name, data=data):
                        done = subprocess.run(command, input=data, capture_output=True)
                        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, b'', b'summary: ' + message + b'\n'))

    def test_takes_the_name_of_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            table = b'a,b\n1,x\n2.5,\n'
            (folder / 'my table.csv').write_bytes(table)
            (folder / 'broken.csv').write_bytes(b'a\n1,2\n')
            (folder / 'empty.csv').write_bytes(b'')

            def run(*names, data=b'z\n9\n'):
                done = subprocess.run([*self.mend, *names], cwd=tmp, input=data, capture_output=True)
                return done.returncode, done.stdout, done.stderr
            self.assertEqual(run('my table.csv'), (0, self.summary(table), b''))
            self.assertEqual(run('empty.csv'), (0, self.summary(b''), b''))
            self.assertEqual(run('gone.csv'), (1, b'', b'summary: gone.csv: does not exist\n'))
            self.assertEqual(run('.'), (1, b'', b'summary: .: is a folder\n'))
            self.assertEqual(run('broken.csv'), (1, b'', b'summary: line 2: more cells than the first line has\n'))
            self.assertEqual(run('a', 'b'), (1, b'', b'summary: give the name of one file, or none to read standard input\n'))
            interpreted = subprocess.run([sys.executable, str(ANVIL), 'interpret', str(self.folder / 'summary.mend'), '--', 'my table.csv'],
                                         cwd=tmp, capture_output=True)
            self.assertEqual((interpreted.returncode, interpreted.stdout, interpreted.stderr), (0, self.summary(table), b''))

    def test_printing_a_cell_is_refused(self):
        source = (self.folder / 'summary.mend').read_text()
        changed = source.replace('        number(value) { ', '        number(value) { print(value) ')
        self.assertNotEqual(changed, source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'summary.mend'
            path.write_text(changed)
            shutil.copytree(self.folder / 'packages', Path(tmp) / 'packages')
            checked = anvil('check', path)
        self.assertEqual(checked.returncode, 1)
        self.assertIn(b'add_cell denies io', checked.stderr)


class Columns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        built = anvil('build', APPS / 'columns/columns.mend', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())

    def run_with(self, data, *names):
        (self.folder / 't.csv').write_bytes(data)
        done = subprocess.run(['build/columns', 't.csv', *names], cwd=self.folder, capture_output=True)
        return done.returncode, done.stdout, done.stderr

    def test_a_small_table(self):
        self.assertEqual(self.run_with(b'name,age,"home, town"\r\nAsha,31,"Pune ""East"""\n\nRavi', 'home, town', 'name'),
                         (0, b'"home, town",name\n"Pune ""East""",Asha\n,Ravi\n', b''))
        # An empty line would not be read as a line again.
        self.assertEqual(self.run_with(b'a,b\n,1\n', 'a'), (0, b'a\n""\n', b''))

    def test_agrees_with_the_csv_module_of_python(self):
        rng = random.Random(2)
        cells = ['', ' ', '1', 'x', 'é', 'a,b', 'say "hi"', 'two\nlines', '\r', '"', ',', 'x' * 70000]
        for case in range(60):
            width = rng.randint(1, 20)
            table = [[f'c{n}' for n in range(width)]] + [[rng.choice(cells[:-1 if case else None]) for _ in range(width)] for _ in range(rng.randint(0, 30))]
            end, quoting = rng.choice((('\n', csv.QUOTE_ALL), ('\n', csv.QUOTE_MINIMAL), ('\r\n', csv.QUOTE_MINIMAL)))
            if (end, quoting) == ('\n', csv.QUOTE_MINIMAL):
                # Before Python 3.13 a CR gets no quotes here, and at the end of a line it would be a part of the line end.
                table = [[cell.replace('\r', 'x') for cell in row] for row in table]
            text = io.StringIO()
            csv.writer(text, lineterminator=end, quoting=quoting).writerows(table)
            chosen = [rng.randrange(width) for _ in range(rng.randint(1, 5))]
            with self.subTest(case):
                status, output, errors = self.run_with(text.getvalue().encode(), *(f'c{n}' for n in chosen))
                self.assertEqual((status, errors), (0, b''))
                self.assertEqual(list(csv.reader(io.StringIO(output.decode(), newline=''))), [[row[n] for n in chosen] for row in table])

    def test_errors(self):
        for data, names, message in ((b'a,b\n1,2\n', ('c',), b'c: no column has this name'), (b'a,b\n1,2,3\n', ('a',), b'line 2: more cells than the first line has'),
                                     (b'a\n"x\n', ('a',), b'line 2: a quote that is never closed'), (b'\n', ('a',), b't.csv: there is no table in it'),
                                     (b'a\n', (), b'give the name of a file and of one or more columns')):
            with self.subTest(message):
                status, _, errors = self.run_with(data, *names)
                self.assertEqual((status, errors), (1, b'columns: ' + message + b'\n'))
        done = subprocess.run(['build/columns', 'gone.csv', 'a'], cwd=self.folder, capture_output=True)
        self.assertEqual((done.returncode, done.stderr), (1, b'columns: gone.csv: does not exist\n'))


class Unpack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        built = anvil('build', APPS / 'unpack/unpack.mend', cwd=tmp.name)
        if built.returncode:
            raise AssertionError(built.stderr.decode())

    def run_with(self, data, *names):
        done = subprocess.run(['build/unpack', *names], input=data, cwd=self.folder, capture_output=True)
        return done.returncode, done.stdout, done.stderr

    @staticmethod
    def packed(data, level=9, strategy=zlib.Z_DEFAULT_STRATEGY, flush=0):
        """A gzip file. flush ends a block after so many bytes."""
        packer = zlib.compressobj(level, zlib.DEFLATED, 31, 9, strategy)
        parts = [data[i:i + flush] for i in range(0, len(data), flush)] if flush else [data]
        return b''.join(packer.compress(part) + (packer.flush(zlib.Z_FULL_FLUSH) if flush else b'') for part in parts) + packer.flush()

    @staticmethod
    def texts():
        rng = random.Random(4)
        words = [bytes(rng.choices(b'abcdefghij', k=rng.randint(1, 9))) for _ in range(300)]
        block = rng.randbytes(32768)
        return {'nothing': b'', 'one byte': b'x', 'one byte often': b'x' * 200_000, 'every byte': bytes(range(256)) * 3,
                'words': b' '.join(rng.choices(words, k=60_000)), 'noise': rng.randbytes(150_000),
                'as far back as possible': block * 3, 'one buffer': rng.randbytes(65536), 'few letters': bytes(rng.choices(b'ab', k=70_000))}

    def test_unpacks_what_zlib_packs(self):
        strategies = {'usual': zlib.Z_DEFAULT_STRATEGY, 'no repeats': zlib.Z_HUFFMAN_ONLY, 'runs': zlib.Z_RLE, 'fixed code': zlib.Z_FIXED}
        for name, data in self.texts().items():
            for level, strategy, flush in ((0, 'usual', 0), (1, 'usual', 0), (9, 'usual', 0), (9, 'usual', 9000),
                                           (6, 'no repeats', 0), (6, 'runs', 0), (6, 'fixed code', 0)):
                with self.subTest(name, level=level, strategy=strategy, flush=flush):
                    found = self.run_with(self.packed(data, level, strategies[strategy], flush))
                    self.assertTrue(found == (0, data, b''), (found[0], len(found[1]), found[2]))

    def test_the_programs_it_is_compared_with(self):
        for name, options in ('with', ()), ('without', ('-DNO_BITS',)):
            subprocess.run([CC, '-std=c11', '-O2', *options, str(APPS / 'unpack/others/unpack.c'), '-o', str(self.folder / name)], check=True)
            for text, data in self.texts().items():
                with self.subTest(name, text=text):
                    done = subprocess.run([str(self.folder / name)], input=self.packed(data), capture_output=True)
                    self.assertTrue((done.returncode, done.stdout, done.stderr) == (0, data, b''), done.stderr)

    def test_names_and_several_parts(self):
        rest = self.packed(b'hello\n')[10:]
        start = b'\x1f\x8b\x08'
        for flags, more in ((0, b''), (1, b''), (4, b'\x03\x00abc'), (8, b'a.txt\0'), (16, b'a comment\0'), (2, b'\x12\x34'),
                            (31, b'\x01\x00xa.txt\0a comment\0\x12\x34')):
            with self.subTest(flags):
                self.assertEqual(self.run_with(start + bytes([flags]) + bytes(6) + more + rest), (0, b'hello\n', b''))
        self.assertEqual(self.run_with(self.packed(b'one ') + self.packed(b'') + self.packed(b'two')), (0, b'one two', b''))

    def test_takes_the_name_of_a_file(self):
        (self.folder / 'a.gz').write_bytes(self.packed(b'hello'))
        self.assertEqual(self.run_with(b'', 'a.gz'), (0, b'hello', b''))
        status, output, errors = self.run_with(b'', 'missing.gz')
        self.assertEqual((status, output), (1, b''))
        self.assertTrue(errors.startswith(b'unpack: missing.gz: '), errors)
        self.assertEqual(self.run_with(b'', 'a.gz', 'b.gz'), (1, b'', b'unpack: give the name of one file, or none to read the input\n'))

    def test_errors(self):
        good = self.packed(b'hello')
        start = good[:10]
        early, code = b'the file ends too early', b'a code that nothing stands for'
        for data, message in ((b'', early), (b'hello, this is text', b'this is not a gzip file'), (good[:2] + b'\x07' + good[3:], b'packed in a way that this program does not know'),
                              (good[:3] + b'\x20' + good[4:], b'packed in a way that this program does not know'),
                              (good[:-8] + bytes(4) + good[-4:], b'the checksum is wrong'), (good[:-4] + bytes(4), b'the length is wrong'),
                              (good + b'more', b'this is not a gzip file'), (start + b'\x07', b'a block of an unknown kind'),
                              (start + b'\x01\x05\x00\x00\x00', b'the length of a block is wrong'),
                              # The last block, with the fixed code: a repeat of three bytes, one byte back.
                              (start + b'\x03\x02', b'a repeat of bytes before the start')):
            with self.subTest(message, data=data):
                self.assertEqual(self.run_with(data)[::2], (1, b'unpack: ' + message + b'\n'))
        for end in range(len(good)):
            with self.subTest(end=end):
                self.assertEqual(self.run_with(good[:end])[::2], (1, b'unpack: ' + early + b'\n'))
        self.assertEqual(self.run_with(start + b'\x1b' + b'\xff' * 9)[::2], (1, b'unpack: ' + code + b'\n'))

    def test_damaged_files_are_refused_like_python_does(self):
        rng = random.Random(5)
        words = b' '.join(rng.choices([b'ab', b'cde', b'fghij', b'k', b'lmnopqr', b'\xff\x00'], k=400))
        files = [self.packed(words), self.packed(words, 6, zlib.Z_FIXED), self.packed(words, 0), self.packed(rng.randbytes(300), 9, zlib.Z_HUFFMAN_ONLY)]
        refused = 0
        for case in range(400):
            data = bytearray(rng.choice(files))
            # Changes near the start hit the codes, which have the most rules.
            for _ in range(rng.randint(1, 3)):
                data[rng.randrange(10, rng.choice((14, 40, len(data))))] ^= 1 << rng.randrange(8)
            try:
                expected = (0, gzip.decompress(data), b'')
            except (OSError, EOFError, zlib.error):
                expected = None
            with self.subTest(case, data=data.hex() if len(data) < 500 else case):
                status, output, errors = self.run_with(bytes(data))
                if expected:
                    self.assertEqual((status, output, errors), expected)
                else:
                    refused += 1
                    self.assertEqual((status, errors[:8], errors[-1:]), (1, b'unpack: ', b'\n'), errors)
        self.assertGreater(refused, 300)


class WithoutC(unittest.TestCase):
    def test_no_promise_depends_on_c(self):
        for name in 'wc', 'sort', 'summary', 'columns':
            with self.subTest(name):
                graph = json.loads(anvil('graph', APPS / name / f'{name}.mend').stdout)
                results = {promise['result'] for function in graph['functions'] for promise in function['denies']}
                self.assertEqual(results, {'verified'})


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
        text = change((self.folder / 'classify.mend').read_text())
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
        self.assertEqual(found['loss after 3000 rounds'], 0.06625863477003326)
        self.assertEqual((found['right, of 300 in training'], found['right, of 2000 unseen']), (300, 1915))

    def test_a_wrong_slope_is_noticed(self):
        def change(text):
            wrong = text.replace('(1.0 - h * h)', '(1.0 - h)').replace('round < 3000', 'round < 1')
            self.assertEqual(wrong.count('1.0 - h * h') + wrong.count('round < 3000'), 0)
            return wrong
        self.assertGreater(self.results(change)['largest slope mistake'], 0.001)


if __name__ == '__main__':
    unittest.main()
