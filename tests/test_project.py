"""Keep Mend's own files consistent with the pinned compiler."""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from compiler.effects import EFFECTS
from compiler.layout import SCALARS
from compiler.lexer import KEYWORDS
from experiments import registry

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
        self.assertEqual(scope('sqrt(2.0)'), 'support.function.builtin.mend')
        for name in SCALARS:
            self.assertEqual(scope(': ' + name), 'support.type.mend')
            self.assertEqual(scope(f'[8 of {name}]'), 'support.type.mend')
        self.assertEqual(scope('[8 of 0]'), 'keyword.other.of.mend')
        # After new, the length can be any expression.
        self.assertEqual(scope('of 0]'), 'keyword.other.of.mend')
        self.assertEqual(scope('of(1)'), 'entity.name.function.call.mend')
        for text in (': [i64]', ': [Point]', '-> [u8]'):
            self.assertEqual(scope(text), 'punctuation.section.array.mend', text)
        # The word is not reserved.
        self.assertNotIn('of', KEYWORDS)
        for op in '+ - * / % < > <= >= == != && || ! ='.split():
            self.assertEqual(scope(op), 'keyword.operator.mend', op)
        self.assertEqual(scope('letter('), 'entity.name.function.call.mend')
        for text in ('struct Point', ': Point', '-> Point', '[8 of Point]'):
            self.assertEqual(scope(text), 'entity.name.type.mend', text)
        self.assertEqual(scope('enum State'), 'entity.name.type.mend')
        self.assertEqual(scope('State.start'), 'variable.other.enummember.mend')
        # A new structure is a value, not a type.
        self.assertEqual(scope('[8 of Point(x: 1)]'), 'keyword.other.of.mend')

    def test_brackets_are_matched(self):
        settings = json.loads((self.folder / 'language-configuration.json').read_text())
        self.assertIn(['[', ']'], settings['brackets'])
        self.assertIn({'open': '[', 'close': ']'}, settings['autoClosingPairs'])

    def test_grammar_covers_contracts(self):
        grammar = json.loads((self.folder / 'syntaxes/mend.tmLanguage.json').read_text())
        rule = next(p for p in grammar['patterns'] if re.match(p.get('begin', '$^'), '@deny(io)'))
        names = re.compile(rule['patterns'][0]['match'])
        for effect in EFFECTS:
            self.assertTrue(names.fullmatch(effect), effect)
        self.assertIsNone(names.fullmatch('ioo'))
        self.assertTrue(re.match(rule['end'], ')'))
        # An unfinished contract must not swallow the function after it.
        self.assertTrue(re.match(rule['end'], 'fn main'))

    def test_grammar_covers_tests(self):
        grammar = json.loads((self.folder / 'syntaxes/mend.tmLanguage.json').read_text())
        rule = next(p for p in grammar['patterns'] if re.match(p.get('match', '$^'), '@test fn a() { }'))
        self.assertEqual(rule['name'], 'storage.modifier.test.mend')
        self.assertFalse(re.match(rule['match'], '@tests'))
        # The word is not reserved.
        self.assertFalse({'test', 'expect'} & KEYWORDS)

    def test_grammar_covers_calls_to_c(self):
        grammar = json.loads((self.folder / 'syntaxes/mend.tmLanguage.json').read_text())
        rule = next(p for p in grammar['patterns'] if re.match(p.get('begin', '$^'), '@assume(no io)'))
        self.assertTrue(re.match(rule['end'], 'extern "a.h"'))
        self.assertTrue(any(re.fullmatch(p['match'], 'no') for p in rule['patterns']))
        extern = next(p for p in grammar['patterns'] if re.match(p.get('match', '$^'), 'extern "stdlib.h" fn'))
        self.assertEqual(extern['name'], 'keyword.declaration.extern.mend')
        # The word is not reserved.
        self.assertFalse(re.match(extern['match'], 'extern(3)'))
        self.assertNotIn('extern', KEYWORDS)

    def test_grammar_covers_imports(self):
        grammar = json.loads((self.folder / 'syntaxes/mend.tmLanguage.json').read_text())
        rule = next(p for p in grammar['patterns'] if re.match(p.get('begin', '$^'), 'import a from "a.mend"'))
        for text in ('from numbers', 'from "a.mend"', '"a.mend"', 'fn main', 'pub fn', '@deny(io)', 'import b'):
            # An unfinished import must not swallow what follows.
            self.assertTrue(re.match(rule['end'], text), text)
        self.assertFalse(re.match(rule['end'], 'from, to from "a.mend"'))
        names = [next(p['name'] for p in rule['patterns'] if re.match(p['match'], text)) for text in ('as b', 'as, b', 'Row', 'half')]
        self.assertEqual(names, ['keyword.control.as.mend', 'entity.name.function.mend', 'entity.name.type.mend', 'entity.name.function.mend'])
        # The words are not reserved.
        self.assertFalse({'from', 'as'} & KEYWORDS)

    def test_manifest_files_exist(self):
        manifest = json.loads((self.folder / 'package.json').read_text())['contributes']
        language = manifest['languages'][0]
        self.assertEqual(language['extensions'], ['.mend'])
        for path in (language['configuration'], *language['icon'].values(), manifest['grammars'][0]['path']):
            self.assertTrue((self.folder / path).is_file(), path)
        json.loads((self.folder / language['configuration']).read_text())

    def test_package_is_complete_and_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            built = []
            for name in ('a.vsix', 'b.vsix'):
                path = Path(tmp) / name
                subprocess.run([sys.executable, str(self.folder / 'package.py'), str(path)], check=True, stdout=subprocess.PIPE)
                built.append(path.read_bytes())
            self.assertEqual(*built)
            with zipfile.ZipFile(path) as package:
                self.assertIsNone(package.testzip())
                names = set(package.namelist())
                manifest = json.loads(package.read('extension/package.json'))
                about = ElementTree.fromstring(package.read('extension.vsixmanifest'))
                types = ElementTree.fromstring(package.read('[Content_Types].xml'))
        space = '{http://schemas.microsoft.com/developer/vsx-schema/2011}'
        identity = about.find(f'.//{space}Identity')
        self.assertEqual((identity.get('Id'), identity.get('Publisher'), identity.get('Version')),
                         (manifest['name'], manifest['publisher'], manifest['version']))
        # The Marketplace refuses private extensions.
        self.assertNotIn('private', manifest)
        offered = manifest['contributes']
        language = offered['languages'][0]
        needed = [manifest['icon'], language['configuration'], *language['icon'].values(), offered['grammars'][0]['path'],
                  'README.md', 'LICENSE.txt', 'LICENSE-MIT.txt', 'EXCEPTION.txt']
        for file in needed:
            self.assertIn((Path('extension') / file).as_posix(), names)
        for asset in about.iter(f'{space}Asset'):
            self.assertIn(asset.get('Path'), names)
        known = {t.get('Extension') for t in types}
        self.assertLessEqual({n.rsplit('.', 1)[1] for n in names if n != '[Content_Types].xml'}, {k.lstrip('.') for k in known})


