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
