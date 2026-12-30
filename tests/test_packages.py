"""mendlang add and mendlang packages, started the way a person starts them."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CC = os.environ.get('CC', 'cc')
ROWS = '''import is_comma from "bytes.mend"

pub struct Row { cells: i64 }

pub fn cells(line: str) -> i64 {
    let mut n = 1
    let mut i = 0
    while i < line.bytes.len {
        if is_comma(line.bytes[i]) { n = n + 1 }
        i = i + 1
    }
    return n
}

pub fn row(line: str) -> Row { return Row(cells: cells(line)) }

pub fn nothing(n: i64) { }

@test fn a_test() { print(cells("a,b")) }
'''
BYTES = 'pub fn is_comma(byte: u8) -> bool { return byte == ",".bytes[0] }\n'
TABLE = 'import cells from csv\npub fn wide(line: str) -> bool { return cells(line) > 3 }\n'


class Packages(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        (self.folder / 'app').mkdir()
        self.write('shared/csv/csv.mend', ROWS)
        self.write('shared/csv/bytes.mend', BYTES)
        self.write('shared/table/table.mend', TABLE)

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def mend(self, *words):
        """Status, output and errors, started in the folder of the program."""
        done = subprocess.run([str(ROOT / 'mendlang'), *words], cwd=self.folder / 'app', capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    def add(self, name='csv', *options):
        return self.mend('add', *options, name, f'../shared/{name}')

    def files(self):
        app = self.folder / 'app'
        return {path.relative_to(app).as_posix(): path.read_bytes() for path in app.rglob('*') if path.is_file()}

    def record(self):
        return json.loads((self.folder / 'app/packages.json').read_text())

    def refused(self, *parts, name='csv', then=0):
        """An update that stops, says why, and changes nothing. With --accept it goes ahead."""
        before = self.files()
        status, output, errors = self.add(name)
        self.assertEqual((status, output), (1, ''))
        for part in parts:
            self.assertIn(part, errors)
        self.assertIn(f'Nothing was changed. To accept this: mendlang add --accept {name} ../shared/{name}\n', errors)
        self.assertEqual(self.files(), before)
        status, output, errors = self.add(name, '--accept')
        self.assertEqual((status, errors), (then, ''))
        self.assertEqual(self.mend('packages')[0], 0)
        return output

    def test_add_and_use(self):
        self.write('shared/csv/LICENSE', 'free\n')
        self.write('shared/csv/notes.txt', 'not copied\n')
        self.write('shared/csv/.hidden/a.mend', 'not copied\n')
        self.write('shared/csv/packages/other/other.mend', 'not copied\n')
        self.assertEqual(self.add(), (0, 'csv: added 3 files from ../shared/csv\n  cells: arithmetic\n  row: arithmetic\n  nothing: none\n', ''))
        self.assertEqual(set(self.files()), {'packages.json', 'packages/csv/LICENSE', 'packages/csv/csv.mend', 'packages/csv/bytes.mend'})
        record = self.record()
        self.assertEqual(record['schema'], 'mend-packages/0')
        self.assertRegex(record['packages']['csv'].pop('sha256'), '^[0-9a-f]{64}$')
        self.assertEqual(record['packages'], {'csv': {'from': '../shared/csv', 'effects': {'cells': ['arithmetic'], 'row': ['arithmetic'], 'nothing': []}}})
        self.write('app/main.mend', 'import cells from csv\nfn main() { print(cells("a,b,c")) }\n')
        self.assertEqual(self.mend('run', '--cc', CC, 'main.mend'), (0, '3\n', ''))
        self.assertEqual(self.mend('packages'), (0, 'csv is as recorded\n', ''))
        self.assertEqual(self.add(), (0, 'csv: nothing new in ../shared/csv\n', ''))

    def test_an_update_with_more_effects_stops(self):
        """The example of the proposal: an added print changes no name and no type."""
        self.add()
        self.write('shared/csv/bytes.mend', BYTES.replace('return', 'print(byte) return'))
        output = self.refused('csv: 2 functions can do more than before\n  cells: io, in bytes.mend:1: ', '\n  row: io, in bytes.mend:1: ')
        self.assertTrue(output.startswith('csv: updated 2 files from ../shared/csv\n'), output)
        self.assertEqual(self.record()['packages']['csv']['effects']['cells'], ['io', 'arithmetic'])
        # Less is no reason to stop.
        self.write('shared/csv/bytes.mend', BYTES)
        self.assertEqual(self.add(), (0, 'csv: updated 2 files from ../shared/csv\n  cells: arithmetic, no longer io\n  row: arithmetic, no longer io\n  nothing: none\n', ''))

    def test_an_update_that_breaks_programs_stops(self):
        for change, reason in ((('nothing(n: i64)', 'nothing(n: f64)'), 'nothing is now fn(f64), was fn(i64)'),
                               (('nothing(n: i64)', 'nothing(mut n: [2 of [3 of i64]])'), 'nothing is now fn(mut [2 of [3 of i64]]), was fn(i64)'),
                               (('nothing(n: i64) { }', 'nothing(n: i64) -> [i64] { return new [n] }'), 'nothing is now fn(i64) -> [i64], was fn(i64)'),
                               (('nothing(n', 'something(n'), 'nothing is gone'), (('pub fn nothing', 'fn nothing'), 'nothing is gone'),
                               (('Row { cells: i64 }', 'Row { cells: i64, more: [2 of i64] }'), 'Row is now struct { cells: i64, more: [2 of i64] }, was struct { cells: i64 }')):
            with self.subTest(reason):
                self.write('shared/csv/csv.mend', ROWS)
                self.assertEqual(self.add('csv', '--accept')[0], 0)
                text = ROWS.replace(*change)
                if 'more' in text:
                    text = text.replace('Row(cells: cells(line))', 'Row(cells: cells(line), more: [1, 2])')
                self.write('shared/csv/csv.mend', text)
                self.refused(f'  {reason}\n')

    def test_a_structure_that_is_only_returned_counts(self):
        self.write('shared/csv/bytes.mend', BYTES + 'pub struct Pair { a: i64 }\npub fn pair() -> Pair { return Pair(a: 1) }\n')
        self.write('shared/csv/csv.mend', 'import pair, Pair from "bytes.mend"\npub fn first() -> Pair { return pair() }\n')
        self.add()
        self.write('shared/csv/bytes.mend', BYTES + 'pub struct Pair { b: i64 }\npub fn pair() -> Pair { return Pair(b: 1) }\n')
        self.refused('  Pair is now struct { b: i64 }, was struct { a: i64 }\n')

    def test_a_new_function_is_no_reason_to_stop(self):
        self.add()
        self.write('shared/csv/csv.mend', ROWS + 'pub fn more() { print(1) }\n')
        status, output, errors = self.add()
        self.assertEqual((status, errors), (0, ''))
        self.assertIn('  more: io, new\n', output)

    def test_a_copy_that_somebody_changed(self):
        self.add()
        self.write('app/packages/csv/csv.mend', ROWS + '// mine\n')
        self.assertEqual(self.mend('packages'), (1, '', 'csv: the copy is not as it was added\n'))
        self.refused('csv: the copy is not as it was added, and those changes would be lost\n')
        # A new file counts, and one that is gone.
        self.write('app/packages/csv/more.mend', '')
        self.assertEqual(self.mend('packages')[0], 1)
        self.refused('those changes would be lost')
        self.assertNotIn('packages/csv/more.mend', self.files())
        (self.folder / 'app/packages/csv/bytes.mend').unlink()
        self.assertEqual(self.mend('packages')[0], 1)
        self.refused('those changes would be lost')

    def test_a_copy_that_was_made_by_hand(self):
        self.write('app/packages/csv/csv.mend', ROWS)
        self.write('app/packages/csv/bytes.mend', BYTES)
        self.write('app/packages/csv/notes.txt', 'mine\n')
        self.assertEqual(self.mend('packages'), (1, '', 'csv: not in packages.json. Add it with mendlang add csv FOLDER\n'))
        self.assertEqual(self.add()[0], 0)
        self.write('app/packages/table/table.mend', TABLE + '// mine\n')
        self.refused('table: the copy was not made by mendlang add, and it differs\n', name='table')
        # What is not part of a package stays.
        self.assertEqual(self.files()['packages/csv/notes.txt'], b'mine\n')

    def test_files_that_are_gone_are_removed(self):
        self.add()
        self.write('shared/csv/csv.mend', ROWS.replace('import is_comma from "bytes.mend"', 'fn is_comma(byte: u8) -> bool { return byte == ",".bytes[0] }'))
        (self.folder / 'shared/csv/bytes.mend').unlink()
        self.assertEqual(self.add()[0], 0)
        self.assertEqual(set(self.files()), {'packages.json', 'packages/csv/csv.mend'})

    def test_packages_that_use_others(self):
        self.assertEqual(self.add('table'), (1, '', 'mendlang: table needs csv, which is not in the library or in packages. Add it first: mendlang add csv FOLDER\n'))
        self.assertEqual(self.files(), {})
        self.add()
        self.assertEqual(self.add('table')[0], 0)
        self.write('app/main.mend', 'import wide from table\nfn main() { print(wide("a,b")) }\n')
        self.assertEqual(self.mend('run', '--cc', CC, 'main.mend'), (0, 'false\n', ''))
        # An update of one can change what the other does, or break it.
        self.write('shared/csv/bytes.mend', BYTES.replace('return', 'print(byte) return'))
        self.refused('csv: 2 functions can do more than before\n', 'table: 1 function can do more than before\n  wide: io, in packages/csv/bytes.mend:1: ')
        self.assertEqual(self.record()['packages']['table']['effects'], {'wide': ['io', 'arithmetic']})
        # A break stops too. It can be accepted, because two packages may need each other's new version.
        self.write('shared/csv/csv.mend', ROWS.replace('fn cells(line: str)', 'fn cells(line: str, more: i64)').replace('cells(line)', 'cells(line, 1)').replace('"a,b"', '"a,b", 1'))
        before = self.files()
        status, _, errors = self.add()
        self.assertEqual((status, self.files()), (1, before))
        self.assertIn('  cells is now fn(str, i64) -> i64, was fn(str) -> i64\n', errors)
        self.assertIn('table: does not work with this csv\npackages/table/table.mend:2:', errors)
        self.assertEqual(self.add('csv', '--accept')[0], 0)
        status, output, errors = self.mend('packages')
        self.assertEqual((status, output), (1, 'csv is as recorded\n'))
        self.assertIn('packages/table/table.mend:2:', errors)
        self.write('shared/table/table.mend', TABLE.replace('cells(line)', 'cells(line, 1)'))
        self.assertEqual(self.add('table', '--accept')[0], 0)
        self.assertEqual(self.mend('packages')[0], 0)

    def test_what_cannot_be_added(self):
        self.write('shared/text/text.mend', 'pub fn f() { }')
        self.write('shared/wrong/wrong.mend', 'pub fn f() { print(x) }')
        self.write('shared/empty/empty.mend', 'fn f() { }')
        self.write('shared/native/native.mend', 'extern "math.h" fn floor(x: f64) -> f64\npub fn f() { }')
        self.write('shared/program/program.mend', 'pub fn f() { }\nfn main() { }')
        self.write('shared/nothing/other.mend', '')
        self.write('shared/linked/linked.mend', 'pub fn f() { }')
        (self.folder / 'shared/linked/secret.mend').symlink_to(self.folder / 'shared/csv/csv.mend')
        cases = {'text': 'text is a name of the library', 'nothing': '../shared/nothing has no nothing.mend', 'gone': 'there is no folder ../shared/gone',
                 'empty': 'empty.mend has no pub fn or pub struct', 'native': 'a package cannot call C, and native.mend declares floor',
                 'program': 'a package has no main, and program.mend has one', 'linked': 'secret.mend is a link',
                 'Csv': 'a package has a name of lower-case letters, digits and _, found Csv', '9a': 'found 9a', '../csv': 'found ../csv',
                 'system': 'system is a name of the library', 'while': 'while is a word of the language'}
        for name, message in cases.items():
            for options in ((), ('--accept',)):
                with self.subTest(name, options=options):
                    status, output, errors = self.add(name, *options)
                    self.assertEqual((status, output), (1, ''))
                    self.assertTrue(errors.startswith('mendlang: ') and message in errors, errors)
        status, _, errors = self.add('wrong')
        self.assertEqual(status, 1)
        self.assertIn('error[E0', errors)
        self.assertEqual(self.files(), {})
        self.add()
        self.assertIn('is the copy itself', self.mend('add', 'csv', 'packages/csv')[2])

    def test_words(self):
        for words in (['add'], ['add', 'csv'], ['add', 'csv', 'a', 'b'], ['add', '--other', 'csv', 'a'], ['packages', 'csv']):
            with self.subTest(words):
                status, output, errors = self.mend(*words)
                self.assertEqual((status, output), (2, ''))
                self.assertTrue(errors.startswith('usage: mendlang ' + words[0]), errors)
        self.assertIn('  add ', self.mend('--help')[1])

    def test_no_packages(self):
        self.assertEqual(self.mend('packages'), (1, '', 'mendlang: this folder has no packages\n'))

    def test_a_record_that_is_wrong(self):
        self.add()
        good = self.record()
        for text in ('{', '[]', '{"schema": "mend-packages/1", "packages": {}}', '{"schema": "mend-packages/0", "packages": {"csv": {}}}',
                     json.dumps(good).replace('"csv"', '"../csv"')):
            with self.subTest(text[:60]):
                self.write('app/packages.json', text)
                before = self.files()
                for words in (['packages'], ['add', '--accept', 'csv', '../shared/csv']):
                    status, output, errors = self.mend(*words)
                    self.assertEqual((status, output), (1, ''))
                    self.assertTrue(errors.startswith('mendlang: packages.json'), errors)
                self.assertEqual(self.files(), before)

    def test_a_copy_that_is_gone_or_does_more_than_recorded(self):
        self.add()
        record = self.record()
        record['packages']['csv']['effects']['cells'] = []
        self.write('app/packages.json', json.dumps(record))
        status, output, errors = self.mend('packages')
        self.assertEqual((status, output), (1, ''))
        self.assertIn('csv: 1 function can do more than recorded\n  cells: arithmetic, in csv.mend:', errors)
        for path in (self.folder / 'app/packages/csv').iterdir():
            path.unlink()
        self.assertEqual(self.mend('packages'), (1, '', 'csv: the copy is gone\n'))
        self.assertEqual(self.add()[0], 1)
        self.assertEqual(self.add('csv', '--accept')[0], 0)
        self.assertEqual(self.mend('packages')[0], 0)


if __name__ == '__main__':
    unittest.main()
