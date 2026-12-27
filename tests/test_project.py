"""Keep Mend's own files consistent with the pinned compiler."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from compiler.checker import TYPES
from compiler.lexer import KEYWORDS

ROOT = Path(__file__).resolve().parent.parent
CODE = re.compile(r"'(E\d{4})'")


class Specification(unittest.TestCase):
    text = (ROOT / 'docs/SPEC.md').read_text(encoding='utf8')

    def test_reserved_words_match_the_compiler(self):
        words = re.search(r'reserved:\n\n```text\n(.*?)\n```', self.text, re.S).group(1).split()
        self.assertEqual(set(words), KEYWORDS)

    def test_every_diagnostic_code_is_listed(self):
        emitted = {c for p in (ROOT / 'compiler').glob('*.py') for c in CODE.findall(p.read_text(encoding='utf8'))}
        self.assertEqual(set(re.findall(r'^\| (E\d{4}) ', self.text, re.M)), emitted)


class Editor(unittest.TestCase):
    folder = ROOT / 'editors/vscode'

    def test_grammar_covers_keywords_types_and_operators(self):
        grammar = json.loads((self.folder / 'syntaxes/mend.tmLanguage.json').read_text())
        rules = [(re.compile(p['match']), p) for p in grammar['patterns'] if 'match' in p]

        def scope(text):
            """Scope of the first rule that matches at the start of the text."""
            match, rule = next((m, r) for m, r in ((x.match(text), r) for x, r in rules) if m)
            return rule.get('name') or rule['captures'][str(match.lastindex)]['name']

        for word in KEYWORDS:
            self.assertRegex(scope(word), r'^(keyword|constant\.language|support\.function)', word)
        for name in TYPES:
            self.assertEqual(scope(': ' + name), 'support.type.mend')
        for op in '+ - * / % < > <= >= == != && || ! ='.split():
            self.assertEqual(scope(op), 'keyword.operator.mend', op)
        self.assertEqual(scope('letter('), 'entity.name.function.call.mend')

    def test_manifest_files_exist(self):
        manifest = json.loads((self.folder / 'package.json').read_text())['contributes']
        language = manifest['languages'][0]
        self.assertEqual(language['extensions'], ['.mend'])
        for path in (language['configuration'], *language['icon'].values(), manifest['grammars'][0]['path']):
            self.assertTrue((self.folder / path).is_file(), path)
        json.loads((self.folder / language['configuration']).read_text())


class Workloads(unittest.TestCase):
    def test_benchmark_programs_are_valid(self):
        for path in sorted((ROOT / 'bench/workloads').glob('*.mend')):
            with self.subTest(path.name):
                subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'check', str(path)], check=True)


if __name__ == '__main__':
    unittest.main()
