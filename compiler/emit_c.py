"""Emit portable C11 from validated IR."""
from __future__ import annotations

from .arrays import split_array, split_reference

TYPES = {'i64': 'int64_t', 'bool': 'bool', 'str': 'anvil_str'}
SIZES = {'i64': 8, 'bool': 1, 'str': 16}
INFIX = {'eq': '==', 'ne': '!=', 'lt': '<', 'le': '<=', 'gt': '>', 'ge': '>='}

HEADER = '''\
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>'''

# For the size of the stack.
LIMITS = '''\
#if defined(__unix__) || defined(__APPLE__)
#include <sys/resource.h>
#endif'''

STRING = 'typedef struct { const char *data; size_t size; } anvil_str;'

# Functions with at least this many bytes of arrays are checked at every call. The rest fits the space kept free.
LARGE = 1024

TRAP = '''\
static _Noreturn void anvil_trap(const char *reason, int line, int column) {
  fflush(stdout);
  fprintf(stderr, "trap: %s at %d:%d\\n", reason, line, column);
  exit(101);
}'''

CALL = '''\
/* The stack grows down. A quarter of it stays free for calls that are not checked. */
static uintptr_t anvil_stack_end;

static inline uintptr_t anvil_stack(void) {
#if defined(__GNUC__)
  return (uintptr_t)__builtin_frame_address(0);
#else
  char here;
  return (uintptr_t)&here;
#endif
}

static void anvil_start(void) {
#if defined(__unix__) || defined(__APPLE__)
  uintptr_t size = 8 * 1024 * 1024, most = 1024 * 1024 * 1024;
  struct rlimit limit;
  if (getrlimit(RLIMIT_STACK, &limit) == 0 && limit.rlim_cur != RLIM_INFINITY)
    size = limit.rlim_cur < most ? (uintptr_t)limit.rlim_cur : most;
#else
  uintptr_t size = 1024 * 1024;
#endif
  anvil_stack_end = anvil_stack() - size / 4 * 3;
}

/* Before a call. The arrays of the caller and the callee need this many bytes. */
static inline void anvil_call(uint64_t arrays, int line, int column) {
  uintptr_t here = anvil_stack();
  if (here < anvil_stack_end || here - anvil_stack_end < arrays)
    anvil_trap(arrays < 1024 ? "too many nested calls" : "arrays do not fit on the stack", line, column);
}'''

# Inlining would move a large array to the caller, which was not checked for it.
APART = '''\
#if defined(__GNUC__)
#define ANVIL_APART __attribute__((noinline))
#else
#define ANVIL_APART
#endif'''

# Conditions that hold when the mathematical result does not fit.
PORTABLE = {
    'add': '(b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN - b)',
    'sub': '(b < 0 && a > INT64_MAX + b) || (b > 0 && a < INT64_MIN + b)',
    'mul': '''a > 0 ? (b > 0 ? a > INT64_MAX / b : b < INT64_MIN / a)
            : (b > 0 ? a < INT64_MIN / b : a != 0 && b < INT64_MAX / a)''',
}


def _overflow(op, symbol):
    return f'''\
static inline int64_t anvil_{op}(int64_t a, int64_t b, int line, int column) {{
#if defined(__GNUC__) && !defined(ANVIL_PORTABLE_ARITH)
  int64_t r;
  if (__builtin_{op}_overflow(a, b, &r)) anvil_trap("integer overflow", line, column);
  return r;
#else
  if ({PORTABLE[op]}) anvil_trap("integer overflow", line, column);
  return a {symbol} b;
#endif
}}'''


def _divide(op, symbol):
    return f'''\
static inline int64_t anvil_{op}(int64_t a, int64_t b, int line, int column) {{
  if (b == 0) anvil_trap("division by zero", line, column);
  if (a == INT64_MIN && b == -1) anvil_trap("integer overflow", line, column);
  return a {symbol} b;
}}'''