class Capabilities(unittest.TestCase):
    """docs/capabilities.json claims nothing without evidence."""

    def test_every_claim_has_evidence(self):
        data = json.loads((ROOT / 'docs/capabilities.json').read_text(encoding='utf8'))
        entries = data['capabilities']
        ids = [entry['id'] for entry in entries]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in entries:
            with self.subTest(entry['id']):
                self.assertEqual(entry.keys(), entries[0].keys())
                for field in ('status', 'specification', 'implementation', 'tests', 'benchmarks', 'documentation'):
                    self.assertIn(entry[field], [*data['statuses'], None], field)
                self.assertLessEqual(set(entry['depends_on']), set(ids))
                self.assertTrue(entry['next_action'])
                local = [link.split('#')[0] for link in entry['evidence'] if not link.startswith('https://')]
                for link in local:
                    self.assertTrue((ROOT / link).exists(), link)
                if entry['implementation']:
                    self.assertTrue(entry['evidence'])
                if entry['status'] in ('TESTED', 'BENCHMARKED', 'STABLE'):
                    self.assertEqual((entry['implementation'], entry['tests']), ('TESTED', 'TESTED'))
                if entry['status'] == 'BENCHMARKED':
                    self.assertEqual(entry['benchmarks'], 'BENCHMARKED')


