"""mendlang add and mendlang packages, started the way a person starts them."""
import json
import os
import subprocess
import sys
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

    def test_an_enumeration_counts(self):
        """With one more case, a match in a program may miss it. The order matters to nobody, but is part of what is written."""
        first = 'import State from "bytes.mend"\npub fn first() -> State { return State.a }\n'
        self.write('shared/csv/csv.mend', first)
        self.write('shared/csv/bytes.mend', 'pub enum State { a, b }\n')
        self.add()
        self.write('shared/csv/bytes.mend', 'pub enum State { a, b, c }\n')
        self.refused('  State is now enum { a, b, c }, was enum { a, b }\n')
        self.write('shared/csv/csv.mend', 'pub enum Only { a }\n')
        self.assertEqual(self.add('csv', '--accept')[0], 0)

    def test_the_fields_of_cases_count(self):
        self.write('shared/csv/csv.mend', 'pub struct Pair { a: i64 }\npub enum Found { at(pair: Pair, n: i64), nothing }\npub fn first() -> Found { return Found.nothing }\n')
        self.add()
        self.write('shared/csv/csv.mend', 'pub struct Pair { b: i64 }\npub enum Found { at(pair: Pair), nothing }\npub fn first() -> Found { return Found.nothing }\n')
        self.refused('  Found is now enum { at(pair: Pair), nothing }, was enum { at(pair: Pair, n: i64), nothing }\n'
                     '  Pair is now struct { b: i64 }, was struct { a: i64 }\n')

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
        self.assertEqual(self.mend('packages'), (1, '', 'csv: not in packages.json. Add it with mendlang add csv PLACE\n'))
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
        self.assertEqual(self.add('table'), (1, '', 'mendlang: table needs csv, which is not in the library or in packages. Add it first: mendlang add csv PLACE\n'))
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
                 'empty': 'empty.mend has no pub fn, pub struct or pub enum', 'native': 'a package cannot call C, and native.mend declares floor',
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



