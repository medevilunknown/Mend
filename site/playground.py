"""Runs in the browser next to the pinned compiler. tests/test_website.py runs it here."""
import json

from compiler import anvil, checker, effects, emit_c, interpreter, ir, parsing, syntax
from compiler.source import Diagnostic, Source

# WebAssembly has a small stack. Deeper calls would crash Python itself.
MAX_CALLS = 150


def execute(text, view):
    """Returns text to show, whether something is wrong, a note, and for the map the graph as JSON."""
    out = bytearray()

    def shown():
        return out.decode('utf8', 'replace')

    try:
        tree = parsing.parse(Source('playground.mend', text.encode('utf8')))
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
            return '', bool(broken), note, json.dumps(graph)
        module = anvil.to_module(program)
        if view == 'output':
            interpreter.MAX_CALLS = MAX_CALLS
            # Threads are unavailable in a browser, so call the interpreter directly.
            interpreter.Interpreter(program, out.extend).call('main', [])
            return shown(), False, 'Finished with status 0', None
        return {'ir': ir.to_text, 'c': emit_c.emit, 'effects': effects.to_text}[view](module), False, 'Compiled', None
    except Diagnostic as error:
        note = 'Rejected by the compiler'
        if any(e.code == 'E0500' and e.message.startswith('cannot read ') for e in error.errors):
            note = 'The playground has only one file, so it cannot import others. Use anvil run'
        return error.render(), True, note, None
    except interpreter.Trap as trap:
        return shown() + str(trap), True, 'Stopped with status 101', None
    except interpreter.Foreign as call:
        name = str(call).split(' ')[0]
        return shown(), True, f'{name} is a C function, which the playground cannot call. Use anvil run', None
    except (interpreter.LimitReached, RecursionError):
        return shown(), True, 'Too many nested calls for the browser interpreter', None