class LibraryEffects(unittest.TestCase):
    """What the public functions of the library can do is written down, so that a change is a decision."""

    def effects(self, path):
        done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'effects', '--public', str(path)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_the_lists_are_current(self):
        files = sorted((ROOT / 'lib').glob('*.mend'))
        self.assertEqual([path.stem for path in files], sorted(path.stem for path in (ROOT / 'lib').glob('*.effects')))
        for path in files:
            with self.subTest(path.name):
                self.assertEqual(self.effects(path), path.with_suffix('.effects').read_text(),
                                 f'If the change is intended: python3 compiler/anvil.py effects --public lib/{path.name} > lib/{path.stem}.effects')

    def test_a_new_effect_is_noticed(self):
        text = (ROOT / 'lib/numbers.mend').read_text()
        line = 'pub fn transposed(a: Matrix) -> Matrix {'
        self.assertEqual(text.count(line), 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'numbers.mend'
            path.write_text(text.replace(line, line + ' print(1)'))
            before, after = (ROOT / 'lib/numbers.effects').read_text().splitlines(), self.effects(path).splitlines()
        self.assertEqual([(old, new) for old, new in zip(before, after) if old != new],
                         [('transposed: arithmetic, alloc', 'transposed: io, arithmetic, alloc')])
        self.assertEqual(len(before), len(after))


class ArgumentsAndStatus(unittest.TestCase):
    def test_the_example_in_the_specification(self):
        section = (ROOT / 'docs/SPEC.md').read_text(encoding='utf8').split('## Arguments and exit status')[1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'hello.mend'
            path.write_text(section.split('```rust\n')[1].split('```')[0])
            for action in 'run', 'interpret':
                for given, expected in ((['Asha', 'Rao Vikram'], (0, 'Asha\n')), ([], (1, 'give at least one name\n'))):
                    with self.subTest(action, given=given):
                        done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), action, str(path), '--', *given],
                                              capture_output=True, text=True)
                        self.assertEqual((done.returncode, done.stdout), expected)

    def test_the_example_with_files(self):
        section = (ROOT / 'docs/SPEC.md').read_text(encoding='utf8').split('### Files\n')[1]
        data = bytes(range(256)) * 300
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'copy.mend').write_text(section.split('```rust\n')[1].split('```')[0])
            (folder / 'from').write_bytes(data)
            for action in 'run', 'interpret':
                for given, expected in ((['from', 'to'], (0, '')), (['gone', 'x'], (1, 'does not exist\n')),
                                        (['from', '.'], (1, 'is a folder\n')), ([], (1, 'give the name of a file and one for the copy\n'))):
                    with self.subTest(action, given=given):
                        done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), action, 'copy.mend', '--', *given],
                                              cwd=tmp, capture_output=True, text=True)
                        self.assertEqual((done.returncode, done.stdout), expected)
                self.assertEqual((folder / 'to').read_bytes(), data)
                (folder / 'to').unlink()
            self.assertFalse((folder / 'x').exists())