HELPERS = {
    'add': _overflow('add', '+'), 'sub': _overflow('sub', '-'), 'mul': _overflow('mul', '*'),
    'div': _divide('div', '/'), 'rem': _divide('rem', '%'),
    'neg': '''\
static inline int64_t anvil_neg(int64_t a, int line, int column) {
  if (a == INT64_MIN) anvil_trap("integer overflow", line, column);
  return -a;
}''',
    'index': '''\
static inline size_t anvil_index(int64_t index, int64_t size, int line, int column) {
  if (index < 0 || index >= size) anvil_trap("index out of range", line, column);
  return (size_t)index;
}''',
    'print_i64': '''\
static void anvil_print_i64(int64_t value) {
  if (printf("%" PRId64 "\\n", value) < 0) exit(1);
}''',
    'print_bool': '''\
static void anvil_print_bool(bool value) {
  if (puts(value ? "true" : "false") < 0) exit(1);
}''',
    'print_str': '''\
static void anvil_print_str(anvil_str value) {
  if (fwrite(value.data, 1, value.size, stdout) != value.size || putchar('\\n') < 0) exit(1);
}''',
}


def _helper(function, item):
    """Name of the runtime helper an instruction needs, if any."""
    if item.op == 'print':
        return 'print_' + function[item.args[0]]
    if item.op in ('item', 'set'):
        return 'index'
    return item.op if item.op in HELPERS else None


def _c_type(ty):
    """The C type of a value, or of a reference to an array."""
    array = split_reference(ty) or split_array(ty)
    if not array:
        return TYPES[ty]
    return 'anvil_%s_%d' % array[::-1] + (' *' if ty[0] == '&' else '')


def _declare(ty, name):
    """A declaration without its semicolon."""
    kind = _c_type(ty)
    return kind + name if kind[-1] == '*' else f'{kind} {name}'


