"""The language server, started as mendlang serve and spoken to as an editor does."""
import json
import queue
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEND = ROOT / 'mendlang'
# Longer than any answer takes, also on a busy computer.
PATIENCE = 60


def frame(message):
    data = message if isinstance(message, bytes) else json.dumps(message).encode()
    return b'Content-Length: %d\r\n\r\n' % len(data) + data


def position(text, offset):
    """Lines from 0, and columns in UTF-16 code units."""
    before = text[:offset]
    return {'line': before.count('\n'), 'character': len(before[before.rfind('\n') + 1:].encode('utf-16-le')) // 2}


def place(text, words, number=0):
    """The range of the words, or of a later occurrence of them."""
    at = -1
    for _ in range(number + 1):
        at = text.index(words, at + 1)
    return {'start': position(text, at), 'end': position(text, at + len(words))}


class Editor:
    """A started server, and what it sent."""

    def __init__(self, test, folder, start=True):
        self.process = subprocess.Popen([str(MEND), 'serve'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        test.addCleanup(self.close)
        self.inbox, self.number, self.log = queue.Queue(), 0, []
        self.reader = threading.Thread(target=self.receive, daemon=True)
        self.reader.start()
        if start:
            self.about = self.ask('initialize', {'processId': None, 'capabilities': {}, 'rootUri': folder.as_uri()})['result']
            self.tell('initialized', {})

    def close(self):
        self.process.kill()
        self.process.wait()
        self.reader.join()
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except BrokenPipeError:
                pass

    def receive(self):
        stream = self.process.stdout
        while True:
            line = stream.readline()
            if not line:
                return self.inbox.put(None)
            size = int(line.split(b':')[1])
            assert stream.readline() == b'\r\n'
            self.inbox.put(json.loads(stream.read(size)))

    def send(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def tell(self, method, params):
        self.send(frame({'jsonrpc': '2.0', 'method': method, 'params': params}))

    def wait(self, wanted):
        """The first message that is wanted. Those before it stay in the log."""
        while True:
            message = self.inbox.get(timeout=PATIENCE)
            if message is None:
                raise AssertionError('the server ended')
            self.log.append(message)
            if wanted(message):
                return message

    def ask(self, method, params=None):
        self.number += 1
        number = self.number
        self.send(frame({'jsonrpc': '2.0', 'id': number, 'method': method, **({} if params is None else {'params': params})}))
        return self.wait(lambda message: message.get('id') == number)

    def open(self, uri, text, version=1):
        self.tell('textDocument/didOpen', {'textDocument': {'uri': uri, 'languageId': 'mend', 'version': version, 'text': text}})

    def change(self, uri, text, version):
        self.tell('textDocument/didChange', {'textDocument': {'uri': uri, 'version': version}, 'contentChanges': [{'text': text}]})

    def shut(self, uri):
        self.tell('textDocument/didClose', {'textDocument': {'uri': uri}})

    def errors(self, uri, version=1):
        """What is shown in a file. A version of None is for one that is not open."""
        found = self.wait(lambda message: message.get('method') == 'textDocument/publishDiagnostics'
                          and message['params']['uri'] == uri and message['params'].get('version') == version)
        return found['params']['diagnostics']

    def at(self, method, uri, where):
        return self.ask('textDocument/' + method, {'textDocument': {'uri': uri}, 'position': where['start']})['result']


class Server(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf8')
        return path.as_uri()

    def uri(self, name):
        return (self.folder / name).as_uri()

    def packages(self):
        """A program in the folder app with two packages. The names of their files repeat."""
        self.write('app/packages/csv/csv.mend', 'import comma from "rows.mend"\n// How many cells.\npub fn cells(n: i64) -> i64 { return n + comma() }\n')
        self.write('app/packages/csv/rows.mend', 'pub fn comma() -> i64 { return 1 }\n')
        self.write('app/packages/table/table.mend', 'import cells from csv\nimport two from "rows.mend"\npub fn wide() -> i64 { return cells(two()) }\n')
        self.write('app/packages/table/rows.mend', 'pub fn two() -> i64 { return 2 }\n')

    def editor(self, **options):
        return Editor(self, self.folder, **options)

    def codes(self, found):
        return [error['code'] for error in found]


class Protocol(Server):
    def test_life_of_a_server(self):
        editor = self.editor()
        self.assertEqual(editor.about['serverInfo'], {'name': 'mend'})
        self.assertEqual(editor.about['capabilities']['textDocumentSync'], {'openClose': True, 'change': 1})
        self.assertEqual(editor.ask('shutdown')['result'], None)
        self.assertEqual(editor.ask('textDocument/hover', {})['error']['code'], -32600)
        editor.tell('exit', None)
        self.assertEqual(editor.process.wait(PATIENCE), 0)
        self.assertEqual(editor.process.stderr.read(), b'')

    def test_an_end_without_shutdown_is_an_error(self):
        editor = self.editor()
        editor.tell('exit', None)
        self.assertEqual(editor.process.wait(PATIENCE), 1)
        editor = self.editor()
        editor.process.stdin.close()
        self.assertEqual(editor.process.wait(PATIENCE), 1)

    def test_nothing_is_answered_before_initialize(self):
        editor = self.editor(start=False)
        self.assertEqual(editor.ask('textDocument/hover', {})['error']['code'], -32002)

    def test_unknown_and_broken_messages(self):
        editor = self.editor()
        self.assertEqual(editor.ask('mend/dance', {})['error']['code'], -32601)
        editor.tell('$/setTrace', {'value': 'off'})
        editor.send(frame(b'{'))
        self.assertEqual(editor.wait(lambda message: 'error' in message)['error']['code'], -32700)
        editor.send(frame(b'[1]'))
        self.assertEqual(editor.wait(lambda message: 'error' in message)['error']['code'], -32600)
        self.assertEqual(editor.ask('textDocument/hover', {'position': 7})['error']['code'], -32602)
        # A notification has no answer, also if it is wrong.
        editor.tell('textDocument/didOpen', {})
        # Another header, and letters outside ASCII in a body that is counted in bytes.
        body = json.dumps({'jsonrpc': '2.0', 'id': 'ü', 'method': 'shutdown'}, ensure_ascii=False).encode()
        editor.send(b'Content-Type: application/vscode-jsonrpc; charset=utf-8\r\ncontent-length: %d\r\n\r\n' % len(body) + body)
        self.assertEqual(editor.wait(lambda message: 'id' in message and message['id'] is not None), {'jsonrpc': '2.0', 'id': 'ü', 'result': None})

    def test_a_file_that_is_not_open_has_no_answers(self):
        editor, uri = self.editor(), self.write('a.mend', 'fn main() { }\n')
        for method in ('hover', 'definition', 'documentSymbol'):
            self.assertIsNone(editor.ask('textDocument/' + method, {'textDocument': {'uri': uri}, 'position': {'line': 0, 'character': 3}})['result'])

    def test_serve_takes_no_file(self):
        done = subprocess.run([str(MEND), 'serve', 'a.mend'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual((done.returncode, done.stdout), (2, ''))
        self.assertIn('serve takes nothing after it', done.stderr)


class Errors(Server):
    def test_every_error_while_typing(self):
        editor, uri = self.editor(), self.uri('a.mend')
        wrong = 'fn main() {\n    let a = 1\n    a = 2\n    print(b)\n}\n'
        editor.open(uri, wrong)
        first, second = editor.errors(uri)
        self.assertEqual((first['severity'], first['source'], first['range']), (1, 'mend', place(wrong, 'a', 2)))
        self.assertEqual(second['range'], place(wrong, 'b'))
        # The note shows where a is declared.
        note, = first['relatedInformation']
        self.assertEqual(note['location'], {'uri': uri, 'range': place(wrong, 'a', 1)})
        editor.change(uri, 'fn main() { print(1) }\n', 2)
        self.assertEqual(editor.errors(uri, 2), [])

    def test_columns_count_as_editors_do(self):
        editor, uri = self.editor(), self.uri('a.mend')
        for version, text in enumerate(('fn main() { print("é𝄞") print(b) }\n', '// é\r\nfn main() {\r\n    print(b)\r\n}\r\n'), 1):
            editor.open(uri, text, version) if version == 1 else editor.change(uri, text, version)
            error, = editor.errors(uri, version)
            self.assertEqual(error['range'], place(text, 'b'))

    def test_broken_promises_are_errors(self):
        editor, uri = self.editor(), self.uri('a.mend')
        text = 'fn show() { print(1) }\n@deny(io) fn quiet() { show() }\n'
        editor.open(uri, text)
        error, = editor.errors(uri)
        self.assertEqual(error['code'], 'E0400')
        self.assertTrue(error['relatedInformation'])

    def test_a_file_needs_no_main(self):
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, 'pub fn half(n: i64) -> i64 { return n / 2 }\n')
        self.assertEqual(editor.errors(uri), [])

    def test_a_file_that_ends_in_an_array_is_reported(self):
        # The compiler crashed here once, and the editor showed nothing.
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, 'fn main() { let a = [')
        self.assertEqual(self.codes(editor.errors(uri)), ['E0100'])

    def test_text_that_is_not_unicode_is_reported(self):
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, 'fn main() { print("\ud800") }\n')
        self.assertEqual(self.codes(editor.errors(uri)), ['E0004'])

    def test_imports_have_the_text_of_the_editor(self):
        helper = self.write('half.mend', 'pub fn half(n: i64) -> i64 { return n / 2 }\n')
        editor, uri = self.editor(), self.uri('a.mend')
        text = 'import half from "half.mend"\nimport sum from numbers\nfn main() { print(half(4)) print(sum([1.0])) }\n'
        editor.open(uri, text)
        self.assertEqual(editor.errors(uri), [])
        # Not saved, but the other file sees it.
        editor.open(helper, 'pub fn third(n: i64) -> i64 { return n / 3 }\n')
        self.assertEqual(self.codes(editor.errors(uri)), ['E0502'])
        # Without saving, closing it brings back what is on disk.
        editor.shut(helper)
        self.assertEqual(editor.errors(uri), [])

    def test_errors_of_an_imported_file_appear_there(self):
        wrong = 'pub fn half(n: i64) -> i64 { return true }\n'
        helper = self.write('half.mend', wrong)
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, 'import half from "half.mend"\nfn main() { print(half(4)) }\n')
        error, = editor.errors(helper, None)
        self.assertEqual((error['code'], error['range']), ('E0300', place(wrong, 'true')))
        # Both programs have the error, and it is shown once.
        editor.open(helper, wrong)
        self.assertEqual(editor.errors(helper), [error])
        editor.shut(helper)
        editor.shut(uri)
        self.assertEqual(editor.errors(uri, None), [])
        self.assertEqual(editor.errors(helper, None), [])

    def test_a_changed_file_on_disk_is_read_again(self):
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, 'import half from "half.mend"\nfn main() { print(half(4)) }\n')
        self.assertEqual(self.codes(editor.errors(uri)), ['E0500'])
        helper = self.write('half.mend', 'pub fn half(n: i64) -> i64 { return n / 2 }\n')
        editor.tell('workspace/didChangeWatchedFiles', {'changes': [{'uri': helper, 'type': 1}]})
        self.assertEqual(editor.errors(uri), [])

    def test_paths_of_an_imported_file_start_at_the_folder_of_the_program(self):
        self.write('src/tools/two.mend', 'pub fn two() -> i64 { return 2 }\n')
        editor, uri = self.editor(), self.uri('src/tools/four.mend')
        text = 'import two from "tools/two.mend"\npub fn four() -> i64 { return two() + two() }\n'
        editor.open(uri, text)
        self.assertEqual(editor.errors(uri), [])
        found = editor.at('definition', uri, place(text, 'two', 2))
        self.assertEqual(found['uri'], self.uri('src/tools/two.mend'))

    def test_packages(self):
        self.packages()
        text = 'import cells from csv\nimport wide from table\nfn all() -> i64 { return cells(1) + wide() }\n'
        # A file in a folder of its own finds them next to the program.
        for name in 'app/main.mend', 'app/deep/more.mend':
            with self.subTest(name):
                editor, uri = self.editor(), self.uri(name)
                editor.open(uri, text)
                self.assertEqual(editor.errors(uri), [])
                self.assertEqual(editor.at('definition', uri, place(text, 'cells', 1))['uri'], self.uri('app/packages/csv/csv.mend'))
                self.assertEqual(editor.at('definition', uri, place(text, 'table'))['uri'], self.uri('app/packages/table/table.mend'))
                self.assertIn('How many cells.', editor.at('hover', uri, place(text, 'cells', 1))['contents']['value'])

    def test_a_file_of_a_package(self):
        self.packages()
        editor, uri = self.editor(), self.uri('app/packages/table/table.mend')
        text = (self.folder / 'app/packages/table/table.mend').read_text()
        editor.open(uri, text)
        self.assertEqual(editor.errors(uri), [])
        self.assertEqual(editor.at('definition', uri, place(text, 'cells'))['uri'], self.uri('app/packages/csv/csv.mend'))
        self.assertEqual(editor.at('definition', uri, place(text, 'two'))['uri'], self.uri('app/packages/table/rows.mend'))

    def test_errors_of_a_package_appear_in_its_file(self):
        self.packages()
        helper = self.write('app/packages/csv/rows.mend', 'pub fn comma() -> i64 { return true }\n')
        editor, uri = self.editor(), self.uri('app/main.mend')
        editor.open(uri, 'import cells from csv\nfn main() { print(cells(1)) }\n')
        self.assertEqual(self.codes(editor.errors(helper, None)), ['E0300'])

    def test_a_file_without_a_path_has_the_library(self):
        editor = self.editor()
        editor.open('untitled:Untitled-1', 'import sum from numbers\nimport half from "half.mend"\nfn main() { print(sum([1.0])) print(half(1)) }\n')
        self.assertEqual(self.codes(editor.errors('untitled:Untitled-1')), ['E0500'])

    def test_names_with_spaces_and_other_letters(self):
        helper = self.write('mes été/half.mend', 'pub fn half(n: i64) -> i64 { return true }\n')
        editor, uri = self.editor(), self.uri('mes été/a.mend')
        editor.open(uri, 'import half from "half.mend"\nfn main() { print(half(4)) }\n')
        self.assertEqual(self.codes(editor.errors(helper, None)), ['E0300'])

    def test_only_the_newest_text_has_to_be_checked(self):
        editor, uri = self.editor(), self.uri('a.mend')
        editor.open(uri, '')
        for version in range(2, 200):
            editor.change(uri, 'fn main() { print(' + 'b' * (version % 2) + '1) }\n', version)
        self.assertEqual(editor.errors(uri, 199)[0]['code'], 'E0200')
        self.assertLess(len(editor.log), 199)


class Answers(Server):
    TEXT = '''import exp as power, sum from numbers
import expect from system

struct Point {
    x: f64,
    size: [f64]
}

// The sum of both numbers.
// It can stop the program.
@deny(io) fn add(a: i64, b: i64) -> i64 {
    return a + b
}

fn main() {
    let mut total = add(1, 2)
    total = total + 1
    let p = Point(x: power(1.0), size: new [2 of 0.5])
    print(p.x)
    print(sum(p.size))
    print(p.size.len)
    print(sqrt(2.0))
}

@test fn adds() { expect(add(1, 2) == 3) }
'''

    def setUp(self):
        super().setUp()
        self.name = self.uri('a.mend')
        self.running = self.editor()
        self.running.open(self.name, self.TEXT)
        self.assertEqual(self.running.errors(self.name), [])

    def shown(self, words, number=0):
        found = self.running.at('hover', self.name, place(self.TEXT, words, number))
        return found and found['contents']['value']

    def test_hover(self):
        add = '```mend\n@deny(io) fn add(a: i64, b: i64) -> i64\n```\n\nThe sum of both numbers.\nIt can stop the program.\n\nEffects: arithmetic'
        for number in range(3):
            self.assertEqual(self.shown('add(', number), add)
        cases = {('total', 0): 'let mut total: i64', ('total', 1): 'let mut total: i64', ('total', 2): 'let mut total: i64',
                 ('a + b', 0): 'a: i64', ('p.x', 0): 'let p: Point', ('x)', 0): 'x: f64', ('x: power', 0): 'x: f64',
                 ('size)', 0): 'size: [f64]', ('len', 0): 'len: i64', ('Point(', 0): 'struct Point {\n    x: f64,\n    size: [f64]\n}',
                 ('sqrt', 0): 'fn sqrt(f64) -> f64', ('expect(', 0): 'fn expect(bool)', ('expect from', 0): 'fn expect(bool)'}
        for (words, number), code in cases.items():
            with self.subTest(words):
                self.assertEqual(self.shown(words, number), f'```mend\n{code}\n```')
        self.assertIn('pub fn exp(x: f64) -> f64', self.shown('power(1.0)'))
        self.assertEqual(self.shown('power(1.0)'), self.shown('exp as'))
        self.assertIsNone(self.shown('let p'))
        self.assertIsNone(self.shown('// The sum'))

    def test_hover_marks_the_name(self):
        where = place(self.TEXT, 'add', 1)
        self.assertEqual(self.running.at('hover', self.name, where)['range'], where)
        # Editors also ask at the end of a name.
        self.assertEqual(self.running.at('hover', self.name, {'start': where['end']})['range'], where)

    def test_definition(self):
        def target(words, number=0):
            return self.running.at('definition', self.name, place(self.TEXT, words, number))
        here = {('add(', 1): ('add', 0), ('add(', 2): ('add', 0), ('total +', 0): ('total', 0), ('a + b', 0): ('a: i64', 0),
                ('p.x', 0): ('p =', 0), ('x)', 0): ('x: f64', 0), ('x: power', 0): ('x: f64', 0), ('Point(', 0): ('Point', 0)}
        for asked, (words, number) in here.items():
            with self.subTest(asked):
                name = words.split(':')[0].split(' ')[0]
                start = place(self.TEXT, words, number)['start']
                end = {'line': start['line'], 'character': start['character'] + len(name)}
                self.assertEqual(target(*asked), {'uri': self.name, 'range': {'start': start, 'end': end}})
        library = (ROOT / 'lib/numbers.mend').read_text(encoding='utf8')
        found = {'uri': (ROOT / 'lib/numbers.mend').as_uri(), 'range': place(library, 'exp(x: f64)')}
        found['range']['end'] = place(library, '(x: f64)', library[:library.index('exp(x: f64)')].count('(x: f64)'))['start']
        for words in ('exp as', 'power,', 'power(1.0)'):
            self.assertEqual(target(words), found)
        self.assertEqual(target('numbers')['range']['start'], {'line': 0, 'character': 0})
        for words in ('sqrt', 'expect(', 'system', 'len', 'f64', 'let p'):
            self.assertIsNone(target(words))

    def test_symbols(self):
        found = self.running.ask('textDocument/documentSymbol', {'textDocument': {'uri': self.name}})['result']
        self.assertEqual([(item['name'], item['kind']) for item in found], [('Point', 23), ('add', 12), ('main', 12), ('adds', 12)])
        self.assertEqual([(item['name'], item['kind'], item['detail']) for item in found[0]['children']], [('x', 8, 'f64'), ('size', 8, '[f64]')])
        self.assertEqual(found[1]['selectionRange'], place(self.TEXT, 'add'))
        self.assertEqual(found[1]['range']['end'], place(self.TEXT, '\n\nfn main')['start'])

    def test_answers_stay_while_a_program_has_type_errors(self):
        text = self.TEXT.replace('+ 1\n', '+ true\n')
        self.running.change(self.name, text, 2)
        self.assertEqual(self.codes(self.running.errors(self.name, 2)), ['E0300'])
        # Effects are known only for a program without errors.
        shown = self.running.at('hover', self.name, place(text, 'add', 1))['contents']['value']
        self.assertIn('fn add', shown)
        self.assertNotIn('Effects', shown)
        self.assertIsNotNone(self.running.at('definition', self.name, place(text, 'add', 1)))

    def test_a_program_that_cannot_be_read_has_no_answers(self):
        self.running.change(self.name, 'fn main( {', 2)
        self.assertTrue(self.running.errors(self.name, 2))
        for method in ('hover', 'definition'):
            self.assertIsNone(self.running.at(method, self.name, place('fn main', 'main')))

    def test_an_answer_belongs_to_the_newest_text(self):
        text = '\n\n' + self.TEXT
        self.running.change(self.name, text, 2)
        where = place(text, 'add', 1)
        self.assertEqual(self.running.at('hover', self.name, where)['range'], where)


class Enumerations(Server):
    TEXT = '''import Mark from "b.mend"

// What it does.
enum State {
    start, // not here
    // It stands.
    stop
}

fn next(state: State) -> State {
    match state {
        start { return State.stop }
        stop { }
    }
    print(Mark.x == Mark.y)
    return state
}
'''

    def setUp(self):
        super().setUp()
        self.write('b.mend', 'pub enum Mark { x, y }\n')
        self.name, self.running = self.uri('a.mend'), self.editor()
        self.running.open(self.name, self.TEXT)
        self.assertEqual(self.running.errors(self.name), [])

    def test_hover(self):
        whole = 'enum State {\n    start, // not here\n    // It stands.\n    stop\n}\n```\n\nWhat it does.'
        for words, number, code in (('State', 0, whole), ('State', 1, whole), ('State', 3, whole), ('start', 0, 'State.start\n```'),
                                    ('start', 1, 'State.start\n```'), ('stop', 0, 'State.stop\n```\n\nIt stands.'),
                                    ('stop', 1, 'State.stop\n```\n\nIt stands.'), ('stop', 2, 'State.stop\n```\n\nIt stands.'),
                                    ('state', 0, 'state: State\n```'), ('state', 2, 'state: State\n```'),
                                    ('Mark', 1, 'pub enum Mark { x, y }\n```'), ('y)', 0, 'Mark.y\n```')):
            with self.subTest(words, number=number):
                found = self.running.at('hover', self.name, place(self.TEXT, words, number))
                self.assertEqual(found['contents']['value'], '```mend\n' + code)

    def test_definition(self):
        for words, number, first in (('State', 3, 0), ('stop', 1, 0), ('stop', 2, 0), ('start', 1, 0)):
            with self.subTest(words, number=number):
                self.assertEqual(self.running.at('definition', self.name, place(self.TEXT, words, number)),
                                 {'uri': self.name, 'range': place(self.TEXT, words, first)})
        found = self.running.at('definition', self.name, place(self.TEXT, 'y)'))
        self.assertEqual(found, {'uri': self.uri('b.mend'), 'range': place('pub enum Mark { x, y }\n', 'y')})

    def test_symbols(self):
        found = self.running.ask('textDocument/documentSymbol', {'textDocument': {'uri': self.name}})['result']
        self.assertEqual([(item['name'], item['kind']) for item in found], [('State', 10), ('next', 12)])
        self.assertEqual([(item['name'], item['kind']) for item in found[0]['children']], [('start', 22), ('stop', 22)])


class Uses(Server):
    HALF = '// Half.\npub fn half(n: i64) -> i64 { return n / 2 }\npub struct Point { x: i64 }\nfn own() -> i64 { return half(2) }\n'
    MAIN = ('import half as part, Point from "lib/half.mend"\n\nfn main() {\n    let x = part(4)\n    let p = Point(x: part(x))\n    print(p.x + x)\n'
            '    print(sqrt(4.0) + sqrt(9.0))\n}\n')

    def uses(self, uri, where, **context):
        params = {'textDocument': {'uri': uri}, 'position': where['start'], **({'context': context} if context else {})}
        return self.running.ask('textDocument/references', params)['result']

    def setUp(self):
        super().setUp()
        self.half, self.main = self.write('lib/half.mend', self.HALF), self.uri('main.mend')
        self.running = self.editor()
        self.running.open(self.main, self.MAIN)
        self.assertEqual(self.running.errors(self.main), [])

    def places(self, uri, text, words, numbers):
        return [{'uri': uri, 'range': place(text, words, number)} for number in numbers]

    def test_in_other_files_and_under_another_name(self):
        used = self.places(self.half, self.HALF, 'half', (0, 1))
        here = self.places(self.main, self.MAIN, 'half', (0,)) + self.places(self.main, self.MAIN, 'part', (0, 1, 2))
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'part', 1), includeDeclaration=True), used + here)
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'half')), used + here)
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'part', 2), includeDeclaration=False), used[1:] + here)
        # Asked where it is declared, the open programs that import it count too. Each place is there once.
        self.running.open(self.half, self.HALF)
        self.assertEqual(self.uses(self.half, place(self.HALF, 'half')), used + here)

    def test_a_field_is_not_a_variable_with_its_name(self):
        field = self.places(self.half, self.HALF, 'x', (0,)) + self.places(self.main, self.MAIN, 'x', (1, 3))
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'x', 3)), field)
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'x')), self.places(self.main, self.MAIN, 'x', (0, 2, 4)))

    def test_what_the_compiler_has(self):
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'sqrt')), self.places(self.main, self.MAIN, 'sqrt', (0, 1)))
        self.assertIsNone(self.uses(self.main, place(self.MAIN, 'let')))
        self.assertIsNone(self.uses(self.half, place(self.HALF, 'half')))   # not open

    def test_text_that_is_not_saved(self):
        self.running.open(self.half, 'fn a() { }\n' + self.HALF)
        self.assertEqual(self.uses(self.main, place(self.MAIN, 'Point'))[0]['range']['start'], {'line': 3, 'character': 11})
        self.running.change(self.half, 'fn a( {', 2)
        self.assertIsNone(self.uses(self.main, place(self.MAIN, 'Point')))
        self.running.shut(self.half)
        self.assertEqual(len(self.uses(self.main, place(self.MAIN, 'Point'))), 3)


