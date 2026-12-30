"""Keep published workload labels, sampling and safety examples tied to evidence."""
import csv
import json
import math
import re
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = (ROOT / 'docs/SCORECARD.md').read_text(encoding='utf8')
PROGRAMS = ['primes', 'collatz', 'fib', 'sieve', 'particles']


class Evidence(unittest.TestCase):
    def test_cpu_tables_from_raw_runs(self):
        tables = CARD.split('## Speed\n')[1].split('## Memory and size')[0]
        self.assertIn('| Program | Mend | C, checked | C | Rust, checked | Rust | Python |', tables)
        self.assertIn('| gcc 15.2 | Mend | C, checked | C |', tables)
        self.assertIn('Ten runs each, three for Python.', tables)
        self.assertEqual(tables.count('| gcc 15.2 |'), 1)
        for gcc in (False, True):
            variants = ['mend', 'c-checked', 'c']
            if not gcc:
                variants.extend(['rust-checked', 'rust', 'python'])
            expected = {v: 3 if v == 'python' else 10 for v in variants}
            for suffix, programs in [('gcc' if gcc else 'languages', PROGRAMS[:4]),
                                     ('particles-gcc' if gcc else 'particles', PROGRAMS[4:])]:
                path = ROOT / 'bench/results' / ('2026-12-28-m2-' + suffix)
                meta = json.loads(path.with_suffix('.json').read_text())
                self.assertEqual(meta['runs_by_variant'], expected)
                samples = {}
                with path.with_suffix('.csv').open(newline='') as f:
                    for r in csv.DictReader(f):
                        key = r['workload'], r['variant'], int(r['run'])
                        self.assertNotIn(key, samples)
                        samples[key] = float(r['cpu_ms'])
                        self.assertTrue(math.isfinite(samples[key]) and samples[key] > 0)
                self.assertEqual(set(samples), {(p,v,i) for p in programs for v in variants
                                                for i in range(1, expected[v]+1)})
                for p in programs:
                    values = []
                    for v in variants:
                        med = statistics.median(samples[p,v,i] for i in range(1, expected[v]+1))
                        self.assertAlmostEqual(med, meta['medians'][p][v]['cpu_ms'])
                        values.append(f'{med:,.1f}')
                    label = p if gcc else f'[{p}](../bench/workloads/{p}.mend)'
                    row = '| ' + ' | '.join([label] + values) + ' |'
                    self.assertEqual(tables.split('| gcc 15.2 |')[int(gcc)].splitlines().count(row), 1, row)

    def test_sieve_memory_and_size_from_raw_runs(self):
        path = ROOT / 'bench/results/2026-12-28-m2-languages'
        meta = json.loads(path.with_suffix('.json').read_text())
        with path.with_suffix('.csv').open(newline='') as f:
            rows = [r for r in csv.DictReader(f) if r['workload'] == 'sieve']
        table = CARD.split('## Memory and size')[1].split('## Four mistakes')[0]
        self.assertIn('| | Mend | C, checked | C | Rust, checked | Rust | Python |', table)
        for field, label in [('peak_rss_kib', 'Peak memory of the sieve, KiB'),
                             ('binary_bytes', 'Executable of the sieve, bytes')]:
            cells = [label]
            for variant in ('mend', 'c-checked', 'c', 'rust-checked', 'rust', 'python'):
                raw = [r[field] for r in rows if r['variant'] == variant]
                self.assertEqual(len(raw), meta['runs_by_variant'][variant])
                recorded = meta['medians']['sieve'][variant][field]
                if variant == 'python' and field == 'binary_bytes':
                    self.assertEqual(set(raw), {''})
                    self.assertIsNone(recorded)
                    cells.append('')
                else:
                    values = [int(value) for value in raw]
                    self.assertGreater(min(values), 0)
                    self.assertEqual(statistics.median(values), recorded)
                    cells.append(f'{recorded:,.0f}')
            line = ('| ' + ' | '.join(cells)).rstrip() + ' |'
            self.assertEqual(table.splitlines().count(line), 1, line)

    def test_safety_example_and_control(self):
        self.assertRegex(CARD, r'(?m)^\| Memory safe \| Experimental.*E0313')
        source = re.search(r'```mend-part\n(.*?)```', CARD.split('## Safety evidence')[1], re.S)[1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'move.mend'
            def check(program):
                path.write_text(program)
                return subprocess.run([sys.executable, str(ROOT/'compiler/anvil.py'), 'check', str(path)],
                                      capture_output=True, text=True)
            bad = check(source)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('error[E0313]', bad.stderr)
            good = check(source.replace('    print(a[0])\n', ''))
            self.assertEqual(good.returncode, 0, good.stderr)

    def test_equal_warmup_and_explicit_omissions(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        import io
        from bench import mendbench as bench
        calls = []
        def measure(command, expected):
            calls.append(command)
            return (1, 1, 1, 1, 1)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'result'
            args = ['bench', '--only', 'primes', '--runs', '2', '--python-runs', '1',
                    '--without', 'c', 'c-checked', '--out', str(base)]
            with patch.object(sys, 'argv', args), patch.object(bench.shutil, 'which', return_value=None), \
                    patch.object(bench, 'build', side_effect=lambda w,v,*args: v), \
                    patch.object(bench, 'first_line', return_value='fixture'), \
                    patch.object(bench, 'run', side_effect=measure), redirect_stdout(io.StringIO()):
                bench.main()
            record = json.loads(base.with_suffix('.json').read_text())
            self.assertEqual(record['excluded'], ['c', 'c-checked'])
            self.assertEqual(set(record['unavailable_variants']), {'rust', 'rust-checked'})
            self.assertEqual(calls.count('mend'), 3)
            self.assertEqual(calls.count('python'), 2)
            self.assertEqual(record['warm_up_runs'], 1)
            self.assertEqual(len(base.with_suffix('.csv').read_text().splitlines()), 4)
