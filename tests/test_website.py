"""The generated site is current, its links work and its Mend programs do what it says."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOG = ROOT / 'blog'
EXAMPLE = re.compile(r'```mend\n(.*?)```(?:\n\n```output\n(.*?)```)?', re.S)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.h1, self.unlabelled = [], set(), 0, []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.links += [attrs[k] for k in ('href', 'src', 'srcset') if attrs.get(k)]
        self.ids.add(attrs.get('id'))
        self.h1 += tag == 'h1'
        if tag == 'img' and 'alt' not in attrs:
            self.unlabelled.append(attrs)


def target(page, link):
    """The file Vercel would serve for a local link."""
    path = BLOG / link.lstrip('/') if link.startswith('/') else page.parent / link
    return path / 'index.html' if link.endswith('/') else path


class Website(unittest.TestCase):
    def test_generated_pages_are_current(self):
        done = subprocess.run([sys.executable, str(ROOT / 'site/build.py'), '--check'], stdout=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stdout.decode() + 'Run python3 site/build.py')

    def test_local_links_and_anchors_exist(self):
        pages = {p.resolve(): Page(p.read_text(encoding='utf8')) for p in BLOG.rglob('*.html')}
        self.assertGreater(len(pages), 15)
        for path, page in pages.items():
            for link in page.links:
                if re.match(r'(https?:|mailto:|data:)', link):
                    continue
                name, _, anchor = link.partition('#')
                found = target(path, name).resolve() if name else path
                with self.subTest(page=path.relative_to(BLOG.resolve()).as_posix(), link=link):
                    self.assertTrue(found.is_file())
                    # The playground uses its fragment to choose a view.
                    if anchor and 'playground' not in name:
                        self.assertIn(anchor, pages[found].ids)

    def test_repository_links_point_at_real_files(self):
        for path in BLOG.rglob('*.html'):
            for link in Page(path.read_text(encoding='utf8')).links:
                match = re.match(r'https://github.com/medevilunknown/Mend/(?:blob|tree)/main/([^#?]*)', link)
                if match:
                    self.assertTrue((ROOT / match[1]).exists(), f'{path.name}: {link}')

    def test_generated_pages_have_one_heading_and_image_text(self):
        for path in BLOG.rglob('*.html'):
            text = path.read_text(encoding='utf8')
            if '/assets/site.css' in text:
                page = Page(text)
                self.assertEqual((page.h1, page.unlabelled), (1, []), path)

    def test_contracts_are_coloured(self):
        spec = importlib.util.spec_from_file_location('build', ROOT / 'site/build.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.highlight('@deny(io)\nfn'), '<i class="key">@deny</i>(io)\n<i class="key">fn</i>')

    def test_calls_to_c_are_coloured(self):
        spec = importlib.util.spec_from_file_location('build', ROOT / 'site/build.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.highlight('extern "a.h" fn f()'),
                         '<i class="key">extern</i> <i class="text">"a.h"</i> <i class="key">fn</i> f()')
        self.assertEqual(build.highlight('extern(3)'), 'extern(<i class="num">3</i>)')

    def test_array_types_are_coloured(self):
        spec = importlib.util.spec_from_file_location('build', ROOT / 'site/build.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.highlight('[8 of i64]'), '[<i class="num">8</i> <i class="key">of</i> <i class="type">i64</i>]')
        self.assertEqual(build.highlight('of = 1'), 'of = <i class="num">1</i>')
        self.assertEqual(build.highlight('new [n of 0]'), '<i class="key">new</i> [n <i class="key">of</i> <i class="num">0</i>]')

    def test_mend_examples_run_as_shown(self):
        checked = 0
        for path in sorted((ROOT / 'site').rglob('*.md')):
            for source, expected in EXAMPLE.findall(path.read_text(encoding='utf8')):
                with self.subTest(path.name, source=source), tempfile.TemporaryDirectory() as tmp:
                    program = Path(tmp) / 'example.mend'
                    program.write_text(source, encoding='utf8')
                    done = subprocess.run([sys.executable, str(ROOT / 'compiler/anvil.py'), 'interpret', str(program)],
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    self.assertIn(done.returncode, (0, 101), done.stdout.decode())
                    if expected:
                        self.assertEqual(done.stdout.decode(), expected)
                    checked += 1
        self.assertGreater(checked, 8)

    def playground(self):
        spec = importlib.util.spec_from_file_location('playground', ROOT / 'site/playground.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.execute

    def test_playground_shows_every_example_in_every_view(self):
        execute = self.playground()
        data = json.loads((BLOG / 'assets/anvil.json').read_text(encoding='utf8'))
        self.assertIn('broken-promise', data['examples'])
        for name, text in data['examples'].items():
            for view in ('output', 'map', 'effects', 'tree', 'ir', 'c'):
                with self.subTest(example=name, view=view):
                    shown, failed, note, graph = execute(text, view)
                    broken = name == 'broken-promise' and view != 'tree'
                    self.assertEqual(failed, broken, note)
                    self.assertEqual(bool(graph), view == 'map')
                    self.assertTrue(shown or graph)

    def test_playground_says_what_it_cannot_do_with_c(self):
        execute = self.playground()
        text = ('@assume(no io)\nextern "stdlib.h" fn labs(n: i64) -> i64\n@deny(io)\nfn size(n: i64) -> i64 { return labs(n) }\n'
                'fn main() { print("before") print(size(-3)) }\n')
        shown, failed, note, _ = execute(text, 'output')
        self.assertEqual((shown, failed), ('before\n', True))
        self.assertEqual(note, 'labs is a C function, which the playground cannot call. Use anvil run')
        self.assertEqual(execute(text, 'map')[1:3], (False, 'Every promise holds, if what is assumed about C is true'))
        self.assertIn('labs: no io', execute(text, 'effects')[0])
        _, failed, note, graph = execute(text.split('\n', 1)[1], 'map')
        self.assertEqual((failed, note), (True, '1 promise depends on what a C function does, which nobody has said'))
        # The map writes "Can" in front of the name of an effect.
        self.assertEqual({e['effect'] for f in json.loads(graph)['functions'] for e in f['effects']}, {'io', 'call C'})
        self.assertIn('size denies io, but labs has no @assume(no io)', execute(text.split('\n', 1)[1], 'output')[0])

    def test_playground_has_no_arguments_and_an_empty_input(self):
        execute = self.playground()
        text = ('import errors, input, read, stop, write from system\nfn main(arguments: [str]) {\n    print(arguments.len)\n'
                '    let mut file = input()\n    let mut bytes = [4 of u8(7)]\n    print(read(mut file, mut bytes, 0))\n'
                '    let mut to = errors()\n    write(mut to, "wrong\\n".bytes, 0, 6)\n    print(bytes[0])\n    stop(u8(3))\n}\n')
        self.assertEqual(execute(text, 'output'), ('0\n0\nwrong\n7\n', True, 'Stopped with status 3', None))
        self.assertEqual(execute(text.replace('u8(3)', 'u8(0)'), 'output')[1:3], (False, 'Finished with status 0'))

    def test_playground_has_no_files(self):
        execute = self.playground()
        text = ('import create, is_open, open, problem from system\nfn main() {\n    print(problem(open("a".bytes)))\n'
                '    print(problem(create("a".bytes)))\n    print(is_open(open("/".bytes)))\n}\n')
        self.assertEqual(execute(text, 'output')[:2], ('not allowed\nnot allowed\nfalse\n', False))
        self.assertFalse(Path('a').exists())

    def test_playground_says_that_it_has_one_file(self):
        execute = self.playground()
        note = 'The playground has only one file, so it can import only the library. Use anvil run'
        for view in ('output', 'map', 'c'):
            shown, failed, said, _ = execute('import half from "lib/half.mend"\nfn main() { print(half(9)) }', view)
            self.assertEqual((failed, said), (True, note))
            self.assertIn('playground.mend:1:18: error[E0500]', shown)
        # A path that is wrong everywhere is an ordinary error.
        self.assertEqual(execute('import half from "../half.mend" fn main() { }', 'output')[2], 'Rejected by the compiler')

    def test_playground_has_the_library(self):
        execute = self.playground()
        data = json.loads((BLOG / 'assets/anvil.json').read_text(encoding='utf8'))
        self.assertEqual(data['library'], {p.name: p.read_text(encoding='utf8') for p in (ROOT / 'lib').glob('*.mend')})
        text = 'import sum from numbers\n@deny(arithmetic)\nfn total(a: [f64]) -> f64 { return sum(a) }\nfn main() { print(total([1.5, 2.0])) print(sum([7.0 / 2.0])) }\n'
        shown, failed, note, _ = execute(text.replace('@deny(arithmetic)', '@deny(alloc)'), 'output')
        self.assertEqual((shown, failed), ('3.5\n3.5\n', False), note)
        self.assertNotIn('softmax', execute(text.replace('@deny(arithmetic)', ''), 'c')[0])
        # The map leaves out what the program does not reach, and points to the import for the rest.
        graph = json.loads(execute(text, 'map')[3])
        self.assertEqual([f['name'] for f in graph['functions']], ['total', 'main', 'size of numbers', 'sum of numbers'])
        self.assertEqual([call['callee'] for call in graph['functions'][0]['calls']], ['sum of numbers'])
        self.assertEqual([(f['line'], f['column']) for f in graph['functions']], [(3, 4), (4, 4), (1, 1), (1, 1)])
        self.assertNotIn('@1', json.dumps(graph))
        self.assertEqual(execute('import a from gone fn main() { }', 'output')[2], 'Rejected by the compiler')

    def test_playground_rejects_a_broken_promise_until_it_is_fixed(self):
        execute = self.playground()
        text = (ROOT / 'site/examples/broken-promise.mend').read_text(encoding='utf8')
        shown, failed, note, _ = execute(text, 'output')
        self.assertTrue(failed)
        self.assertIn('total denies io but can reach it', shown)
        graph = json.loads(execute(text, 'map')[3])
        self.assertEqual([f['name'] for f in graph['functions'] if any(not d['kept'] for d in f['denies'])], ['total'])
        fixed = text.replace('    print("a large order")\n', '')
        self.assertEqual(execute(fixed, 'output'), ('355\n', False, 'Finished with status 0', None))
        self.assertEqual(execute(fixed, 'map')[1:3], (False, 'Every promise holds'))

    def test_installation_guide_works_as_written(self):
        text = (ROOT / 'site/pages/install.md').read_text(encoding='utf8')
        commands = [line for block in re.findall(r'```sh\n(.*?)```', text, re.S) for line in block.splitlines()
                    if re.match(r'python3 |\./|build/', line)]
        self.assertGreater(len(commands), 4)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'Mend'
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns('.git', 'build', '__pycache__', 'blog'))
            (copy / 'first.mend').write_text(EXAMPLE.search(text)[1], encoding='utf8')
            for command in commands:
                done = subprocess.run(command.replace('python3', f'"{sys.executable}"', 1), shell=True, cwd=str(copy),
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(done.returncode, 0, command + '\n' + done.stdout.decode())


if __name__ == '__main__':
    unittest.main()
