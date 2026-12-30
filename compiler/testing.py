"""Run the tests of a program, each in a process of its own, and report what they did."""
from __future__ import annotations

import subprocess
import threading

from . import emit_c
from .modules import plain

# How long a test can take, in seconds.
SECONDS = 10
# Of what a test wrote, at most so many bytes and lines from the end are shown.
MOST_BYTES, MOST_LINES = 1 << 16, 20


def run(module, names, program, seconds=SECONDS):
    """Report every test on standard output. Whether all passed.

    program is the path of the executable for these tests, which takes the number of one.
    """
    spans = {f.name: f.span for f in module.functions}
    files = [module.source.file(spans[name].start).name for name in names]
    wide, long, passed = max(map(len, files)), max(len(plain(name)) for name in names), 0
    # macOS scans a new program when it first starts, which can take seconds. Without a number it runs nothing.
    subprocess.run([program], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for number, (file, name) in enumerate(zip(files, names)):
        problem, output = one([program, str(number)], seconds)
        passed += problem is None
        print(f'{file:<{wide}}  {plain(name):<{long}}  {"passed" if problem is None else "failed"}')
        for line in [] if problem is None else shortened(output) + [problem] * bool(problem):
            print(f'    {line}'.rstrip())
    failed = len(names) - passed
    print(f'\n{passed} passed' + f', {failed} failed' * bool(failed), flush=True)
    return not failed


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
        return f'not finished after {seconds:g} second{"s" * (seconds != 1)}', output
    if status < 0:
        return f'ended by signal {-status}', output
    # Traps, stop and a failure to read or write have a message of their own.
    last = output.rstrip(b'\n').rsplit(b'\n', 1)[-1]
    return '' if status == 101 or status == 1 and last.startswith(b'cannot ') else f'ended with status {status}', output


def shortened(output):
    lines = output.decode('utf8', 'replace').splitlines()
    return ['...', *lines[-MOST_LINES:]] if len(lines) > MOST_LINES else lines