class Missing(unittest.TestCase):
    """What the documents call missing has to be missing. Otherwise they are out of date."""

    # Words in the document, and a program that needs what they say is not there.
    CLAIMS = [
        ('docs/SPEC.md', 'Fractions with 32 bits', 'fn main() { let x: f32 = 1.5 }'),
        ('docs/SPEC.md', 'other integer sizes', 'fn main() { let x: i32 = 1 }'),
        ('docs/SPEC.md', 'methods, ', 'struct A { x: i64 } fn A.get(a: A) -> i64 { return a.x } fn main() { }'),
        ('docs/SPEC.md', 'comparing, joining and building strings', 'fn main() { print("a" + "b") }'),
        ('docs/SPEC.md', 'comparing, joining and building strings', 'fn main() { print("a" == "b") }'),
        ('docs/SPEC.md', 'generics', 'fn same<T>(a: T) -> T { return a } fn main() { }'),
        ('docs/SPEC.md', 'traits, ', 'trait A { } fn main() { }'),
        ('docs/SPEC.md', 'arrays of any length inside other arrays', 'struct A { x: [i64] } fn f(a: [A]) { } fn main() { }'),
        ('docs/SPEC.md', 'concurrency', 'fn f() { } fn main() { spawn f() }'),
        ('docs/SPEC.md', 'text, structures', 'extern "a.h" fn f(s: str) fn main() { }'),
        ('docs/SCORECARD.md', 'not inside other arrays', 'fn main() { let a = new [3 of new [1 of 0]] }'),
        ('docs/SCORECARD.md', 'not text or structures', 'struct A { x: i64 } extern "a.h" fn f(a: A) fn main() { }'),
    ]
    # The same for what is there.
    PRESENT = [('docs/SPEC.md', 'import exp, sum from numbers', 'import exp, sum from numbers fn main() { print(sum([exp(1.0)])) }'),
               ('docs/SPEC.md', '## Modules', 'pub struct A { x: i64 } pub fn f() -> A { return A(x: 1) } fn main() { }'),
               ('docs/SPEC.md', '## Tests', 'import expect from system @test fn a() { expect(true) } fn main() { }'),
               ('docs/SPEC.md', '### The bytes of a string', 'fn main() { print("a".bytes[0]) print("a".bytes.len) }'),
               ('docs/SPEC.md', '| `f64` | [Fractions]', 'fn main() { let x: f64 = 1.5 }'),
               ('docs/SPEC.md', 'Arrays of any length', 'fn f(mut a: [i64]) { a[0] = a.len } fn main() { }'),
               ('docs/SPEC.md', '### Memory and owners', 'fn f(move a: [i64]) { } fn main() { let a = new [3 of 0] f(move a) }'),
               ('docs/SPEC.md', '## Enumerations', 'enum A { b, c } fn main() { match A.b { b { } else { } } }'),
               ('docs/SPEC.md', '### Cases with fields', 'enum A { b(c: i64), d } fn main() { match A.b(c: 1) { b(c) { print(c) } d { } } }'),
               ('docs/SPEC.md', '### Cases that own arrays', 'enum A { b(c: [i64]), d } fn main() { let a = A.d match move a { b(c) { let e = move c } d { } } }'),
               ('docs/SPEC.md', '### Structures that own arrays', 'struct A { x: [i64] } fn main() { let a = A(x: new [1]) let b = move a }'),
               ('docs/SCORECARD.md', '| Memory that grows while running | In part', 'fn main() { let n = 3 let a = new [n of 0] }'),
               ('docs/SCORECARD.md', '| Can call C | In part', 'extern "a.h" fn f(a: [2 of u8]) -> i64 fn main() { }'),
               ('docs/SCORECARD.md', '| Yes, `@deny(io)` |', '@deny(io) fn main() { }'),
               ('docs/SCORECARD.md', '| Yes, `@deny(alloc)` |', '@deny(alloc, free) fn main() { print(1) }')]

    def test_claims_about_the_language_are_current(self):
        for accepted, claims in (False, self.CLAIMS), (True, self.PRESENT):
            for file, words, program in claims:
                with self.subTest(file, words=words), tempfile.TemporaryDirectory() as tmp:
                    self.assertIn(words, (ROOT / file).read_text(encoding='utf8'))
                    path = Path(tmp) / 'program.mend'
                    path.write_text(program)
                    done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'check', str(path)], capture_output=True)
                    self.assertEqual(done.returncode, 0 if accepted else 1, done.stderr.decode())


class Registry(unittest.TestCase):
    data = json.loads((ROOT / 'experiments/registry.json').read_text(encoding='utf8'))

    def test_records_are_complete(self):
        self.assertEqual(registry.problems(self.data, ROOT), [])
        self.assertEqual(self.data['privacy'], 'public')

    def test_every_experiment_has_a_record(self):
        folders = {p.name for p in (ROOT / 'experiments').iterdir() if re.fullmatch(r'\d{3}', p.name)}
        self.assertEqual(folders, {r['id'] for r in self.data['experiments'] if re.fullmatch(r'\d{3}', r['id'])})

    def test_mistakes_are_found(self):
        for change, message in [({'status': 'done'}, 'status is not one of'), ({'id': '002'}, 'the ID is used twice'),
                                ({'privacy': 'private'}, 'a private record is in a public registry'),
                                ({'raw_data': []}, 'something measured needs raw data'), ({'raw_data': ['none.csv']}, 'no such file'),
                                ({'verification': 'reported'}, 'was only reported has no raw data'), ({'date': 'today'}, 'the date is not'),
                                ({'limitations': []}, 'limitations is empty'), ({'related': ['999']}, 'which is not here'),
                                ({'extra': 1}, 'missing or unknown fields')]:
            with self.subTest(change):
                data = copy.deepcopy(self.data)
                data['experiments'][0].update(change)
                self.assertIn(message, '\n'.join(registry.problems(data, ROOT)))

    def test_import_adds_and_never_replaces(self):
        def run(*args):
            return subprocess.run([sys.executable, str(ROOT / 'experiments/registry.py'), *map(str, args)], capture_output=True, text=True)

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'experiments').mkdir()
            old, new = Path(tmp) / 'experiments/registry.json', Path(tmp) / 'new.json'
            records = [r for r in self.data['experiments'] if r['id'] in ('H-001', 'H-002')]
            old.write_text(json.dumps({**self.data, 'experiments': records[:1]}))
            new.write_text(json.dumps({**self.data, 'experiments': records[1:]}))
            self.assertEqual(run('--file', old, 'import', new).stdout, '2 records\n')
            before = old.read_bytes()
            self.assertIn('the ID is used twice', run('--file', old, 'import', new).stderr)
            self.assertEqual(old.read_bytes(), before)
            self.assertEqual(json.loads(run('--file', old, 'export').stdout)['experiments'], records)


