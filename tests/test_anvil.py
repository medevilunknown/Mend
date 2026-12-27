import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from compiler.anvil import compile_source


class Anvil(unittest.TestCase):
    def test_rejections(self):
        for bad in ['', 'fn main(){', 'fn main(){print(2)}', 'fn main(){} x',
                    'fn main(){print("bad\\q")}', 'fn other(){}', 'fn main(){exit()}']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_source(bad)

    def test_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'test.mend'
            p.write_text('// test\nfn main(){print("100%") print("हाय\\u0000!")}', encoding='utf8')
            out = subprocess.check_output([sys.executable, 'compiler/anvil.py', 'run', p])
            self.assertEqual(out, '100%\nहाय\0!\n'.encode())

    def test_bindings(self):
        from compiler.anvil import parse
        self.assertEqual(parse('fn main(){let a="//" print(a) print(a)}'), (b'//', b'//'))

    def test_bad_bindings(self):
        for code, expected in [('print(x)', '2:7: unknown binding x'),
                               ('let x="" let x="b"', '2:14: duplicate binding x'),
                               ('let print=""', 'expected identifier')]:
            with self.assertRaisesRegex(ValueError, expected):
                compile_source('fn main(){\n' + code + '}')

    def test_frontend_without_cc(self):
        for op in ('check', 'emit-c'):
            out = subprocess.check_output([sys.executable, 'compiler/anvil.py', op,
                                           'examples/main.mend', '--cc', 'missing-compiler'])
            if op == 'check':
                self.assertEqual(out, b'')
            else:
                self.assertIn(b'int main(void)', out)

    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.check_call([sys.executable, str(Path('compiler/anvil.py').resolve()),
                                   'build', str(Path('examples/greeting.mend').resolve())], cwd=tmp)
            self.assertEqual(subprocess.check_output([str(Path(tmp)/'build/greeting')]),
                             'Hello from Anvil!\nMend → C11 → native\n'.encode())
