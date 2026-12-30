"""Anvil bootstrap driver: check, inspect, interpret, build and run Mend programs."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if not __package__:
    # Run as a script: import siblings through the package, not the script folder.
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from compiler import checker, effects, emit_c, interpreter, ir, lowering, parsing, syntax, testing
from compiler.source import Diagnostic, Source

ACTIONS = {
    'check': 'validate without running anything',
    'run': 'compile and run',
    'build': 'write a native executable to build/',
    'test': 'run the tests in the file and in those it imports by path',
    'effects': 'show what each function can do, and through which calls',
    'graph': 'print functions, calls, effects and contracts as JSON, even if a contract is broken',
    'interpret': 'run with the reference interpreter, no C compiler needed',
    'emit-ast': 'print the syntax tree as JSON',
    'emit-ir': 'print the typed intermediate representation',
    'emit-c': 'print the generated C11',
}


def unchecked(program):
    """Lower a checked program and verify the result. Its contracts can be broken."""
    module = lowering.lower(program)
    ir.validate(module)
    return program, module


def to_module(program):
    """Lower a checked program, verify the result and check the contracts."""
    program, module = unchecked(program)
    effects.enforce(program, module)
    return module


def compile_source(source):
    """Translate Mend source text to C11."""
    tree = parsing.parse(Source('source.mend', source.encode('utf8')))
    return emit_c.emit(ir.used(to_module(checker.check(tree))))


def check_options(args):
    for path in args.sources:
        if path.suffix != '.c':
            raise ValueError(f'--with takes a .c file, found {path}')
    for lib in args.libs:
        if not re.fullmatch('[A-Za-z0-9_][A-Za-z0-9_.+-]*', lib):
            raise ValueError(f'--lib takes a name such as m, found {lib}')
    if (args.sources or args.libs) and args.action not in ('run', 'build', 'test'):
        raise ValueError('--with and --lib are only for run, build and test')
    if args.keep_checks and args.action not in ('run', 'build', 'test', 'emit-c'):
        raise ValueError('--keep-checks is only for run, build, test and emit-c')
    if args.test_claims and args.action not in ('run', 'build', 'emit-c'):
        raise ValueError('--test-claims is only for run, build and emit-c')
    if args.public and (args.action != 'effects' or args.json):
        raise ValueError('--public is only for effects, without --json')
    if args.tests and args.action != 'emit-c':
        raise ValueError('--tests is only for emit-c')
    if args.tests and args.test_claims:
        raise ValueError('--tests and --test-claims do not work together')
    if args.seconds is not None and args.action != 'test':
        raise ValueError('--seconds is only for test')
    if (args.runs is not None or args.seed is not None) and args.action != 'test':
        raise ValueError('--runs and --seed are only for test')
    if args.arguments and args.action not in ('run', 'interpret'):
        raise ValueError('arguments after -- are only for run and interpret')


def native(module, args, tests=(), program=None):
    # Headers can be next to the program or to a C file that comes with it. No path can look like an option.
    folders = [word for path in [args.file, *args.sources] for word in ('-iquote', os.path.join('.', path.parent))]
    files, libs = [os.path.join('.', path) for path in args.sources], ['-l' + lib for lib in args.libs]
    if emit_c.needs_math(module) and 'm' not in args.libs:
        libs.append('-lm')
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / 'program'
        try:
            subprocess.run([args.cc, '-std=c11', '-O2', *folders, '-x', 'c', '-', *files, '-o', str(output), *libs],
                           input=emit_c.emit(module, args.test_claims, args.keep_checks, tests).encode(), check=True)
        except FileNotFoundError:
            raise ValueError(f'cannot find the C compiler {args.cc}. Install one (macOS: xcode-select --install, '
                             'Debian or Ubuntu: sudo apt install gcc) or choose one with --cc') from None
        except subprocess.CalledProcessError:
            if not module.externs:
                raise
            raise ValueError(f'{args.cc} did not accept the program. Compare its extern declarations with the headers, '
                             'and check --with and --lib') from None
        if tests:
            return 0 if testing.run(module, tests, str(output), args.seconds or testing.SECONDS, testing.RUNS if args.runs is None else args.runs,
                                    testing.SEED if args.seed is None else args.seed, program) else 1
        if args.action == 'run':
            status = subprocess.run([str(output), *args.arguments]).returncode
            return status if status >= 0 else 128 - status
        dest = Path('build') / args.file.stem
        dest.parent.mkdir(exist_ok=True)
        # Replace instead of overwriting: the old program may still be running.
        partial = dest.with_name(f'.{dest.name}.{os.getpid()}')
        shutil.copy(output, partial)
        os.replace(partial, dest)
        print(dest)
    return 0


class Console(interpreter.Streams):
    """The input and output of this process. Output that could not be written is not tried again."""
    def __init__(self):
        self.waiting = bytearray()

    def open(self, path, create):
        low = os.open(path, (os.O_WRONLY | os.O_CREAT | os.O_TRUNC if create else os.O_RDONLY) | os.O_NOCTTY, 0o666)
        if low > 2:
            return low
        import fcntl    # which Windows does not have
        try:
            return fcntl.fcntl(low, fcntl.F_DUPFD_CLOEXEC, 3)
        finally:
            os.close(low)

    def read(self, size):
        return os.read(0, size)

    def write(self, data):
        self.waiting += data
        if len(self.waiting) >= 1 << 16 or os.isatty(1):
            self.flush()

    def flush(self):
        data, self.waiting = memoryview(self.waiting), bytearray()
        while data:
            data = data[os.write(1, data):]


def execute(args):
    if args.file.suffix != '.mend':
        raise ValueError(f'{args.file}: expected a .mend file')
    check_options(args)
    tree = parsing.parse(Source.open(args.file, args.library))
    if args.action == 'emit-ast':
        print(json.dumps(syntax.to_json(tree)))
        return 0
    for_tests = args.tests or args.action == 'test'
    program = checker.check(tree, library=args.public or for_tests)
    if args.action == 'graph':
        print(json.dumps(effects.to_graph(*unchecked(program))))
        return 0
    module = to_module(program)
    if args.action == 'check':
        return 0
    if args.action == 'interpret':
        console = Console()
        try:
            return interpreter.run(program, console.write, arguments=[os.fsencode(word) for word in args.arguments], streams=console)
        finally:
            console.flush()
    if args.public:
        text = effects.public_text(program, module)
        if not text:
            raise ValueError(f'{args.file} has no public functions')
        print(text)
        return 0
    if args.action == 'effects':
        print(json.dumps(effects.to_json(module)) if args.json else effects.to_text(module))
        return 0
    if args.action == 'emit-ir':
        print(json.dumps(ir.to_json(module)) if args.json else ir.to_text(module))
        return 0
    tests = ir.tests(module) if for_tests else []
    if for_tests and not tests:
        raise ValueError(f'{args.file} has no tests')
    module = ir.used(module, tests or ['main'])
    if args.action == 'emit-c':
        print(emit_c.emit(module, args.test_claims, args.keep_checks, tests), end='')
        return 0
    return native(module, args, tests, program)


def positive(text):
    value = float(text)
    if not 0 < value < float('inf'):
        raise ValueError
    return value


def whole(text):
    value = int(text)
    if value < 0:
        raise ValueError
    return value


def main():
    parser = argparse.ArgumentParser(
        prog='anvil', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        usage='%(prog)s [options] action file [-- arguments of the program]',
        epilog='actions:\n' + '\n'.join(f'  {name:<10} {text}' for name, text in ACTIONS.items()))
    parser.add_argument('action', choices=ACTIONS, metavar='action')
    parser.add_argument('file', type=Path)
    parser.add_argument('--json', action='store_true',
                        help='machine-readable diagnostics, and JSON for effects and emit-ir')
    parser.add_argument('--cc', default=os.environ.get('CC', 'cc'),
                        help='C11 compiler executable, defaults to CC or cc')
    parser.add_argument('--with', type=Path, action='append', default=[], dest='sources', metavar='FILE.c',
                        help='compile this C file into the program. Can be repeated')
    parser.add_argument('--lib', action='append', default=[], dest='libs', metavar='NAME',
                        help='link this library, such as m. Can be repeated')
    parser.add_argument('--library', type=Path, default=Path(__file__).resolve().parent.parent / 'lib', metavar='FOLDER',
                        help='where imports without quotes are looked for first, defaults to lib next to the compiler')
    parser.add_argument('--test-claims', action='store_true',
                        help='stop if a C function writes output or allocates although it is assumed not to, and report what was tested')
    parser.add_argument('--keep-checks', action='store_true',
                        help='keep the checks that are proven unnecessary. The program must behave the same')
    parser.add_argument('--tests', action='store_true', help='for emit-c: the program that runs the tests instead of main')
    parser.add_argument('--seconds', type=positive, metavar='N', help=f'for test: how long each one can take, default {testing.SECONDS}')
    parser.add_argument('--runs', type=whole, metavar='N', help=f'for test: how often one with parameters runs, default {testing.RUNS}')
    parser.add_argument('--seed', type=whole, metavar='N', help=f'for test: chooses other values, default {testing.SEED}')
    parser.add_argument('--public', action='store_true',
                        help='for effects: one line for each public function of the file, which needs no main')
    words = sys.argv[1:]
    end = words.index('--') if '--' in words else len(words)
    args = parser.parse_args(words[:end])
    args.arguments = words[end + 1:]
    try:
        return execute(args)
    except Diagnostic as error:
        print(json.dumps(error.to_json()) if args.json else error.render(), file=sys.stderr)
        return 1
    except (interpreter.BadArgument, interpreter.Failed) as error:
        print(error, file=sys.stderr)
        return 1
    except interpreter.Trap as trap:
        print(trap, file=sys.stderr)
        return 101
    except (OSError, ValueError, subprocess.CalledProcessError, interpreter.LimitReached) as error:
        print(f'anvil: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
