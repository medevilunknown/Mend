"""Driver and example tests. Mend carries a copy with its pinned compiler."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compiler.anvil import compile_source

ANVIL = [sys.executable, str(Path('compiler/anvil.py').resolve())]
EXAMPLES = {
    'main': 'Hello, Mend!\n',
    'greeting': 'Hello from Anvil!\nMend → C11 → native\n',
    'functions': '21\nshares a factor\ncoprime\n',
    'primes': 'primes below 1000\n168\n',
    'sieve': '2\n3\n5\n7\n11\n13\n17\n19\n23\n29\n31\n37\n41\n43\n47\n',
    'robot': '1\n0\n5\n',
}
NO_COMPILER = ('anvil: cannot find the C compiler missing-compiler. Install one (macOS: xcode-select --install, '
               'Debian or Ubuntu: sudo apt install gcc) or choose one with --cc\n')


def anvil(*args, **kwargs):
    return subprocess.run([*ANVIL, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)


class Anvil(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write(self, text, name='test.mend'):
        path = self.tmp / name
        path.write_bytes(text.encode('utf8'))
        return path

    def test_rejections(self):
        for bad in ['', 'fn main(){', 'fn main(){} x', 'fn main(){print("bad\\q")}',
                    'fn other(){}', 'fn main(){exit()}', 'fn main(){print(2 + "x")}']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_source(bad)

    def test_bad_bindings(self):
        for code, expected in [('print(x)', '2:7: unknown binding x'),
                               ('let x="" let x="b"', '2:14: duplicate binding x'),
                               ('let print=""', 'expected identifier')]:
            with self.assertRaisesRegex(ValueError, expected):
                compile_source('fn main(){\n' + code + '}')

    def test_native_output_bytes(self):
        path = self.write('// test\nfn main(){print("100%") let a="//" print(a) print("हाय\\u0000!")}')
        self.assertEqual(anvil('run', path).stdout, '100%\n//\nहाय\0!\n'.encode())

    def test_examples(self):
        for name, expected in EXAMPLES.items():
            for action in ('run', 'interpret'):
                with self.subTest(name, action=action):
                    done = anvil(action, f'examples/{name}.mend')
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (0, expected.encode(), b''))

    def test_frontend_without_cc(self):
        for action in ('check', 'emit-c', 'emit-ir', 'emit-ast', 'interpret'):
            with self.subTest(action):
                done = anvil(action, 'examples/main.mend', '--cc', 'missing-compiler')
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout == b'', action == 'check')

    def test_check_does_not_execute(self):
        done = anvil('check', self.write('fn main() { while true { print("no") } }'), timeout=20)
        self.assertEqual((done.returncode, done.stdout), (0, b''))

    def test_build(self):
        source = Path('examples/greeting.mend').resolve()
        done = anvil('build', source, cwd=self.tmp)
        self.assertEqual(done.stdout, b'build/greeting\n')
        self.assertEqual(subprocess.check_output([str(self.tmp / 'build/greeting')]).decode(), EXAMPLES['greeting'])

    def test_rebuild_while_the_old_program_runs(self):
        path = self.write('fn main() { while true {} }')
        anvil('build', path, cwd=self.tmp)
        old = subprocess.Popen([str(self.tmp / 'build/test')])
        self.addCleanup(old.wait)
        self.addCleanup(old.kill)
        self.write('fn main() { print("new") }')
        done = anvil('build', path, cwd=self.tmp)
        self.assertEqual((done.returncode, done.stderr), (0, b''))
        self.assertEqual(subprocess.check_output([str(self.tmp / 'build/test')]), b'new\n')
        self.assertIsNone(old.poll())
        self.assertEqual([p.name for p in (self.tmp / 'build').iterdir()], ['test'])

    def test_machine_readable_ir(self):
        done = anvil('emit-ir', 'examples/main.mend', '--json')
        data = json.loads(done.stdout)
        self.assertEqual(data['schema'], 'anvil-ir/0')
        ops = data['functions'][0]['blocks'][0]['instructions']
        self.assertEqual([(i['op'], i['effects']) for i in ops], [('const', []), ('print', ['io'])])

    def test_diagnostics_go_to_stderr_with_status_1(self):
        path = self.write('fn main() {\n  print(nope)\n}')
        done = anvil('check', path)
        self.assertEqual((done.returncode, done.stdout), (1, b''))
        self.assertTrue(done.stderr.decode().startswith(f'{path}:2:9: error[E0200]: unknown binding nope\n'))
        found, = json.loads(anvil('check', path, '--json').stderr)['errors']
        self.assertEqual((found['code'], found['line'], found['column'], found['span']), ('E0200', 2, 9, [20, 24]))

    def test_traps_exit_101_after_flushing_output(self):
        path = self.write('fn main() { let zero = 0 print("before") print(1 / zero) }')
        for action in ('run', 'interpret'):
            with self.subTest(action):
                done = anvil(action, path)
                self.assertEqual((done.returncode, done.stdout), (101, b'before\n'))
                self.assertEqual(done.stderr, b'trap: division by zero at 1:48\n')

    def test_input_errors_have_no_traceback(self):
        for path in (self.tmp / 'missing.mend', self.write('fn main(){}', 'wrong.txt'), self.tmp):
            done = anvil('check', path)
            self.assertEqual(done.returncode, 1)
            self.assertNotIn(b'Traceback', done.stderr)
        done = anvil('run', 'examples/main.mend', '--cc', 'missing-compiler')
        self.assertEqual((done.returncode, done.stderr.decode()), (1, NO_COMPILER))


if __name__ == '__main__':
    unittest.main()
