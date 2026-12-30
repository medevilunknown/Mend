"""The mend command, started the way a person starts it."""
import os
import re
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEND = ROOT / 'mend'
CC = os.environ.get('CC', 'cc')
ECHO = '''fn main(arguments: [str]) {
    let mut i = 0
    while i < arguments.len { print(arguments[i]) i = i + 1 }
}
'''


class Command(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, text):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)

    def mend(self, *words, program=MEND, **options):
        """Status, output and errors, started in the temporary folder."""
        done = subprocess.run([str(program), *words], cwd=self.folder, capture_output=True, text=True, **options)
        return done.returncode, done.stdout, done.stderr

    def test_run_gives_everything_after_the_file_to_the_program(self):
        self.write('echo.mend', ECHO)
        given = ['Asha', '--cc', 'none', '--', '-h', '']
        self.assertEqual(self.mend('run', '--cc', CC, 'echo.mend', *given), (0, '\n'.join(given) + '\n', ''))
        self.assertEqual(self.mend('run', '--cc=' + CC, 'echo.mend'), (0, '', ''))

    def test_run_gives_the_status_of_the_program(self):
        self.write('stop.mend', 'import stop from system\nfn main() { stop(u8(7)) }\n')
        self.assertEqual(self.mend('run', 'stop.mend'), (7, '', ''))
        self.write('trap.mend', 'fn main() { let a = [1] let mut i = 0 while i < 2 { print(a[i]) i = i + 1 } }\n')
        status, output, errors = self.mend('run', 'trap.mend')
        self.assertEqual((status, output), (101, '1\n'))
        self.assertIn('index out of range', errors)

    def test_build_writes_to_the_current_folder(self):
        self.write('src/hello.mend', 'fn main() { print("hello") }\n')
        self.assertEqual(self.mend('build', 'src/hello.mend'), (0, 'build/hello\n', ''))
        self.assertEqual(subprocess.check_output([str(self.folder / 'build/hello')]), b'hello\n')

    def test_check_runs_nothing_and_needs_no_main(self):
        self.write('hello.mend', 'fn main() { print("hello") }\n')
        self.write('rows.mend', 'import sum from numbers\npub fn total(a: [f64]) -> f64 { return sum(a) }\n')
        # No C compiler is needed either.
        for name in ('hello.mend', 'rows.mend'):
            self.assertEqual(self.mend('check', '--cc', 'none', name), (0, '', ''))

    def test_check_reports_errors(self):
        cases = {'fn half(n: i64) -> i64 { return true }\n': 'E0300', 'fn main(n: i64) { }\n': 'E0204',
                 '@deny(io) fn quiet() { print(1) }\n': 'E0400'}
        for text, code in cases.items():
            with self.subTest(code):
                self.write('wrong.mend', text)
                status, output, errors = self.mend('check', 'wrong.mend')
                self.assertEqual((status, output), (1, ''))
                self.assertRegex(errors, r'^wrong\.mend:1:\d+: error\[' + code)

    def test_run_and_build_need_main(self):
        self.write('rows.mend', 'pub fn one() -> i64 { return 1 }\n')
        for action in ('run', 'build'):
            status, _, errors = self.mend(action, 'rows.mend')
            self.assertEqual(status, 1)
            self.assertIn('E0204', errors)

    def test_c_code(self):
        self.write('add.h', '#include <stdint.h>\nint64_t add(int64_t a, int64_t b);\n')
        self.write('add.c', '#include "add.h"\nint64_t add(int64_t a, int64_t b) { return a + b; }\n')
        self.write('sum.mend', 'extern "add.h" fn add(a: i64, b: i64) -> i64\nfn main() { print(add(2, 3)) }\n')
        self.assertEqual(self.mend('run', '--with', 'add.c', '--lib', 'm', 'sum.mend'), (0, '5\n', ''))

    def test_from_another_folder_and_through_a_link(self):
        self.write('hello.mend', 'import sum from numbers\nfn main() { print(sum([1.0, 2.0])) }\n')
        link = self.folder / 'another-name'
        link.symlink_to(MEND)
        for program in (MEND, link):
            self.assertEqual(self.mend('run', 'hello.mend', program=program), (0, '3.0\n', ''))
        path = {**os.environ, 'PATH': f'{self.folder}{os.pathsep}{os.environ["PATH"]}'}
        self.assertEqual(self.mend('run', 'hello.mend', program='another-name', env=path), (0, '3.0\n', ''))

    def test_mistakes_get_one_line(self):
        self.write('hello.mend', 'fn main() { }\n')
        self.write('notes.txt', '')
        cases = [(['run', 'gone.mend'], 1, 'mend: gone.mend: No such file or directory'),
                 (['run', 'notes.txt'], 1, 'mend: notes.txt: expected a .mend file'),
                 (['run', '--cc', 'no-such-compiler', 'hello.mend'], 1, 'mend: cannot find the C compiler no-such-compiler'),
                 (['check', '--lib', 'm', 'hello.mend'], 1, 'mend: --with and --lib are only for run and build'),
                 (['build', 'hello.mend', '--cc', CC], 2, 'mend: only run takes something after the file. Options stand before it')]
        for words, status, message in cases:
            with self.subTest(words):
                done = self.mend(*words)
                self.assertEqual(done[:2], (status, ''))
                self.assertTrue(done[2].startswith(message), done[2])
                self.assertEqual(done[2].count('\n'), 1)
        for words in (['run'], ['jump', 'hello.mend'], ['run', '--fast', 'hello.mend'], ['run', '--cc'], []):
            with self.subTest(words):
                status, output, errors = self.mend(*words)
                self.assertEqual((status, output), (2, ''))
                self.assertIn('usage: mend', errors)

    def test_help(self):
        for words in (['--help'], ['-h'], ['run', '--help']):
            status, output, errors = self.mend(*words)
            self.assertEqual((status, errors), (0, ''))
            for action in ('check', 'run', 'build'):
                self.assertRegex(output, rf'(?m)^  {action} ')

    def test_ctrl_c_stops_quietly(self):
        self.write('forever.mend', 'import errors, write from system\nfn main() {\n    let mut out = errors()\n'
                                   '    write(mut out, "x".bytes, 0, 1)\n    let mut go = true\n    while go { go = true }\n}\n')
        # A shell lets programs in the background ignore Ctrl-C, and they would inherit that from this test.
        process = subprocess.Popen([str(MEND), 'run', 'forever.mend'], cwd=self.folder, stderr=subprocess.PIPE, start_new_session=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        with process:
            try:
                self.assertEqual(process.stderr.read(1), b'x')
                os.killpg(process.pid, signal.SIGINT)
                self.assertEqual(process.communicate(timeout=20)[1], b'')
                self.assertEqual(process.returncode, 130)
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)

    def test_the_first_command_of_the_readme(self):
        first = re.compile(r'\n(\./mend run [^\n]*)\n```\n\n```text\n([^`]*)```')
        for name in ('README.md', 'site/pages/install.md'):
            with self.subTest(name):
                line, output = first.search((ROOT / name).read_text(encoding='utf8')).groups()
                self.assertEqual(subprocess.check_output(line.split(), cwd=ROOT, text=True), output)


if __name__ == '__main__':
    unittest.main()
