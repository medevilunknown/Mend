"""Run the tests of a program, each in a process of its own, and report what they did."""
from __future__ import annotations

import itertools
import os
import struct
import subprocess
import threading
import time

from . import choosing, emit_c
from .modules import plain

# How long a test can take, in seconds.
SECONDS = 10
# Of what a test wrote, at most so many bytes and lines from the end are shown.
MOST_BYTES, MOST_LINES = 1 << 16, 20
# How often a test with parameters runs, and where its values come from.
RUNS, SEED = 1000, 1
# Values for several runs are written together, up to so many bytes.
BATCH = 1 << 22
# The longest call that is shown, in characters.
MOST_WRITTEN = 2000
LATE = 'not finished after'


def run(module, names, program, seconds=SECONDS, runs=RUNS, seed=SEED, tree=None):
    """Report every test on standard output. Whether all passed.

    program is the path of the executable for these tests, which takes the number of one. tree is the checked program, for
    the names in its files.
    """
    functions = {f.name: f for f in module.functions}
    files = [module.source.file(functions[name].span.start).name for name in names]
    wide, long, passed = max(map(len, files)), max(len(plain(name)) for name in names), 0
    # macOS scans a new program when it first starts, which can take seconds. Without a number it runs nothing.
    subprocess.run([program], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for number, (file, name) in enumerate(zip(files, names)):
        if functions[name].params:
            search = Search(module, functions[name], [program, str(number)], seconds, seed, tree)
            problem, output, more = search.run(runs)
        else:
            (problem, output), more = one([program, str(number)], seconds), []
        passed += problem is None
        note = '  ' + more.pop() if problem is None and more else ''
        print(f'{file:<{wide}}  {plain(name):<{long}}  {"passed" if problem is None else "failed"}{note}')
        for line in [] if problem is None else shortened(output) + [problem] * bool(problem) + more:
            print(f'    {line}'.rstrip())
    failed = len(names) - passed
    print(f'\n{passed} passed' + f', {failed} failed' * bool(failed), flush=True)
    return not failed


class Search:
    """Runs a test with chosen values, and looks for the smallest ones with which it fails."""
    def __init__(self, module, function, command, seconds, seed, tree):
        self.module, self.function, self.command, self.seconds, self.seed = module, function, command, seconds, seed
        # What the file of the test takes from others, and all names in it.
        source = module.source
        here = source.number(function.span.start)
        inside = lambda item: source.number(item.span.start) == here  # noqa: E731
        self.imports = [item for item in tree.imports if inside(item)] if tree else []
        declared = tree.externs + tree.structs + tree.enums + tree.functions if tree else module.functions
        self.names = {plain(item.name) for item in declared if inside(item)}
        self.names |= {name.alias or name.name for item in self.imports for name in item.names}
        self.types = [slot.ty for slot in function.slots[:function.params]]
        self.structs = {s.name: [(field.name, field.ty) for field in s.fields] for s in module.structs}
        self.fields = {name: [ty for _, ty in fields] for name, fields in self.structs.items()}
        self.path = command[0] + '.cases'

    def run(self, runs):
        """What went wrong, or None, what the test wrote, and more lines for the report."""
        end, done = time.monotonic() + self.seconds, 0
        while done < runs:
            batch = self.batch(map(self.chosen, range(done, runs)))
            problem, output, started = self.several(batch, max(end - time.monotonic(), 0.1))
            if problem is None:
                done += len(batch)
                if done < runs and time.monotonic() > end:
                    break
                continue
            case = batch[max(started - 1, 0)]
            alone, wrote, _ = self.several([case], self.seconds)
            if alone is not None:
                return self.failed(case, alone, wrote)
            if not problem.startswith(LATE):
                return problem, output, ['', f'It failed in run {done + started} from seed {self.seed}, and passed when that run was repeated alone.']
            # Every run was fast enough, but all of them were not.
            done += started
            break
        some = f'{done} run{"s" * (done != 1)}'
        return None, b'', [some if done >= runs else f'{some}, stopped after {self.seconds:g} second{"s" * (self.seconds != 1)}']

    def chosen(self, number):
        dice = choosing.Dice(self.seed, plain(self.function.name), number)
        return [choosing.value(ty, self.fields, dice) for ty in self.types]

    def packed(self, case):
        return b''.join(choosing.packed(ty, part, self.fields) for ty, part in zip(self.types, case))

    def batch(self, cases):
        """The next cases, as many as are written together."""
        found, size = [], 0
        for case in itertools.islice(cases, RUNS):
            found.append(case)
            size += len(self.packed(case))
            if size > BATCH:
                break
        return found

    def several(self, cases, seconds):
        """Run the test with one case after the other, until one fails. Also gives how many were started."""
        with open(self.path, 'wb') as file:
            file.write(struct.pack('=QQ', 0, len(cases)))
            file.writelines(map(self.packed, cases))
        problem, output = one([*self.command, self.path], seconds)
        with open(self.path, 'rb') as file:
            started, = struct.unpack('=Q', file.read(8))
        os.remove(self.path)
        return problem, output, started

    def failed(self, case, problem, output):
        """Look for a smaller case. One that did not finish stays as it is, because every try would take as long."""
        late, end = problem.startswith(LATE), time.monotonic() + self.seconds
        cases = iter(()) if late else self.smaller(case)
        while time.monotonic() < end:
            batch = self.batch(cases)
            if not batch:
                break
            found, _, started = self.several(batch, max(end - time.monotonic(), 0.1))
            if found is None:
                continue
            if found.startswith(LATE):
                break
            again, wrote, _ = self.several(batch[started - 1:started], self.seconds)
            if again is None:
                break
            case, problem, output = batch[started - 1], again, wrote
            cases = self.smaller(case)
        return problem, output, self.pasted(case, 'the case' if late else 'the smallest case found')

    def smaller(self, case):
        return choosing.smaller_parts(self.types, case, self.fields)

    def pasted(self, case, what):
        """The case as a test, to put into the file."""
        name, hidden = plain(self.function.name), []
        call = ', '.join(choosing.written(ty, part, self.structs, lambda item: self.local(item, hidden)) for ty, part in zip(self.types, case))
        if len(call) > MOST_WRITTEN:
            return ['', f'{what} is too long to write down. The same values come again with --seed {self.seed}']
        number = 0
        while f'{name}_again{number or ""}' in self.names:
            number += 1
        return ['', f'{what}, from seed {self.seed}:', '', '@test', f'fn {name}_again{number or ""}() {{', f'    {name}({call})', '}',
                *(line for item in dict.fromkeys(hidden) for line in ('', f'It needs an import of {item}'))]

    def local(self, unique, hidden):
        """The name of a structure in the file of the test. hidden gets those that the file does not import."""
        source = self.module.source
        name, _, number = unique.partition('@')
        here, there = source.number(self.function.span.start), int(number or 0)
        if here != there:
            for item in self.imports:
                if item.path == source.files[there].name:
                    for taken in item.names:
                        if taken.name == name:
                            return taken.alias or name
            hidden.append(f'{name} from {source.files[there].name}')
        return name


def one(command, seconds):
    """What went wrong, or None, and what the test wrote. Nothing to add is an empty text: the test said it itself."""
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    late = threading.Event()

    def stop():
        late.set()
        process.kill()

    timer, output = threading.Timer(seconds, stop), b''
    timer.start()
    try:
        # Only the end is kept, because a test can write without end.
        while True:
            data = process.stdout.read1(MOST_BYTES)
            if not data:
                break
            output = (output + data)[-MOST_BYTES:]
        status = process.wait()
    finally:
        timer.cancel()
        process.kill()
        process.wait()
        process.stdout.close()
    if status == emit_c.PASSED:
        return None, output
    if late.is_set():
        return f'{LATE} {seconds:g} second{"s" * (seconds != 1)}', output
    if status < 0:
        return f'ended by signal {-status}', output
    # Traps, stop and a failure to read or write have a message of their own.
    last = output.rstrip(b'\n').rsplit(b'\n', 1)[-1]
    return '' if status == 101 or status == 1 and last.startswith(b'cannot ') else f'ended with status {status}', output


def shortened(output):
    lines = output.decode('utf8', 'replace').splitlines()
    return ['...', *lines[-MOST_LINES:]] if len(lines) > MOST_LINES else lines