class Owners(Server):
    TEXT = """enum Line { text(bytes: [u8]), end }
fn size(line: Line) -> i64 { match line { text(bytes) { return bytes.len } end { return 0 } } }
fn taken(move line: Line) -> [u8] {
    match move line {
        text(bytes) { return bytes }
        end { return new [0 of u8(0)] }
    }
}
"""

    def setUp(self):
        super().setUp()
        self.name, self.running = self.uri('a.mend'), self.editor()
        self.running.open(self.name, self.TEXT)
        self.assertEqual(self.running.errors(self.name), [])

    def test_a_match_that_takes(self):
        found = self.running.at('hover', self.name, place(self.TEXT, 'line', 3))
        self.assertEqual(found['contents']['value'], '```mend\nmove line: Line\n```')
        found = self.running.at('references', self.name, place(self.TEXT, 'bytes', 0))
        self.assertEqual([where['range'] for where in found], [place(self.TEXT, 'bytes', number) for number in (0, 1, 3)])
        found = self.running.at('references', self.name, place(self.TEXT, 'bytes', 4))
        self.assertEqual([where['range'] for where in found], [place(self.TEXT, 'bytes', number) for number in (3, 4)])

    def test_errors_and_completion(self):
        changed = self.TEXT.replace('match move line', 'match line')
        self.running.change(self.name, changed, 2)
        error, = self.running.errors(self.name, 2)
        self.assertIn('bytes belongs to line', error['message'])
        unfinished = self.TEXT.replace('match move line {', 'match move l {')
        self.running.change(self.name, unfinished, 3)
        at = place(unfinished, 'move l {')['start']
        found = self.running.ask('textDocument/completion', {'textDocument': {'uri': self.name}, 'position': {**at, 'character': at['character'] + 6}})['result']
        self.assertIn('line', [item['label'] for item in (found['items'] if isinstance(found, dict) else found)])