class Workloads(unittest.TestCase):
    def test_benchmark_programs_are_valid(self):
        for path in sorted((ROOT / 'bench/workloads').glob('*.mend')):
            with self.subTest(path.name):
                subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'check', str(path)], check=True)

    def test_every_workload_exists_in_every_language(self):
        files = {p.name for p in (ROOT / 'bench/workloads').iterdir()} - {'arith.h'}
        names = {name.split('.')[0] for name in files}
        self.assertEqual(files, {f'{n}.{kind}' for n in names for kind in ('mend', 'c', 'rs', 'py')})

    def test_scorecard_matches_the_recorded_results(self):
        text = (ROOT / 'docs/SCORECARD.md').read_text(encoding='utf8')
        medians = {}
        for name in ('languages', 'particles'):
            medians.update(json.loads((ROOT / f'bench/results/2026-12-28-m2-{name}.json').read_text())['medians'])
        for metric, digits in (('cpu_ms', 1), ('peak_rss_kib', 0), ('binary_bytes', 0)):
            for workload, variants in medians.items():
                values = [variants[v][metric] for v in ('mend', 'c-checked', 'c', 'rust-checked', 'rust', 'python')]
                if metric == 'binary_bytes':
                    values = values[:-1]
                cells = ' | '.join(f'{value:,.{digits}f}' for value in values)
                if metric == 'cpu_ms' or workload == 'sieve':
                    with self.subTest(metric=metric, workload=workload):
                        self.assertIn(cells, text)

    def test_mistakes_end_as_recorded(self):
        """Mend and Python define what happens, so every system must agree with the recorded run."""
        sys.path.insert(0, str(ROOT / 'bench'))
        import mistakes
        recorded = json.loads((ROOT / 'bench/results/2026-12-28-m2-mistakes.json').read_text())['rows']
        with tempfile.TemporaryDirectory() as tmp:
            for row in recorded:
                if row['language'] in ('mend', 'python'):
                    with self.subTest(language=row['language'], mistake=row['mistake']):
                        found = mistakes.observe(row['language'], row['mistake'], Path(tmp), 'cc')
                        for key in ('outcome', 'status', 'kept_output', 'result'):
                            self.assertEqual(found[key], row[key])


class Usability(unittest.TestCase):
    """The tasks must start out broken and be solvable as the instructions say."""
    folder = ROOT / 'usability'
    solutions = {
        'fix-names': ('error[E0302]', '30\n', [('let total', 'let mut total'), ('duoble', 'double'), ('totl', 'total')]),
        'fix-types': ('error[E0100]', 'true\n', [('low < n < high', 'low < n && n < high'), ('true\n    }', 'true\n    }\n    return false'),
                                                ('between(1, 5)', 'between(1, 3, 5)')]),
        'stops': ('too many nested calls', '24\n', [('return n *', 'if n < 2 { return 1 } return n *')]),
        'finds': ('', '10\n', [('    print("limit reached")\n', '')]),
    }

    def run_text(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'task.mend'
            path.write_text(text, encoding='utf8')
            return subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'run', str(path)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def test_tasks_are_broken_and_solvable(self):
        self.assertEqual({p.stem for p in self.folder.glob('*.mend')}, set(self.solutions))
        for name, (problem, output, changes) in self.solutions.items():
            with self.subTest(name):
                text = (self.folder / f'{name}.mend').read_text(encoding='utf8')
                before = self.run_text(text)
                self.assertIn(problem, before.stderr)
                self.assertNotEqual(before.stdout, output)
                for old, new in changes:
                    self.assertEqual(text.count(old), 1, old)
                    text = text.replace(old, new)
                after = self.run_text(text)
                self.assertEqual((after.stdout, after.stderr), (output, ''))


if __name__ == '__main__':
    unittest.main()
