"""Runs in the browser next to the pinned compiler and the library. tests/test_website.py runs it here."""
import json
import re
from pathlib import Path

from compiler import anvil, checker, effects, emit_c, interpreter, ir, parsing, syntax
from compiler.source import Diagnostic, Source

# WebAssembly has a small stack. Deeper calls would crash Python itself.
MAX_CALLS = 150
LIBRARY = Path(anvil.__file__).resolve().parent.parent / 'lib'


class Streams(interpreter.Streams):
    """Standard input is empty, and errors appear among the output."""
    def __init__(self, out):
        self.error = out.extend


def read(folder, name):
    """Files of the library. There are no others here."""
    path = Path(folder) / name
    return path.read_bytes() if folder == LIBRARY and path.is_file() else None


def for_the_map(graph, source, imports):
    """Leave out library functions that the program does not reach, and show the others where they are imported."""
    if not imports:
        return graph
    functions = {f['name']: f for f in graph['functions']}
    reached = [name for name in functions if '@' not in name]
    for name in reached:
        reached += [call['callee'] for call in functions[name]['calls'] if call['callee'] not in reached]
    graph['functions'] = [f for name, f in functions.items() if name in reached]
    place = source.place(imports[0].span)

    def shown(item):
        if isinstance(item, str):
            return re.sub(r'(\w+)@(\d+)', lambda found: f'{found[1]} of {source.files[int(found[2])].name}', item)
        if isinstance(item, list):
            return [shown(part) for part in item]
        if not isinstance(item, dict):
            return item
        here = place if 'file' in item and 'line' in item else {}
        return {key: here.get(key, shown(value)) for key, value in item.items() if not here or key != 'file'}
    return shown(graph)


def execute(text, view):
    """Returns text to show, whether something is wrong, a note, and for the map the graph as JSON."""
    out = bytearray()

    def shown():
        return out.decode('utf8', 'replace')

    try:
        tree = parsing.parse(Source('playground.mend', text.encode('utf8'), read, LIBRARY))
        if view == 'tree':
            return json.dumps(syntax.to_json(tree), indent=1, ensure_ascii=False), False, 'Parsed', None
        program = checker.check(tree)
        if view == 'map':
            graph = effects.to_graph(*anvil.unchecked(program))
            broken = len(graph['errors'])
            open_ended = sum(error['code'] == 'E0401' for error in graph['errors'])
            note = f'{broken} broken promise{"s" * (broken != 1)}' if broken else 'Every promise holds'
            if broken and broken == open_ended:
                note = f'{broken} promise{"s depend" if broken != 1 else " depends"} on what a C function does, which nobody has said'
            for effect in (e for f in graph['functions'] for e in f['effects'] if e['effect'] == effects.UNKNOWN):
                effect['effect'] = 'call C'
            if any(d['result'] == 'trusted' for f in graph['functions'] for d in f['denies']) and not broken:
                note = 'Every promise holds, if what is assumed about C is true'
            if not any(f['denies'] for f in graph['functions']):
                note = 'This program promises nothing'
            graph = for_the_map(graph, program.source, program.imports)
            return '', bool(broken), note, json.dumps(graph)
        module = anvil.to_module(program)
        if view == 'output':
            interpreter.MAX_CALLS = MAX_CALLS
            # Threads are unavailable in a browser, so call the interpreter directly.
            running = interpreter.Interpreter(program, out.extend)
            running.streams = Streams(out)
            running.call('main', [[]] if running.functions['main'].params else [])  # no arguments
            return shown(), False, 'Finished with status 0', None
        return {'ir': ir.to_text, 'c': lambda module: emit_c.emit(ir.used(module)), 'effects': effects.to_text}[view](module), False, 'Compiled', None
    except Diagnostic as error:
        note = 'Rejected by the compiler'
        if any(e.code == 'E0500' and ' in the folder of ' in e.message for e in error.errors):
            note = 'The playground has only one file, so it can import only the library. Use anvil run'
        return error.render(), True, note, None
    except interpreter.Stopped as stop:
        return shown(), stop.status != 0, f'{"Stopped" if stop.status else "Finished"} with status {stop.status}', None
    except interpreter.Trap as trap:
        return shown() + str(trap), True, 'Stopped with status 101', None
    except interpreter.Foreign as call:
        name = str(call).split(' ')[0]
        return shown(), True, f'{name} is a C function, which the playground cannot call. Use anvil run', None
    except (interpreter.LimitReached, RecursionError):
        return shown(), True, 'Too many nested calls for the browser interpreter', None