class CaseFields(Server):
    TEXT = '''import Mark from "b.mend"

enum Found {
    // Counted from 0.
    at(place: i64, mark: Mark),
    nothing
}

fn next(found: Found) -> Found {
    match found {
        at(mark, place) { return Found.at(mark: mark, place: place + 1) }
        nothing { return Found.nothing }
    }
}
'''

    def setUp(self):
        super().setUp()
        self.write('b.mend', 'pub enum Mark { x(y: f64) }\n')
        self.name, self.running = self.uri('a.mend'), self.editor()
        self.running.open(self.name, self.TEXT)
        self.assertEqual(self.running.errors(self.name), [])

    def test_hover(self):
        case = 'Found.at(place: i64, mark: Mark)\n```\n\nCounted from 0.'
        for words, number, code in (('at(', 0, case), ('at(', 1, case), ('at(', 2, case), ('nothing', 1, 'Found.nothing\n```'), ('place', 0, 'place: i64\n```'),
                                    ('mark', 0, 'mark: Mark\n```'), ('place', 1, 'let place: i64\n```'), ('mark', 1, 'let mark: Mark\n```'),
                                    ('mark', 2, 'mark: Mark\n```'), ('mark', 3, 'let mark: Mark\n```'), ('Mark', 1, 'pub enum Mark { x(y: f64) }\n```')):
            with self.subTest(words, number=number):
                found = self.running.at('hover', self.name, place(self.TEXT, words, number))
                self.assertEqual(found['contents']['value'], '```mend\n' + code)

    def test_definition(self):
        for words, number, first in (('at(', 1, 0), ('at(', 2, 0), ('mark', 2, 0), ('mark', 3, 1), ('place', 3, 1)):
            with self.subTest(words, number=number):
                self.assertEqual(self.running.at('definition', self.name, place(self.TEXT, words, number)),
                                 {'uri': self.name, 'range': place(self.TEXT, words.strip('('), first)})

    def test_symbols(self):
        found = self.running.ask('textDocument/documentSymbol', {'textDocument': {'uri': self.name}})['result']
        at, nothing = found[0]['children']
        self.assertEqual(at['selectionRange'], place(self.TEXT, 'at'))
        self.assertEqual([(item['name'], item['kind'], item['detail']) for item in at['children']], [('place', 8, 'i64'), ('mark', 8, 'Mark')])
        self.assertEqual(nothing['children'], [])

    def test_uses(self):
        """In a match, the name of a field is a new variable and still names the field."""
        def uses(words, number):
            found = self.running.at('references', self.name, place(self.TEXT, words, number))
            return [where['range'] for where in found]
        self.assertEqual(uses('at(', 0), [place(self.TEXT, 'at', 0), place(self.TEXT, 'at', 2), place(self.TEXT, 'at', 3)])
        self.assertEqual(uses('place', 0), [place(self.TEXT, 'place', number) for number in (0, 1, 2)])
        self.assertEqual(uses('place', 1), [place(self.TEXT, 'place', number) for number in (1, 3)])


