"""The VS Code extension with the real server. tests/editor.js stands in for VS Code itself."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(shutil.which('node'), 'needs node')
class Extension(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def play(self, scenario, command=ROOT / 'mendlang'):
        done = subprocess.run(['node', str(ROOT / 'tests/editor.js'), scenario, str(command), str(self.folder)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        return json.loads(done.stdout)

    def test_errors_and_answers(self):
        found = self.play('work')
        uri = (self.folder / 'a.mend').as_uri()
        first = found['first']
        self.assertEqual((first['code'], first['source'], first['severity']), ('E0302', 'mend', 0))
        self.assertEqual(first['range'], {'start': {'line': 2, 'character': 4}, 'end': {'line': 2, 'character': 5}})
        note, = first['relatedInformation']
        self.assertEqual((note['location']['uri'], note['location']['range']['start']), (uri, {'line': 1, 'character': 8}))
        self.assertEqual(found['hover']['contents']['value'],
                         '```mend\nfn half(n: i64) -> i64\n```\n\nHalf of it.\n\nEffects: arithmetic')
        self.assertIsNone(found['nothing'])
        self.assertEqual(found['definition'], {'uri': uri, 'range': {'start': {'line': 1, 'character': 3}, 'end': {'line': 1, 'character': 7}}})
        self.assertEqual([where['range']['start'] for where in found['uses']], [{'line': 3, 'character': 18}])
        self.assertEqual([where['range']['start']['line'] for where in found['all']], [1, 3])
        # VS Code counts the kinds from 0, and the protocol from 1.
        self.assertEqual([(item['name'], item['kind']) for item in found['symbols']], [('half', 11), ('Point', 22), ('main', 11)])
        self.assertEqual([(item['name'], item['detail'], item['kind']) for item in found['symbols'][1]['children']], [('x', 'f64', 7)])
        offered = {item['label']: item for item in found['completion']}
        self.assertEqual(offered['half'], {'label': 'half', 'kind': 2, 'detail': 'fn half(n: i64) -> i64', 'documentation': {'value': 'Half of it.'}})
        self.assertEqual((offered['Point']['kind'], found['triggers']), (21, ['.']))
        self.assertEqual(found['others'], 0)

    def test_files_that_change_outside_the_editor(self):
        self.play('disk')

    def test_a_missing_command_is_said_once(self):
        found = self.play('missing', self.folder / 'none')
        message, opened = found['messages']
        self.assertIn(str(self.folder / 'none'), message)
        self.assertIn('mend.command', message)
        self.assertEqual(opened, 'workbench.action.openSettings mend.command')
        self.assertIsNone(found['hover'])

    def test_a_server_that_ends_can_be_started_again(self):
        fragile = self.folder / 'fragile'
        # Passes everything on to the real server until a message has the word stop for the first time.
        fragile.write_text(f'''#!/usr/bin/env python3
import os, subprocess, sys
mark = __file__ + '.stopped'
server = subprocess.Popen([{str(ROOT / "mendlang")!r}, "serve"], stdin=subprocess.PIPE)
while True:
    data = os.read(0, 65536)
    if not data or b"stop" in data and not os.path.exists(mark):
        open(mark, "w").close()
        server.kill()
        server.wait()
        sys.exit(3 if data else 0)
    server.stdin.write(data)
    server.stdin.flush()
''')
        os.chmod(fragile, 0o755)
        found = self.play('ended', fragile)
        self.assertEqual(len(found['messages']), 1)
        self.assertEqual(found['left'], 0)

    def test_a_project_cannot_choose_the_command(self):
        # Otherwise opening a folder from somebody else could start any program.
        manifest = json.loads((ROOT / 'editors/vscode/package.json').read_text())
        self.assertEqual(manifest['contributes']['configuration']['properties']['mend.command']['scope'], 'machine')
        self.assertTrue((ROOT / 'editors/vscode' / manifest['main']).is_file())


if __name__ == '__main__':
    unittest.main()