class Repositories(Packages):
    """Packages from Git. The address is one that does not exist, and the settings of Git lead it to a folder here."""
    URL = 'https://example.invalid/tools.git'

    def setUp(self):
        super().setUp()
        self.format = 'sha1'
        self.tools = self.folder / 'tools'

    def git(self, *words, **options):
        names = ['-c', 'user.name=T', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false']
        return subprocess.run(['git', *names, *words], cwd=self.tools, check=True, capture_output=True, text=True, **options).stdout.strip()

    def commit(self, files=None):
        """A new commit with these files besides those that are there. The first one makes the repository."""
        if not self.tools.exists():
            self.tools.mkdir()
            self.git('init', '-q', '-b', 'main', '--object-format=' + self.format)
            files = {'lib/csv/csv.mend': ROWS, 'lib/csv/bytes.mend': BYTES, 'lib/csv/LICENSE': 'free\n', 'README.md': 'not copied\n', **(files or {})}
        for name, text in (files or {}).items():
            self.write('tools/' + name, text)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'c')
        return self.git('rev-parse', 'HEAD')

    def mend(self, *words, **settings):
        env = {**os.environ, 'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': f'url.file://{self.tools}.insteadOf', 'GIT_CONFIG_VALUE_0': self.URL, **settings}
        done = subprocess.run([str(ROOT / 'mendlang'), *words], cwd=self.folder / 'app', capture_output=True, text=True, env=env)
        return done.returncode, done.stdout, done.stderr

    def fetch(self, *options, name='csv', folder='lib/csv'):
        return self.mend('add', *options, '--folder', folder, name, self.URL)

    def test_add_from_a_repository(self):
        for self.format in 'sha1', 'sha256':
            with self.subTest(self.format):
                self.tools = self.folder / self.format
                self.tools.mkdir()
                self.git('init', '-q', '-b', 'main', '--object-format=' + self.format)
                for name, text in (('lib/csv/csv.mend', ROWS), ('lib/csv/bytes.mend', BYTES), ('lib/csv/LICENSE', 'free\n')):
                    self.write(f'{self.format}/{name}', text)
                self.git('add', '-A')
                self.git('commit', '-q', '-m', 'c')
                commit = self.git('rev-parse', 'HEAD')
                status, output, errors = self.fetch()
                self.assertEqual((status, errors), (0, ''))
                self.assertIn(f' 3 files from {self.URL}, folder lib/csv, commit {commit[:12]}\n', output)
                entry = self.record()['packages']['csv']
                self.assertEqual((entry['from'], entry['folder'], entry['commit']), (self.URL, 'lib/csv', commit))
                self.assertEqual(self.files()['packages/csv/csv.mend'], ROWS.encode())
                self.assertNotIn('README.md', self.files())
                self.assertEqual(self.mend('packages'), (0, 'csv is as recorded\n', ''))

    def test_the_package_can_be_the_whole_repository(self):
        self.commit({'csv.mend': 'pub fn one() -> i64 { return 1 }\n'})
        self.assertEqual(self.mend('add', 'csv', self.URL)[0], 0)
        self.assertNotIn('folder', self.record()['packages']['csv'])
        self.assertIn('packages/csv/README.md', self.files())

    def test_what_is_accepted_is_what_was_looked_at(self):
        """Between the two commands somebody could change the repository."""
        first = self.commit()
        self.assertEqual(self.fetch()[0], 0)
        second = self.commit({'lib/csv/bytes.mend': BYTES.replace('return', 'print(byte) return')})
        before = self.files()
        status, output, errors = self.fetch()
        self.assertEqual((status, output, self.files()), (1, '', before))
        self.assertIn('2 functions can do more than before', errors)
        command = errors.splitlines()[-1].split(': ', 1)[1].split()
        self.assertEqual(command, ['mendlang', 'add', '--accept', '--at', second, '--folder', 'lib/csv', 'csv', self.URL])
        self.commit({'lib/csv/csv.mend': ROWS + 'pub fn worse() { print(1) }\n'})
        self.assertEqual(self.mend(*command[1:])[0], 0)
        self.assertEqual(self.record()['packages']['csv']['commit'], second)
        self.assertNotIn(b'worse', self.files()['packages/csv/csv.mend'])
        self.assertEqual(self.fetch('--at', first)[0], 0)
        self.assertEqual(self.record()['packages']['csv']['commit'], first)

    def test_names_of_commits(self):
        first = self.commit()
        self.git('tag', 'v1')
        self.git('tag', '-a', 'v1-signed', '-m', 'an object of its own')
        self.git('tag', 'both')
        second = self.commit({'other': ''})
        self.git('branch', 'work/new')
        self.git('branch', 'both')
        for name, commit in (('v1', first), ('v1-signed', first), ('work/new', second), ('main', second), (first, first), (first.upper(), first)):
            with self.subTest(name):
                self.assertEqual(self.fetch('--at', name)[0], 0)
                self.assertEqual(self.record()['packages']['csv']['commit'], commit)
        for name, message in (('v2', 'has no tag or branch v2'), (first[:10], 'A commit needs all of its digits'), ('both', 'both is a tag and a branch, so write the commit'),
                              ('--upload-pack=x', ''), ('0' * 40, 'git: ')):
            with self.subTest(name):
                status, output, errors = self.fetch('--at=' + name)
                self.assertEqual((status, output), (1, ''))
                self.assertIn(message, errors)

    def test_files_that_nobody_should_get(self):
        marks = self.folder / 'ran'
        self.commit()
        # Neither hooks nor filters of the repository run.
        self.write('tools/.gitattributes', '* filter=x\n')
        self.git('config', 'filter.x.smudge', f'touch {marks}; cat')
        for hook in ('post-checkout', 'pre-auto-gc', 'reference-transaction'):
            self.write(f'tools/.git/hooks/{hook}', f'#!/bin/sh\ntouch {marks}\n')
        self.commit()
        self.assertEqual(self.fetch()[0], 0)
        self.assertFalse(marks.exists())
        before = self.files()
        (self.tools / 'lib/csv/secret.mend').symlink_to('/etc/passwd')
        self.commit()
        self.assertIn('secret.mend is a link', self.fetch('--accept')[2])
        (self.tools / 'lib/csv/secret.mend').unlink()
        self.commit({'lib/csv/a b.mend': ''})
        self.assertIn('a b.mend has a name that cannot be imported', self.fetch('--accept')[2])
        (self.tools / 'lib/csv/a b.mend').unlink()
        # On most Macs these two are one file. A tree that was written by hand can have both.
        blob = self.git('hash-object', '-w', '--stdin', input='')
        for names, message in ((('Rows.mend', 'rows.mend'), 'differ only in upper and lower case'), (('..',), 'has no csv.mend')):
            entries = ''.join(f'100644 blob {blob}\t{name}\n' for name in names if name != '..')
            if names == ('..',):
                inner = self.git('mktree', input=f'100644 blob {blob}\tx.mend\n')
                raw = b'40000 ..\0' + bytes.fromhex(inner)
                tree = subprocess.run(['git', 'hash-object', '-t', 'tree', '--literally', '-w', '--stdin'], cwd=self.tools, input=raw, capture_output=True, check=True).stdout.decode().strip()
            else:
                tree = self.git('mktree', input=entries)
            commit = self.git('commit-tree', tree, '-m', 'c')
            self.git('branch', '-f', 'odd', commit)
            with self.subTest(names):
                status, _, errors = self.mend('add', '--accept', '--at', 'odd', 'csv', self.URL)
                self.assertEqual(status, 1)
                self.assertIn(message, errors)
        self.assertEqual(self.files(), before)

    def test_addresses_that_are_refused(self):
        self.commit()
        for address, message in (('http://example.invalid/a.git', 'only https:// and ssh'), ('git://example.invalid/a.git', 'only https:// and ssh'),
                                 (f'file://{self.tools}', 'only https:// and ssh'), ('ext::sh -c x', 'there is no folder'),
                                 ('https://me:secret@example.invalid/a.git', 'has a name or password in it'), ('https://token@example.invalid/a.git', 'has a name or password in it'),
                                 ('ssh://me:secret@example.invalid/a.git', 'has a name or password in it'), ('https://example.invalid/a.git?token=1', 'has a ? or #')):
            with self.subTest(address):
                status, output, errors = self.mend('add', 'csv', address)
                self.assertEqual((status, output), (1, ''))
                self.assertIn(message, errors)
                self.assertNotIn('secret', errors)
                self.assertNotIn('token', errors)
        self.assertEqual(self.files(), {})
        for folder in '../csv', '/etc', 'lib/../csv', '':
            with self.subTest(folder):
                self.assertIn('is not a folder in the repository', self.fetch(folder=folder)[2])
        self.assertIn('has no csv.mend', self.fetch(folder='lib')[2])
        self.assertIn('--at and --folder are only for an address', self.mend('add', '--at', 'main', 'csv', '../shared/csv')[2])

    def test_git_that_is_missing_or_fails(self):
        self.assertIn('git: ', self.fetch()[2])     # the repository was never made
        # Without a git, only the program itself has to start.
        done = subprocess.run([sys.executable, str(ROOT / 'mendlang'), 'add', 'csv', self.URL], cwd=self.folder / 'app', capture_output=True, text=True, env={'PATH': '/nowhere'})
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, '', 'mendlang: a package from an address needs git, which was not found\n'))


# Those of the first class do not have to run twice.
for test in [name for name in vars(Packages) if name.startswith('test_')]:
    setattr(Repositories, test, None)


if __name__ == '__main__':
    unittest.main()