class Completion(Server):
    """The bar in each text is the cursor."""
    START = '''import exp as power from numbers
import open, File from system

struct Point { x: f64, size: [f64] }

// Half of it.
fn half(n: i64) -> i64 { return n / 2 }
@test fn halves() { }

fn main() {
    let first = 1
    let point = Point(x: 1.0, size: new [2 of 0.5])
    if first == 1 { let inner = 2 print(inner) }
    BODY
    let later = 3
}
'''

    def setUp(self):
        super().setUp()
        self.running, self.version, self.name = self.editor(), 0, 'a.mend'

    def offered(self, text):
        uri, at = self.uri(self.name), text.index('|')
        text, self.version = text.replace('|', ''), self.version + 1
        (self.running.open if self.version == 1 else self.running.change)(uri, text, self.version)
        found = self.running.ask('textDocument/completion', {'textDocument': {'uri': uri}, 'position': position(text, at)})
        return {item['label']: item for item in found['result']}

    def inside(self, body):
        return self.offered(self.START.replace('BODY', body))

    def test_names_in_reach(self):
        for body in ('print(|)', 'print(fir|)', 'print(fi|rst)', 'fir|', 'fir| = 2', 'let new_one = |', 'if fir|', 'while |', 'half(1) |', 'let a = half(|'):
            with self.subTest(body):
                found = self.inside(body)
                self.assertLessEqual({'first', 'point', 'half', 'Point', 'power', 'open', 'sqrt', 'i64', 'while', 'true'}, set(found))
                # Not from other blocks, not from further down, not under another name, and no test.
                self.assertFalse({'inner', 'later', 'new_one', 'halves', 'exp', 'File', 'here_'} & set(found))
        found = self.inside('print(|)')
        self.assertEqual(found['first'], {'label': 'first', 'kind': 6, 'detail': 'let first: i64'})
        self.assertEqual(found['half'], {'label': 'half', 'kind': 3, 'detail': 'fn half(n: i64) -> i64',
                                         'documentation': {'kind': 'markdown', 'value': 'Half of it.'}})
        self.assertEqual((found['Point']['kind'], found['true']['kind'], found['sqrt']['detail']), (22, 14, 'fn sqrt(f64) -> f64'))
        self.assertEqual(found['power']['detail'], 'pub fn exp(x: f64) -> f64')

    def test_lines_that_are_cut_off(self):
        cases = {'let p = Po|(x: 1.0, size: new [1 of 0.5])': 'Point', 'if half(fir|\n print(1) }': 'first', 'while point.size[fir|\n print(1) }': 'first',
                 'point.size[fir|': 'first', 'print(half(fir|': 'first', 'if half(point.|\n print(1) }': 'x'}
        for body, name in cases.items():
            with self.subTest(body):
                self.assertIn(name, self.inside(body))
        self.assertIn('Point', self.offered('struct Point { x: f64 }\nfn f(a: i64, b: P|\n    print(a)\n}\n'))

    def test_an_inner_name_hides_an_outer_one(self):
        found = self.offered('fn f(a: i64, mut b: [i64]) {\n    if true { let c = 1.0 print(|) }\n}\n')
        self.assertEqual([found[name]['detail'] for name in 'abc'], ['a: i64', 'mut b: [i64]', 'let c: f64'])

    def test_fields(self):
        for body in ('print(point.|)', 'print(point.si|)', 'point.|', 'point.x| = 1.0', 'let a = point.|'):
            with self.subTest(body):
                found = self.inside(body)
                self.assertEqual({name: item['detail'] for name, item in found.items()}, {'x': 'x: f64', 'size': 'size: [f64]'})
                self.assertEqual(found['x']['kind'], 5)
        self.assertEqual(list(self.inside('print(point.size.|)')), ['len'])
        self.assertEqual(list(self.inside('print("text".|)')), ['bytes'])
        self.assertEqual(self.inside('print(first.|)'), {})
        self.assertEqual(self.inside('print(nothing.|)'), {})

    def test_cases(self):
        start = 'enum State { start, stop, wait }\nfn f(state: State, State2: i64) {\n    '
        for body in ('let a = State.|', 'print(state == State.st|)', 'if state == State.|', 'f(State.|'):
            with self.subTest(body):
                found = self.offered(start + body + '\n}\n')
                self.assertEqual({name: item['detail'] for name, item in found.items()},
                                 {'start': 'State.start', 'stop': 'State.stop', 'wait': 'State.wait'})
                self.assertEqual(found['stop']['kind'], 20)
        for body, names in {'match state { | }': {'start', 'stop', 'wait', 'else'}, 'match state { stop { } st| }': {'start', 'wait', 'else'},
                            'match state { | stop { } else { } }': {'start', 'wait'}, 'match state { stop { } |': {'start', 'wait', 'else'}}.items():
            with self.subTest(body):
                self.assertEqual(set(self.offered(start + body + '\n}\n')), names)
        found = self.offered(start + 'let a = |\n}\n')
        self.assertEqual((found['State']['kind'], found['match']['kind']), (13, 14))
        self.assertNotIn('enum', found)
        self.assertIn('State', self.offered(start + 'let a: |\n}\n'))
        self.assertIn('state', self.offered(start + 'match |\n}\n'))

    def test_fields_of_cases(self):
        start = 'enum Found { at(place: i64, sure: bool), nothing }\nfn f(found: Found) {\n    '
        for body, names in {'let a = Found.|': {'at', 'nothing'}, 'let a = Found.at(|)': {'place', 'sure'}, 'let a = Found.at(sure: true, |)': {'place'},
                            'f(Found.at(pl|': {'place', 'sure'}, 'match found { at(|) { } }': {'place', 'sure'}, 'match found { at(sure, |) { } nothing { } }': {'place'},
                            'match found { at(|': {'place', 'sure'}, 'match found { nothing(|) { } }': set(), 'let a = Found.nothing(|)': set(),
                            'match found { | }': {'at', 'nothing', 'else'}}.items():
            with self.subTest(body):
                self.assertEqual(set(self.offered(start + body + '\n}\n')), names)
        found = self.offered(start + 'match found { at(place, sure) { let a = | } nothing { } }\n}\n')
        self.assertEqual(found['place']['detail'], 'let place: i64')
        self.assertNotIn('place', self.offered(start + 'match found { at(place, sure) { } nothing { let a = | } }\n}\n'))

    def test_fields_of_a_new_value(self):
        self.assertEqual(set(self.inside('let p = Point(|)')), {'x', 'size'})
        self.assertEqual(set(self.inside('let p = Point(x: 1.0, |)')), {'size'})

    def test_types(self):
        for text in ('fn f(a: |) { }', 'fn f() -> | { }', 'fn f() { let a: | }', 'fn f(a: [|]) { }', 'struct Other { a: | }'):
            with self.subTest(text):
                self.assertEqual(set(self.offered('import File from system\nstruct Point { x: f64 }\n' + text)) - {'Other'},
                                 {'i64', 'f64', 'u8', 'bool', 'str', 'File', 'Point'})

    def test_imports(self):
        found = self.offered('import | from numbers\n')
        self.assertLessEqual({'exp', 'sum'}, set(found))
        self.assertIn('pub fn sum', found['sum']['detail'])
        self.assertNotIn('sum', self.offered('import sum, | from numbers\n'))
        self.assertLessEqual({'read', 'File', 'expect'}, set(self.offered('import | from system\n')))
        self.assertEqual(set(self.offered('import a from |\n')), {'numbers', 'system', 'text'})
        self.write('b.mend', 'pub fn shown() { }\nfn hidden() { }\n')
        self.assertEqual(set(self.offered('import | from "b.mend"\n')), {'shown'})

    def test_packages(self):
        self.packages()
        self.write('app/packages/notes/other.mend', '')
        self.write('app/deep/b.mend', '')
        for name in 'app/main.mend', 'app/deep/b.mend', 'app/packages/table/table.mend':
            with self.subTest(name):
                self.version, self.name = 0, name
                own = {'table'} if 'packages' in name else set()
                self.assertEqual(set(self.offered('import a from |\n')), {'numbers', 'system', 'text', 'csv', 'table'} - own)
                self.assertEqual(set(self.offered('import | from csv\n')), {'cells'})

    def test_places_without_names(self):
        for body in ('// fir|', 'print("fir|")', 'let fir| = 1', 'print(1|)', 'print(1.|)'):
            with self.subTest(body):
                self.assertEqual(self.inside(body), {})

    def test_the_real_text_is_not_changed(self):
        self.offered('fn main() { let a = 1 a| }\n')
        self.running.log.clear()
        self.assertIsNone(self.running.at('hover', self.uri('a.mend'), {'start': {'line': 0, 'character': 5}}))
        self.assertFalse([message for message in self.running.log if message.get('method')])


class Examples(Server):
    def test_every_program_of_the_repository(self):
        """Every place in every file has an answer, and none ends the server."""
        editor = self.editor()
        for path in sorted([*ROOT.glob('examples/*.mend'), *ROOT.glob('lib/*.mend'), *ROOT.glob('apps/*/*.mend')]):
            with self.subTest(path.name):
                text, uri = path.read_text(encoding='utf8'), path.as_uri()
                editor.open(uri, text)
                self.assertEqual(editor.errors(uri), [])
                self.assertTrue(editor.ask('textDocument/documentSymbol', {'textDocument': {'uri': uri}})['result'])
                for line, words in list(enumerate(text.split('\n')))[::7]:
                    for method in ('hover', 'definition', 'completion'):
                        answer = editor.ask('textDocument/' + method, {'textDocument': {'uri': uri}, 'position': {'line': line, 'character': len(words) // 2}})
                        self.assertNotIn('error', answer)
                editor.shut(uri)


if __name__ == '__main__':
    unittest.main()