def _array_bytes(f):
    """The stack that the arrays of a function need. Those it is given are in its caller."""
    arrays = [split_array(slot.ty) for slot in f.slots[f.params:]]
    return sum((length * SIZES[element] + 15) // 16 * 16 for length, element in filter(None, arrays))


def _literal(value):
    if value is True or value is False:
        return 'true' if value else 'false'
    if isinstance(value, int):
        return 'INT64_MIN' if value == -2 ** 63 else f'INT64_C({value})'
    data = value.encode('utf8')
    # Fixed-width octal escapes keep input bytes out of C syntax.
    return '(anvil_str){"%s", %d}' % (''.join(f'\\{b:03o}' for b in data), len(data))


def emit(module):
    types = {f.name: {i.dst: i.ty for b in f.blocks for i in b.instructions if i.dst is not None}
             for f in module.functions}
    needed = {_helper(types[f.name], i) for f in module.functions for b in f.blocks for i in b.instructions}
    # Functions that call others. A leaf uses the space that stays free, so calls to it are not checked.
    # A leaf with large arrays is checked.
    arrays = {f.name: _array_bytes(f) for f in module.functions}
    deep = {f.name for f in module.functions for b in f.blocks for i in b.instructions if i.op == 'call'}
    deep |= {name for name, size in arrays.items() if size >= LARGE}
    checked = arrays['main'] >= LARGE or any(
        i.op == 'call' and i.imm in deep for f in module.functions for b in f.blocks for i in b.instructions)
    parts = [HEADER, LIMITS, STRING] if checked else [HEADER, STRING]
    held = [ty for f in module.functions for ty in [s.ty for s in f.slots] + [f.result] if split_array(ty)]
    if held:
        parts.append('\n'.join(f'typedef struct {{ {TYPES[split_array(ty)[1]]} item[{split_array(ty)[0]}]; }} {_c_type(ty)};'
                               for ty in dict.fromkeys(held)))
    if checked or needed & {'add', 'sub', 'mul', 'div', 'rem', 'neg', 'index'}:
        parts.append(TRAP)
    if checked:
        parts.append(CALL)
    if any(size >= LARGE for size in arrays.values()):
        parts.append(APART)
    parts += [text for name, text in HELPERS.items() if name in needed]
    parts += ['\n'.join(_signature(f, arrays) + ';' for f in module.functions)]
    parts += [_function(f, types[f.name], module.source, deep, arrays) for f in module.functions]
    start = '  anvil_start();\n' if checked else ''
    if arrays['main'] >= LARGE:
        main = next(f for f in module.functions if f.name == 'main')
        start += '  anvil_call(%d, %d, %d);\n' % (arrays['main'], *module.source.position(main.span.start))
    parts.append('int main(void) {\n' + start + '  mend_main();\n  return fflush(stdout) != 0;\n}')
    return '\n\n'.join(parts) + '\n'


def _signature(f, arrays):
    params = [_declare('&' + s.ty if split_array(s.ty) else s.ty, f's{n}') for n, s in enumerate(f.slots[:f.params])]
    result = TYPES.get(f.result, 'void')
    if split_array(f.result):
        params.append(_declare('&' + f.result, 'result'))
    apart = 'ANVIL_APART ' if arrays[f.name] >= LARGE else ''
    return f'static {apart}{result} mend_{f.name}({", ".join(params) or "void"})'


def _function(f, types, source, deep, arrays):
    lines = [_signature(f, arrays) + ' {']
    zero = {'i64': '0', 'bool': 'false', 'str': '{0, 0}'}
    for n, slot in enumerate(f.slots[f.params:], f.params):
        lines.append(f'  {_declare(slot.ty, f"s{n}")}' + ('' if split_array(slot.ty) else f' = {zero[slot.ty]}') + ';')
    lines += [f'  {_declare(ty, f"r{n}")};' for n, ty in types.items()]
    for n, block in enumerate(f.blocks):
        if n:
            lines.append(f'b{n}:;')
        for item in block.instructions:
            if item.op == 'call' and item.imm in deep:
                size = arrays[f.name] + arrays[item.imm]
                lines.append('  anvil_call(%d, %d, %d);' % (size, *source.position(item.span.start)))
            lines.append(f'  {_instruction(item, f, types, source)};')
        end = block.terminator
        if end.kind == 'jump':
            lines.append(f'  goto b{end.targets[0]};')
        elif end.kind == 'branch':
            lines.append('  if (r%d) goto b%d; else goto b%d;' % (end.args[0], *end.targets))
        else:
            lines.append('  return r%d;' % end.args if end.args else '  return;')
    return '\n'.join(lines + ['}'])


def _instruction(item, f, types, source):
    args = [f'r{a}' for a in item.args]
    if item.op == 'store':
        return f's{item.imm} = {args[0]}'
    if item.op in ('item', 'set'):
        length, _ = split_reference(types[item.args[0]])
        place = '%s->item[anvil_index(%s, %d, %d, %d)]' % (*args[:2], length, *source.position(item.span.start))
        return f'{place} = {args[2]}' if item.op == 'set' else f'r{item.dst} = {place}'
    if item.op == 'put':
        return f'{args[0]}->item[{item.imm}] = {args[1]}'
    if item.op == 'fill':
        length, _ = split_reference(types[item.args[0]])
        return f'for (size_t i = 0; i < {length}; i++) {args[0]}->item[i] = {args[1]}'
    if item.op == 'copy':
        return f'*{args[0]} = *{args[1]}'
    if item.op == 'const':
        value = _literal(item.imm)
    elif item.op == 'address':
        value = f's{item.imm}' if item.imm < f.params else f'&s{item.imm}'
    elif item.op == 'result':
        value = 'result'
    elif item.op == 'load':
        value = f's{item.imm}'
    elif item.op == 'call':
        value = f'mend_{item.imm}({", ".join(args)})'
    elif item.op == 'not':
        value = f'!{args[0]}'
    elif item.op in INFIX:
        value = f'{args[0]} {INFIX[item.op]} {args[1]}'
    elif item.op == 'print':
        value = f'anvil_print_{types[item.args[0]]}({args[0]})'
    else:
        value = f'anvil_{item.op}(%s, %d, %d)' % (', '.join(args), *source.position(item.span.start))
    return value if item.dst is None else f'r{item.dst} = {value}'
