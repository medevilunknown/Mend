"""Emit portable C11 from validated IR."""
from __future__ import annotations

TYPES = {'i64': 'int64_t', 'bool': 'bool', 'str': 'anvil_str'}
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

static inline void anvil_call(int line, int column) {
  if (anvil_stack() < anvil_stack_end) anvil_trap("too many nested calls", line, column);
}'''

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
    return item.op if item.op in HELPERS else None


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
    deep = {f.name for f in module.functions for b in f.blocks for i in b.instructions if i.op == 'call'}
    checked = any(i.op == 'call' and i.imm in deep for f in module.functions for b in f.blocks for i in b.instructions)
    parts = [HEADER, LIMITS, STRING] if checked else [HEADER, STRING]
    if checked or needed & {'add', 'sub', 'mul', 'div', 'rem', 'neg'}:
        parts.append(TRAP)
    if checked:
        parts.append(CALL)
    parts += [text for name, text in HELPERS.items() if name in needed]
    parts += ['\n'.join(_signature(f) + ';' for f in module.functions)]
    parts += [_function(f, types[f.name], module.source, deep) for f in module.functions]
    start = '  anvil_start();\n' if checked else ''
    parts.append('int main(void) {\n' + start + '  mend_main();\n  return fflush(stdout) != 0;\n}')
    return '\n\n'.join(parts) + '\n'


def _signature(f):
    params = ', '.join(f'{TYPES[s.ty]} s{n}' for n, s in enumerate(f.slots[:f.params]))
    return f'static {TYPES[f.result] if f.result else "void"} mend_{f.name}({params or "void"})'


def _function(f, types, source, deep):
    lines = [_signature(f) + ' {']
    zero = {'i64': '0', 'bool': 'false', 'str': '{0, 0}'}
    for n, slot in enumerate(f.slots[f.params:], f.params):
        lines.append(f'  {TYPES[slot.ty]} s{n} = {zero[slot.ty]};')
    lines += [f'  {TYPES[ty]} r{n};' for n, ty in types.items()]
    for n, block in enumerate(f.blocks):
        if n:
            lines.append(f'b{n}:;')
        for item in block.instructions:
            if item.op == 'call' and item.imm in deep:
                lines.append('  anvil_call(%d, %d);' % source.position(item.span.start))
            lines.append(f'  {_instruction(item, types, source)};')
        end = block.terminator
        if end.kind == 'jump':
            lines.append(f'  goto b{end.targets[0]};')
        elif end.kind == 'branch':
            lines.append('  if (r%d) goto b%d; else goto b%d;' % (end.args[0], *end.targets))
        else:
            lines.append('  return r%d;' % end.args if end.args else '  return;')
    return '\n'.join(lines + ['}'])


def _instruction(item, types, source):
    args = [f'r{a}' for a in item.args]
    if item.op == 'store':
        return f's{item.imm} = {args[0]}'
    if item.op == 'const':
        value = _literal(item.imm)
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
