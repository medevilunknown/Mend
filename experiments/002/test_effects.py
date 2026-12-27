"""Run from this directory: python3 -m unittest -v"""
import shutil
import tempfile
import unittest
from pathlib import Path

import effects

HERE = Path(__file__).resolve().parent


def graph(**functions):
    """Build a call graph from lists of callee names. Order gives line numbers."""
    return {name: [effects.Call(callee, 'x.c', n + 1) for n, callee in enumerate(callees)]
            for name, callees in functions.items()}


class Propagation(unittest.TestCase):
    def verdict(self, calls, root='f', trusted=()):
        return effects.check(root, calls, {**effects.MODELS, **{name: False for name in trusted}})

    def test_no_calls_is_verified(self):
        self.assertEqual(self.verdict(graph(f=[])).status, 'VERIFIED')

    def test_direct_allocation(self):
        found = self.verdict(graph(f=['malloc']))
        self.assertEqual((found.status, [c.callee for c in found.chain]), ('VIOLATED', ['malloc']))

    def test_nested_allocation_names_every_link(self):
        found = self.verdict(graph(f=['g'], g=['h'], h=['calloc']))
        self.assertEqual([c.callee for c in found.chain], ['g', 'h', 'calloc'])

    def test_shortest_chain_is_reported(self):
        found = self.verdict(graph(f=['g', 'h'], g=['h'], h=['malloc']))
        self.assertEqual([c.callee for c in found.chain], ['h', 'malloc'])

    def test_recursion_terminates(self):
        self.assertEqual(self.verdict(graph(f=['g'], g=['f', 'g'])).status, 'VERIFIED')
        self.assertEqual(self.verdict(graph(f=['g'], g=['f', 'malloc'])).status, 'VIOLATED')

    def test_unknown_external_and_indirect_calls(self):
        self.assertEqual(self.verdict(graph(f=['vendor'])).status, 'UNKNOWN')
        self.assertEqual(self.verdict(graph(f=['g'], g=[None])).status, 'UNKNOWN')

    def test_known_violation_outranks_unknown(self):
        found = self.verdict(graph(f=['vendor', 'g'], g=['malloc']))
        self.assertEqual(found.status, 'VIOLATED')

    def test_result_that_rests_on_a_model_is_trusted(self):
        self.assertEqual(self.verdict(graph(f=['memcpy'])).status, 'TRUSTED')
        self.assertEqual(self.verdict(graph(f=['vendor']), trusted=['vendor']).status, 'TRUSTED')

    def test_defined_function_wins_over_a_model(self):
        self.assertEqual(self.verdict(graph(f=['malloc'], malloc=[])).status, 'VERIFIED')

    def test_missing_root_is_an_error(self):
        with self.assertRaises(KeyError):
            self.verdict(graph(f=[]), root='nope')


@unittest.skipUnless(shutil.which('clang'), 'clang is not installed')
class RealC(unittest.TestCase):
    def analyze(self, *sources, optimize='-O0'):
        return {name: effects.check(name, effects.call_graph([HERE / s for s in sources], optimize))
                for name in effects.CONTRACTS}

    def test_expected_verdicts(self):
        found = self.analyze('update.c')
        self.assertEqual({n: v.status for n, v in found.items()}, {
            'update_in_place': 'VERIFIED', 'update_recursive': 'VERIFIED', 'update_direct': 'VIOLATED',
            'update_smooth': 'VIOLATED', 'update_wind': 'UNKNOWN', 'update_clamp': 'UNKNOWN',
            'update_callback': 'UNKNOWN', 'update_dead_buffer': 'VIOLATED'})
        source = (HERE / 'update.c').read_text().splitlines()
        chain = found['update_smooth'].chain
        self.assertEqual([c.callee for c in chain], ['smooth', 'scratch', 'malloc'])
        for call in chain:
            self.assertIn(call.callee + '(', source[call.line - 1])

    def test_dependency_source_resolves_unknowns(self):
        found = self.analyze('update.c', 'vendor.c')
        self.assertEqual(found['update_wind'].status, 'VIOLATED')
        self.assertEqual(found['update_wind'].chain[-1].file, 'vendor.c')
        self.assertEqual(found['update_clamp'].status, 'VERIFIED')
        self.assertEqual(found['update_callback'].status, 'UNKNOWN')

    def test_measurement_never_contradicts_the_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            for optimize in ('-O0', '-O2'):
                measured = effects.measure(Path(tmp), optimize)
                found = self.analyze('update.c', optimize=optimize)
                for name, count in measured.items():
                    status = found[name.split(':')[0]].status
                    if status in ('VERIFIED', 'TRUSTED'):
                        self.assertEqual(count, 0, (name, optimize))
                    if status == 'VIOLATED':
                        self.assertGreater(count, 0, (name, optimize))


if __name__ == '__main__':
    unittest.main()
