"""Emit portable C11 from validated IR."""
from __future__ import annotations

from . import modules, ranges
from .ir import FRACTIONS
from .layout import FILE, IS_FOLDER, LONGEST_PATH, MOST_READ, NO_NAME, PROBLEMS, REASONS, UNKNOWN_PROBLEM, any_length, element_of, hexadecimal, in_place, innermost, is_composite, measure, measure_struct, owned_by, owned_parts, split_array, target

TYPES = {'i64': 'int64_t', 'f64': 'double', 'u8': 'uint8_t', 'bool': 'bool', 'str': 'anvil_str', FILE: 'anvil_stream'}
# What standard input, output and error are open for, by number: 1 to read, 2 to write.
OPEN = (1, 2, 2)
INFIX = {'eq': '==', 'ne': '!=', 'lt': '<', 'le': '<=', 'gt': '>', 'ge': '>='}

HEADER = '''\
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>'''

OUTPUT = '''\
/* Without this, the C library allocates memory for the first output. On a terminal every line appears at once. */
#if defined(__unix__) || defined(__APPLE__)
#include <unistd.h>
static void anvil_output(void) {
  static char buffer[1 << 16];
  setvbuf(stdout, buffer, isatty(1) ? _IOLBF : _IOFBF, sizeof buffer);
}
#else
static void anvil_output(void) {}
#endif'''

# For the size of the stack.
LIMITS = '''\
#if defined(__unix__) || defined(__APPLE__)
#include <sys/resource.h>
#endif'''

# The same results on every computer: no extra precision, and no a * b + c that is rounded only once. gcc does that
# without being asked, unless it is told to follow the standard, as anvil does.
FLOATS = '''\
#include <float.h>
#ifdef __FAST_MATH__
#error "f64 needs a C compiler without -ffast-math"
#endif
#ifdef __clang__
#pragma STDC FP_CONTRACT OFF
#endif
_Static_assert(FLT_EVAL_METHOD == 0 && DBL_MANT_DIG == 53, "f64 needs arithmetic with exactly 64 bits");'''

STRING = 'typedef struct { const char *data; size_t size; } anvil_str;'

# Functions with at least this many bytes of arrays are checked at every call. The rest fits the space kept free.
LARGE = 1024

# The compiler has to compare every declaration with the header, and refuse a conversion that can lose something.
FOREIGN = '''\
#if !defined(__GNUC__)
#error "calling C needs gcc or clang, which check the declarations"
#endif
#pragma GCC diagnostic push
#pragma GCC diagnostic error "-Wconversion"
#pragma GCC diagnostic error "-Wsign-conversion"
#pragma GCC diagnostic error "-Wint-conversion"
#pragma GCC diagnostic error "-Wimplicit-function-declaration"
#pragma GCC diagnostic error "-Wpointer-sign"
#pragma GCC diagnostic error "-Wincompatible-pointer-types"
#ifdef __clang__
#pragma GCC diagnostic error "-Wincompatible-pointer-types-discards-qualifiers"
#else
#pragma GCC diagnostic error "-Wdiscarded-qualifiers"
#endif
// A declaration without parameters, as in int f(), fits every list of them. No real one fits this list.
struct anvil_none;
#define ANVIL_OPEN(f, ...) __builtin_types_compatible_p(__typeof__(f), __typeof__((f)(__VA_ARGS__))(struct anvil_none *))'''
# C turns any number into a bool without a message, but not an address that cannot be null. These functions are
# never called.
BOOLS = '''\
#ifdef __clang__
#pragma GCC diagnostic ignored "-Weverything"
#pragma GCC diagnostic error "-Wpointer-bool-conversion"
#else
#pragma GCC diagnostic ignored "-Wint-conversion"
#pragma GCC diagnostic error "-Waddress"
#endif'''
# The same for a double, which both compilers can report. Everything else is an address, which this leaves alone.
FLOAT_BOOLS = '''\
#ifdef __clang__
#pragma GCC diagnostic ignored "-Wpointer-bool-conversion"
#pragma GCC diagnostic error "-Wfloat-conversion"
#else
#pragma GCC diagnostic ignored "-Waddress"
#pragma GCC diagnostic error "-Wtraditional-conversion"
#endif'''
# Their arguments, by type, and whether it is a number or the element of an array. The name appears in the error.
GIVEN = {('i64', True): 'i64_given_to_a_C_bool', ('u8', True): 'u8_given_to_a_C_bool', ('f64', True): 'f64_given_to_a_C_bool',
         ('i64', False): 'array_given_to_a_C_bool', ('u8', False): 'bytes_given_to_a_C_bool',
         ('f64', False): 'fractions_given_to_a_C_bool', ('bool', True): 'bool_given'}
# The claims that --test-claims can test, in the order of the parameters of anvil_enter.
TESTED = ('io', 'alloc')
# For --test-claims, and for programs that open files. glibc shows the functions of POSIX only if asked.
POSIX = '''\
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE
#endif'''
WATCH = '''\
#include <errno.h>
#include <sys/stat.h>
#include <unistd.h>
/* A call that is assumed to have no output gets a file instead of the output, and the file has to stay empty.
   During a call that is assumed not to allocate, the number of allocations has to stay the same. */
static int anvil_out, anvil_err, anvil_box, anvil_line, anvil_column;
static const char *anvil_callee;
static bool anvil_no_io, anvil_no_alloc;
static _Atomic int64_t anvil_made;
static int64_t anvil_before;

static void anvil_report(void);

static void anvil_unwatched(void) {
  fputs("anvil: cannot watch the output of C functions\\n", stderr);
  _exit(1);
}

static void anvil_watch(void) {
  FILE *box = tmpfile();
  anvil_out = dup(1);
  anvil_err = dup(2);
  if (!box || anvil_out < 0 || anvil_err < 0 || atexit(anvil_report)) anvil_unwatched();
  anvil_box = fileno(box);
}

static inline void anvil_at(int line, int column) {
  anvil_line = line;
  anvil_column = column;
}

static void anvil_enter(const char *callee, bool no_io, bool no_alloc) {
  anvil_callee = callee;
  anvil_no_io = no_io;
  anvil_no_alloc = no_alloc;
  if (no_io) {
    fflush(stdout);
    fflush(stderr);
    if (dup2(anvil_box, 1) < 0 || dup2(anvil_box, 2) < 0) anvil_unwatched();
  }
  anvil_before = anvil_made;
}

static void anvil_broken(const char *did, const char *effect) {
  fflush(stdout);
  fprintf(stderr, "trap: %s %s, but the program assumes no %s at %d:%d\\n", anvil_callee, did, effect, anvil_line, anvil_column);
  fflush(NULL);
  _exit(101);
}

static void anvil_leave(void) {
  int error = errno;
  bool allocated = anvil_made != anvil_before;
  if (anvil_no_io) {
    struct stat box;
    fflush(stdout);
    fflush(stderr);
    if (dup2(anvil_out, 1) < 0 || dup2(anvil_err, 2) < 0 || fstat(anvil_box, &box)) anvil_unwatched();
    if (box.st_size) anvil_broken("wrote output", "io");
  }
  if (anvil_no_alloc && allocated) anvil_broken("allocated memory", "alloc");
  anvil_callee = NULL;
  errno = error;
}

static void anvil_held(const char *name, const char *effect, int64_t calls) {
  if (calls) fprintf(stderr, "claims: %s: no %s held in %" PRId64 " call%s\\n", name, effect, calls, calls == 1 ? "" : "s");
  else fprintf(stderr, "claims: %s: no %s was not tested, because no call was made\\n", name, effect);
}'''
# If a function is assumed not to allocate.
COUNT = '''\
/* Counts every allocation of the program, also those that the C library and other libraries make. */
#if defined(__APPLE__)
static const bool anvil_counts = true;
extern void (*malloc_logger)(uint32_t, uintptr_t, uintptr_t, uintptr_t, uintptr_t, uint32_t);

static void anvil_seen(uint32_t type, uintptr_t zone, uintptr_t a, uintptr_t b, uintptr_t result, uint32_t skip) {
  (void)zone, (void)a, (void)b, (void)result, (void)skip;
  if (type & 2) anvil_made++;
}
#elif defined(__GLIBC__)
static const bool anvil_counts = true;
void *__libc_malloc(size_t);
void *__libc_calloc(size_t, size_t);
void *__libc_realloc(void *, size_t);
void *__libc_memalign(size_t, size_t);
void *__libc_valloc(size_t);
void *__libc_pvalloc(size_t);
void __libc_free(void *);
void *memalign(size_t, size_t);
void *valloc(size_t);
void *pvalloc(size_t);
void *malloc(size_t size) { anvil_made++; return __libc_malloc(size); }
void *calloc(size_t count, size_t size) { anvil_made++; return __libc_calloc(count, size); }
void *realloc(void *old, size_t size) { anvil_made++; return __libc_realloc(old, size); }
void *memalign(size_t align, size_t size) { anvil_made++; return __libc_memalign(align, size); }
void *aligned_alloc(size_t align, size_t size) { anvil_made++; return __libc_memalign(align, size); }
void *valloc(size_t size) { anvil_made++; return __libc_valloc(size); }
void *pvalloc(size_t size) { anvil_made++; return __libc_pvalloc(size); }
void free(void *item) { __libc_free(item); }
int posix_memalign(void **item, size_t align, size_t size) {
  if (align < sizeof(void *) || (align & (align - 1))) return EINVAL;
  int error = errno;
  void *made = memalign(align, size);
  errno = error;
  if (!made) return ENOMEM;
  *item = made;
  return 0;
}
#else
static const bool anvil_counts = false;
#endif

static void anvil_count(void) {
#if defined(__APPLE__)
  malloc_logger = anvil_seen;
#endif
  /* One allocation of its own, to see that counting works. */
  void *volatile own = malloc(1);
  free(own);
  if (anvil_counts && !anvil_made) {
    fputs("anvil: cannot count the allocations of C functions\\n", stderr);
    _exit(1);
  }
}'''
TRAP = '''\
static _Noreturn void anvil_trap(const char *reason, int line, int column) {
  fflush(stdout);
  fprintf(stderr, "trap: %s at %d:%d\\n", reason, line, column);
  exit(101);
}'''

# What errno means for opening a file.
CASES = '\n'.join(f'      case {name}: return (anvil_stream){{{number}, 0}};' for name, number in REASONS.items())

# If the program reads or writes files.
SYSTEM = '''\
#if !defined(__unix__) && !defined(__APPLE__)
#error "files need a system with the functions of POSIX"
#endif
#include <errno.h>
#include <string.h>
#include <unistd.h>
static _Noreturn void anvil_failed(const char *what, int line, int column) {
  int error = errno;
  fflush(stdout);
  fprintf(stderr, "cannot %s: %s at %d:%d\\n", what, strerror(error), line, column);
  exit(1);
}'''

# If main takes the arguments of the program.
ARGUMENTS = '''\
/* The size of a text, if it is UTF-8. */
static bool anvil_text(const char *text, size_t *size) {
  const unsigned char *at = (const unsigned char *)text;
  while (*at) {
    unsigned char first = *at++;
    int more = first < 0x80 ? 0 : first >= 0xc2 && first < 0xe0 ? 1 : first >= 0xe0 && first < 0xf0 ? 2 : first >= 0xf0 && first < 0xf5 ? 3 : -1;
    unsigned char least = first == 0xe0 ? 0xa0 : first == 0xf0 ? 0x90 : 0x80, most = first == 0xed ? 0x9f : first == 0xf4 ? 0x8f : 0xbf;
    if (more < 0) return false;
    for (; more > 0; more--, at++) {
      if (*at < least || *at > most) return false;
      least = 0x80;
      most = 0xbf;
    }
  }
  *size = (size_t)(at - (const unsigned char *)text);
  return true;
}

/* What comes after the name of the program. The memory stays until the program ends. */
static anvil_str *anvil_arguments(int count, char **words) {
  anvil_str *item = malloc((size_t)(count > 1 ? count : 1) * sizeof *item);
  if (!item) {
    fputs("not enough memory for the arguments\\n", stderr);
    exit(1);
  }
  for (int i = 1; i < count; i++) {
    item[i - 1].data = words[i];
    if (!anvil_text(words[i], &item[i - 1].size)) {
      fprintf(stderr, "argument %d is not valid UTF-8\\n", i);
      exit(1);
    }
  }
  return item;
}'''

FILES = '''\
/* Line numbers count through all files of the program. */
typedef struct { int before; const char *name; } anvil_place;
static const anvil_place anvil_files[] = {
%s
};

static const anvil_place *anvil_file(int line) {
  const anvil_place *file = anvil_files + %d;
  while (file->before >= line) file--;
  return file;
}'''
PLAIN = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-./')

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


SYMBOLS = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'rem': '%'}
HELPERS = {
    **{op: _overflow(op, SYMBOLS[op]) for op in ('add', 'sub', 'mul')},
    **{op: _divide(op, SYMBOLS[op]) for op in ('div', 'rem')},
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
    'narrow': '''\
static inline uint8_t anvil_narrow(int64_t value, int line, int column) {
  if (value < 0 || value > 255) anvil_trap("number does not fit in u8", line, column);
  return (uint8_t)value;
}''',
    'truncate': '''\
static inline int64_t anvil_truncate(double value, int line, int column) {
  if (!(value >= -9223372036854775808.0 && value < 9223372036854775808.0)) anvil_trap("number does not fit in i64", line, column);
  return (int64_t)value;
}''',
    'new': '''\
/* Room for so many elements, and for one byte if there are none. */
static void *anvil_new(int64_t size, size_t each, int line, int column) {
  if (size < 0) anvil_trap("negative array length", line, column);
  void *item = (uint64_t)size > (uint64_t)PTRDIFF_MAX / each ? NULL : malloc(size ? (size_t)size * each : 1);
  if (!item) anvil_trap("not enough memory", line, column);
  return item;
}''',
    'print_i64': '''\
static void anvil_print_i64(int64_t value) {
  if (printf("%" PRId64 "\\n", value) < 0) exit(1);
}''',
    'print_f64': '''\
/* Whole numbers with n parts of 32 bits, the smallest first. */
static void anvil_times(int n, uint32_t *a, uint32_t factor, int count) {
  while (count > 0) {
    uint32_t step = 1;
    for (; count > 0 && step <= UINT32_MAX / factor; count--) step *= factor;
    uint64_t carry = 0;
    for (int i = 0; i < n; i++) {
      carry += (uint64_t)a[i] * step;
      a[i] = (uint32_t)carry;
      carry >>= 32;
    }
  }
}

/* Whether a + b is more than c, less, or the same: 1, -1 or 0. */
static int anvil_order(int n, const uint32_t *a, const uint32_t *b, const uint32_t *c) {
  int64_t left = 0;
  for (int i = n - 1; i >= 0; i--) {
    left = left * 4294967296 + a[i] + b[i] - c[i];
    if (left > 0) return 1;
    if (left < -1) return -1;
  }
  return (int)left;
}

/* The fewest digits that give the same number when read back. The C library could do it, but it allocates memory.
   The number is rest / unit. Whatever is less than half a step away, up or down, is read back as this number. */
static void anvil_print_f64(double value) {
  static const uint32_t zero[36];
  uint32_t rest[36] = {0}, unit[36] = {4}, up[36] = {2}, down[36] = {2};
  union { double value; uint64_t bits; } both = {value};
  uint64_t part = both.bits & 0xfffffffffffff;
  int e = (int)(both.bits >> 52 & 0x7ff), size = 0, count = 0, power;
  char digits[18], text[32];
  if (both.bits >> 63 && value == value) text[size++] = '-';
  if (e == 0x7ff || (e == 0 && part == 0)) {
    if (printf("%.*s%s\\n", size, text, e == 0 ? "0.0" : part ? "nan" : "inf") < 0) exit(1);
    return;
  }
  /* The step below a power of two is half as large. */
  if (e > 1 && part == 0) down[0] = 1;
  if (e > 0) part |= (uint64_t)1 << 52;
  else e = 1;
  bool even = part % 2 == 0;
  rest[0] = (uint32_t)(part << 2);
  rest[1] = (uint32_t)(part >> 30);
  e -= 1075;
  /* Enough for every number below, at most 36. */
  int n = (abs(e) + 65) / 32 + 1;
  power = e - 1;
  for (uint64_t left = part; left; left >>= 1) power++;
  /* From the power of two to the power of ten. It can be one too small. */
  power = (power * 78913 - (power < 0 ? 262143 : 0)) / 262144;
  uint32_t *upper[] = {rest, up, down};
  anvil_times(n, unit, 2, -e);
  anvil_times(n, unit, 10, power + 1);
  for (int i = 0; i < 3; i++) {
    anvil_times(n, upper[i], 2, e);
    anvil_times(n, upper[i], 10, -power - 1);
  }
  if (anvil_order(n, rest, zero, unit) >= 0) {
    power++;
    anvil_times(n, unit, 10, 1);
  }
  for (bool done = false; !done;) {
    int digit = 0;
    for (int i = 0; i < 3; i++) anvil_times(n, upper[i], 10, 1);
    for (; anvil_order(n, rest, zero, unit) >= 0; digit++) {
      int64_t left = 0;
      for (int i = 0; i < n; i++) {
        left += (int64_t)rest[i] - unit[i];
        rest[i] = (uint32_t)left;
        left = left < 0 ? -1 : 0;
      }
    }
    int half = anvil_order(n, rest, rest, unit);
    if (half > 0 || (half == 0 && digit % 2)) {
      done = anvil_order(n, rest, up, unit) >= !even;
      digit += done;
    } else {
      done = anvil_order(n, rest, zero, down) < even;
    }
    digits[count++] = (char)('0' + digit);
  }
  if (digits[0] > '9') {
    digits[0] = '1';
    power++;
  }
  bool plain = power >= -5 && power < 16;
  int point = plain ? power : 0;
  for (int i = point < 0 ? point : 0; i < count || i <= point + 1; i++) {
    text[size++] = i >= 0 && i < count ? digits[i] : '0';
    if (i == point) text[size++] = '.';
  }
  if ((plain ? printf("%.*s\\n", size, text) : printf("%.*se%c%02d\\n", size, text, power < 0 ? '-' : '+', abs(power))) < 0) exit(1);
}''',
    'print_bool': '''\
static void anvil_print_bool(bool value) {
  if (puts(value ? "true" : "false") < 0) exit(1);
}''',
    'print_str': '''\
static void anvil_print_str(anvil_str value) {
  if (fwrite(value.data, 1, value.size, stdout) != value.size || putchar('\\n') < 0) exit(1);
}''',
    'open_file': f'''\
#include <fcntl.h>
#include <sys/stat.h>
/* If it fails, the number says why. The first three numbers stay free, because they are the standard files. */
static anvil_stream anvil_open_file(anvil_any_uint8_t path, bool create) {{
  char name[{LONGEST_PATH}];
  if (path.size >= {LONGEST_PATH} || memchr(path.item, 0, (size_t)path.size)) return (anvil_stream){{{NO_NAME}, 0}};
  memcpy(name, path.item, (size_t)path.size);
  name[path.size] = 0;
  int number;
  do number = open(name, (create ? O_WRONLY | O_CREAT | O_TRUNC : O_RDONLY) | O_CLOEXEC | O_NOCTTY, 0666);
  while (number < 0 && errno == EINTR);
  if (number >= 0 && number < 3) {{
    int low = number;
    number = fcntl(low, F_DUPFD_CLOEXEC, 3);
    int error = errno;
    close(low);
    errno = error;
  }}
  if (number < 0) {{
    switch (errno) {{
{CASES}
      default: return (anvil_stream){{{UNKNOWN_PROBLEM}, 0}};
    }}
  }}
  struct stat about;
  if (!create && fstat(number, &about) == 0 && S_ISDIR(about.st_mode)) {{
    close(number);
    return (anvil_stream){{{IS_FOLDER}, 0}};
  }}
  return (anvil_stream){{number, create ? 2 : 1}};
}}''',
    'close_file': '''\
/* Standard input, output and errors stay open. Some systems report only now that writing failed. */
static void anvil_close_file(const anvil_stream *file) {
  if (file->open == 0 || file->number < 3) return;
  if (close(file->number) == 0 || file->open == 1 || errno == EINTR) return;
  int error = errno;
  fflush(stdout);
  fprintf(stderr, "cannot write: %s\\n", strerror(error));
  exit(1);
}''',
    'problem': f'''\
static anvil_str anvil_problem(const anvil_stream *file) {{
  static const char *const problems[] = {{{", ".join(f'"{problem}"' for problem in PROBLEMS)}}};
  const char *text = problems[file->open ? 0 : file->number];
  return (anvil_str){{text, strlen(text)}};
}}''',
    'read_file': f'''\
/* Gives 0 only at the end of the file, because there is always room for a byte. */
static int64_t anvil_read_file(const anvil_stream *file, anvil_any_uint8_t bytes, int64_t from, int line, int column) {{
  if (from < 0 || from >= bytes.size) anvil_trap("index out of range", line, column);
  if (file->open != 1) anvil_trap(file->open ? "file is not open for reading" : "file is not open", line, column);
  int64_t room = bytes.size - from;
  ssize_t count;
  do count = read(file->number, bytes.item + from, (size_t)(room < {MOST_READ} ? room : {MOST_READ}));
  while (count < 0 && errno == EINTR);
  if (count < 0) anvil_failed("read", line, column);
  return count;
}}''',
    'write_file': f'''\
/* What was printed before comes first. */
static void anvil_write_file(const anvil_stream *file, anvil_any_uint8_t bytes, int64_t from, int64_t to, int line, int column) {{
  if (from < 0 || to < from || to > bytes.size) anvil_trap("index out of range", line, column);
  if (file->open != 2) anvil_trap(file->open ? "file is not open for writing" : "file is not open", line, column);
  if (file->number == 1 && fflush(stdout) != 0) anvil_failed("write", line, column);
  while (from < to) {{
    int64_t left = to - from;
    ssize_t count = write(file->number, bytes.item + from, (size_t)(left < {MOST_READ} ? left : {MOST_READ}));
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) anvil_failed("write", line, column);
    from += count;
  }}
}}''',
    'expect_i64': '''\
static _Noreturn void anvil_expect_i64(int64_t left, const char *sign, int64_t right, int line, int column) {
  char reason[64];
  snprintf(reason, sizeof reason, "expected %" PRId64 " %s %" PRId64, left, sign, right);
  anvil_trap(reason, line, column);
}''',
    'expect_f64': '''\
#include <string.h>
/* As print shows it. The program ends here, so the C library can do it. */
static const char *anvil_shown(char *text, double value) {
  if (value != value) return "nan";
  if (value - value != 0) return value > 0 ? "inf" : "-inf";
  int digits = 0;
  while (snprintf(text, 32, "%.*e", digits, value), digits < 16 && strtod(text, NULL) != value) digits++;
  char *end = strchr(text, 'e');
  int power = atoi(end + 1);
  if (power >= -5 && power < 16) {
    snprintf(text, 32, "%.*f", digits - power > 1 ? digits - power : 1, value);
  } else if (digits == 0) {
    memmove(end + 2, end, strlen(end) + 1);
    memcpy(end, ".0", 2);
  }
  return text;
}
static _Noreturn void anvil_expect_f64(double left, const char *sign, double right, int line, int column) {
  char reason[96], a[32], b[32];
  snprintf(reason, sizeof reason, "expected %s %s %s", anvil_shown(a, left), sign, anvil_shown(b, right));
  anvil_trap(reason, line, column);
}''',
    'expect_bool': '''\
static _Noreturn void anvil_expect_bool(bool left, const char *sign, bool right, int line, int column) {
  char reason[32];
  snprintf(reason, sizeof reason, "expected %s %s %s", left ? "true" : "false", sign, right ? "true" : "false");
  anvil_trap(reason, line, column);
}''',
    'stop': '''\
static _Noreturn void anvil_stop(uint8_t status) {
  exit(fflush(stdout) != 0 ? 1 : status);
}''',
}


# Instead of stop, in a program for tests.
STOP_TEST = '''\
static _Noreturn void anvil_stop(uint8_t status) {
  fflush(stdout);
  fprintf(stderr, "stop ended the test with status %d\\n", status);
  exit(101);
}'''
# The exit status of a program for tests if the test passed. 0 can also come from a C function that calls exit.
PASSED = 100


# Values for tests with parameters. The file has two numbers, how many cases were started and how many there are, and then
# the values of each case. The first number is changed before each run, so that it names the case that ended the program.
CASES = '''\
#include <string.h>
static FILE *anvil_cases;
static char *anvil_bytes;
static const char *anvil_values;
static uint64_t anvil_started, anvil_all;

static void anvil_take(void *to, size_t size) {
  memcpy(to, anvil_values, size);
  anvil_values += size;
}

static bool anvil_open_cases(const char *path) {
  long size = 0;
  anvil_cases = fopen(path, "r+b");
  if (!anvil_cases || fseek(anvil_cases, 0, SEEK_END) != 0 || (size = ftell(anvil_cases)) < 16) return false;
  anvil_bytes = malloc((size_t)size);
  if (!anvil_bytes || fseek(anvil_cases, 0, SEEK_SET) != 0 || fread(anvil_bytes, 1, (size_t)size, anvil_cases) != (size_t)size) return false;
  anvil_values = anvil_bytes;
  anvil_take(&anvil_started, sizeof anvil_started);
  anvil_take(&anvil_all, sizeof anvil_all);
  return true;
}

static bool anvil_another(void) {
  if (anvil_started == anvil_all) {
    free(anvil_bytes);
    fclose(anvil_cases);
    return false;
  }
  anvil_started++;
  if (fseek(anvil_cases, 0, SEEK_SET) != 0 || fwrite(&anvil_started, sizeof anvil_started, 1, anvil_cases) != 1 || fflush(anvil_cases) != 0) exit(2);
  return true;
}'''

TAKE_STR = '''\
static anvil_str anvil_take_str(void) {
  int64_t size;
  anvil_str text;
  anvil_take(&size, sizeof size);
  text = (anvil_str){anvil_values, (size_t)size};
  anvil_values += size;
  return text;
}'''

TAKE_ROOM = '''\
static void *anvil_take_room(int64_t size, size_t each) {
  void *room = malloc(size > 0 ? (size_t)size * each : 1);
  if (!room) exit(2);
  return room;
}'''


def _helper(function, item):
    """Name of the runtime helper an instruction needs, if any."""
    if item.op == 'print':
        return 'print_' + _printed(function[item.args[0]])
    if item.op in ('new', 'clone'):
        return 'new'
    if item.op == 'expect' and item.imm:
        return 'expect_' + _printed(function[item.args[1]])
    if item.op == 'expect':
        return 'expect'
    return item.op if item.op in HELPERS else None


def _printed(ty):
    # C turns a byte into the same number.
    return 'i64' if ty == 'u8' else ty


def _c_type(ty):
    """The C type of a value, or of a reference to one."""
    if any_length(target(ty) or ty):
        # An address and a length. Other names have a number in this place.
        name = _c_type(any_length(target(ty) or ty))
        return 'anvil_any_' + (name[len('anvil_'):] if name.startswith('anvil_') else name)
    if target(ty):
        return _c_type(target(ty)) + ' *'
    # Every length comes before the name of the innermost type, so two types never share a name. A structure and a
    # function cannot either.
    lengths = ''
    while split_array(ty):
        length, ty = split_array(ty)
        lengths += f'{length}_'
    return ('anvil_' + lengths + (ty if ty in TYPES else 'mend_' + modules.in_c(ty))) if lengths else TYPES.get(ty, 'mend_' + modules.in_c(ty))


def _declare(ty, name):
    """A declaration without its semicolon."""
    kind = _c_type(ty)
    return kind + name if kind[-1] == '*' else f'{kind} {name}'


def _definitions(module, structs):
    """The C types for all arrays and structures that the functions hold, each after those inside it."""
    found = {}

    def define(ty):
        if not is_composite(ty) or ty in found:
            return
        array = split_array(ty)
        if ty == FILE:
            found[ty] = 'int number, open;'
        elif any_length(ty):
            define(any_length(ty))
            found[ty] = _declare('&' + any_length(ty), 'item') + '; int64_t size;'
        elif array:
            define(array[1])
            found[ty] = f'{_declare(array[1], "item")}[{array[0]}];'
        else:
            for field in structs[ty]:
                define(field.ty)
            found[ty] = ' '.join(_declare(field.ty, 'mend_' + field.name) + ';' for field in structs[ty])

    for f in module.functions:
        for ty in [s.ty for s in f.slots] + [f.result]:
            define(ty)
    for ty in (ty for e in module.externs for ty in e.params):
        define(target(ty) or ty)
    if any(i.op in ('bytes', 'open_file', 'read_file', 'write_file') for f in module.functions for b in f.blocks for i in b.instructions):
        define('[u8]')
    return ['typedef struct { %s } %s;' % (body, _c_type(ty)) for ty, body in found.items()]


def _sizes(structs):
    """The measure of each structure, after those inside it."""
    sizes, stack = {}, []
    for root in structs:
        stack.append(root)
        while stack:
            name = stack[-1]
            inside = [ty for ty in (innermost(field.ty) for field in structs[name]) if in_place(ty) and ty != FILE and ty not in sizes]
            if inside:
                stack += inside
                continue
            sizes[name] = measure_struct([field.ty for field in structs[name]], sizes)
            stack.pop()
    return sizes


def _array_bytes(f, sizes):
    """The stack that the arrays and structures of a function need. Those it is given are in its caller."""
    values = [slot.ty for slot in f.slots[f.params:] if in_place(slot.ty)]
    return sum((measure(ty, sizes)[0] + 15) // 16 * 16 for ty in values)


def _free(value, ty, structs, opens):
    """Free all that a value owns. It is an array of any length, or the address of a structure or a File.

    If the program opens no files, there are only the standard ones, and they stay open when their owner ends.
    """
    if any_length(ty):
        return f'free({value}.item)'
    calls = []
    for name, inner in _owned(ty, structs):
        if inner != FILE:
            calls.append(f'free({value}->{name}.item)')
        elif opens:
            calls.append(f'anvil_close_file(&{value}->{name})' if name else f'anvil_close_file({value})')
    return ';\n  '.join(calls)


def _owned(ty, structs):
    """The arrays and files that a value of a type owns, each as the name of its place in C and its type."""
    found = []
    for way in owned_parts(ty, owned_by({name: [field.ty for field in fields] for name, fields in structs.items()})):
        names, inner = [], ty
        for number in way:
            field = structs[inner][number]
            names.append('mend_' + field.name)
            inner = field.ty
        found.append(('.'.join(names), inner))
    return found


def _taken(params, structs):
    """Functions that read a value of each type with parts, those for its parts first."""
    found, strings = {}, False

    def take(ty, place):
        nonlocal strings
        if ty == 'str':
            strings = True
            return f'{place} = anvil_take_str();'
        if not is_composite(ty):
            return f'anvil_take(&{place}, sizeof {place});'
        if ty not in found:
            array, element = split_array(ty), any_length(ty)
            if array:
                body = f'  for (size_t n = 0; n < {array[0]}; n++) {take(array[1], "to->item[n]")}\n'
            elif element:
                body = (f'  {_declare("&" + element, "item")};\n  anvil_take(&to->size, sizeof to->size);\n'
                        f'  item = anvil_take_room(to->size, sizeof *item);\n'
                        f'  for (int64_t n = 0; n < to->size; n++) {take(element, "item[n]")}\n  to->item = item;\n')
            else:
                body = ''.join(f'  {take(field.ty, "to->mend_" + field.name)}\n' for field in structs[ty])
            found[ty] = f'static void anvil_take_{_c_type(ty)}({_c_type(ty)} *to) {{\n{body}}}'
        return f'anvil_take_{_c_type(ty)}(&{place});'

    for ty in params:
        take(ty, '')
    return [CASES] + [TAKE_STR] * strings + [TAKE_ROOM] * any(map(any_length, found)) + list(found.values())


def _cases(f, structs, opens):
    """Run a test with parameters once for each case in the file."""
    params = [slot.ty for slot in f.slots[:f.params]]
    lines = ['if (count < 3 || !anvil_open_cases(words[2])) return 2;', 'while (anvil_another()) {']
    # Large values would not fit on the stack.
    lines += [f'  static {_declare(ty, f"v{n}")};' for n, ty in enumerate(params)]
    for n, ty in enumerate(params):
        lines.append('  ' + (f'anvil_take_{_c_type(ty)}(&v{n});' if is_composite(ty) else
                             f'v{n} = anvil_take_str();' if ty == 'str' else f'anvil_take(&v{n}, sizeof v{n});'))
    given = ', '.join(f'&v{n}' if in_place(ty) else f'v{n}' for n, ty in enumerate(params))
    lines.append(f'  mend_{modules.in_c(f.name)}({given});')
    for n, ty in enumerate(params):
        end = _free(f'(&v{n})' if in_place(ty) else f'v{n}', ty, structs, opens)
        lines += [f'  {end};'] if end else []
    return ''.join(f'  {line}\n' for line in lines + ['}'])


def _literal(value):
    if value is True or value is False:
        return 'true' if value else 'false'
    if isinstance(value, float):
        return hexadecimal(value)
    if isinstance(value, int):
        return 'INT64_MIN' if value == -2 ** 63 else f'INT64_C({value})'
    return '(anvil_str){"%s", %d}' % (_escaped(value), len(value.encode('utf8')))


def _escaped(text, plain=False):
    """The inside of a C string. Fixed-width octal escapes keep input bytes out of C syntax.

    With plain, letters, digits and the usual characters of paths stay readable.
    """
    return ''.join(chr(b) if plain and chr(b) in PLAIN else f'\\{b:03o}' for b in text.encode('utf8'))


def _named(text, source):
    """Code that prints a position. With several files, it also prints the name of the file."""
    if len(source.files) == 1:
        return text
    text = text.replace('at %d:%d\\n', 'at %s%d:%d\\n')
    for line, column in (('anvil_line', 'anvil_column'), ('line', 'column')):
        text = text.replace(f', {line}, {column});\n  ', f', anvil_file({line})->name, {line} - anvil_file({line})->before, {column});\n  ')
    return text


def _files(source):
    rows = [f'  {{{file.before}, "{_escaped(file.name, plain=True) + ":" if file.start else ""}"}},' for file in source.files]
    return FILES % ('\n'.join(rows), len(rows) - 1)


def needs_math(module):
    """Whether the program calls sqrt. Linux has it in a library of its own, m."""
    return any(i.op == 'fsqrt' for f in module.functions for b in f.blocks for i in b.instructions)


def emit(module, test_claims=False, keep_checks=False, tests=()):
    """With test_claims, the program stops when a C function writes output or allocates memory although it is assumed not to.
    With keep_checks, it also has the checks that can never fail.
    With the names of tests, the program runs the one whose number it is given, instead of main."""
    watched = {e.name for e in module.externs if test_claims and set(TESTED) & set(e.assumes)}
    counts = test_claims and any('alloc' in e.assumes for e in module.externs)
    types = {f.name: {i.dst: i.ty for b in f.blocks for i in b.instructions if i.dst is not None}
             for f in module.functions}
    unneeded = {f.name: set() if keep_checks else ranges.unneeded(f) for f in module.functions}
    needed = {_helper(types[f.name], i) for f in module.functions for b in f.blocks for i in b.instructions
              if i.dst is None or i.dst not in unneeded[f.name]}
    opens = 'open_file' in needed
    needed |= {'close_file'} if opens else set()
    # Functions that call others. A leaf uses the space that stays free, so calls to it are not checked.
    # A leaf with large arrays is checked.
    structs = {s.name: s.fields for s in module.structs}
    sizes = _sizes(structs)
    arrays = {f.name: _array_bytes(f, sizes) for f in module.functions}
    deep = {f.name for f in module.functions for b in f.blocks for i in b.instructions if i.op == 'call'}
    deep |= {name for name, size in arrays.items() if size >= LARGE}
    starts = [f for f in module.functions if f.name in (tests or ('main',))]
    checked = any(arrays[f.name] >= LARGE for f in starts) or any(
        i.op == 'call' and i.imm in deep for f in module.functions for b in f.blocks for i in b.instructions)
    prints = any(i.op == 'print' for f in module.functions for b in f.blocks for i in b.instructions)
    parts = [HEADER] + [LIMITS] * checked + [OUTPUT] * prints + [STRING]
    several = [_files(module.source)] if len(module.source.files) > 1 else []
    if watched or opens:
        parts = [POSIX, *parts]
    if watched:
        parts += several + [_named(WATCH, module.source)] + [COUNT] * counts
    if any('f64' in made.values() for made in types.values()):
        parts.append(FLOATS)
    if needs_math(module):
        parts.append('#include <math.h>')
    definitions = _definitions(module, structs)
    if definitions:
        parts.append('\n'.join(definitions))
    if module.externs:
        parts.append(_foreign(module.externs, module.source, watched))
    if watched:
        parts.append(_report(module.externs))
    if checked or needed & {'add', 'sub', 'mul', 'div', 'rem', 'neg', 'index', 'narrow', 'truncate', 'new', 'open_file', 'read_file', 'write_file',
                                'expect', 'expect_i64', 'expect_f64', 'expect_bool'}:
        parts += [] if watched else several
        parts.append(_named(TRAP, module.source))
    if needed & {'open_file', 'read_file', 'write_file'}:
        parts.append(_named(SYSTEM, module.source))
    if checked:
        parts.append(CALL)
    if any(size >= LARGE for size in arrays.values()):
        parts.append(APART)
    parts += [STOP_TEST if tests and name == 'stop' else text for name, text in HELPERS.items() if name in needed]
    parts += ['\n'.join(_signature(f, arrays) + ';' for f in module.functions)]
    parts += [_function(f, types[f.name], module.source, deep, arrays, structs, watched, unneeded[f.name], opens)
              for f in module.functions]
    start = '  anvil_output();\n' if prints else ''
    start += '  anvil_watch();\n' if watched else ''
    start += '  anvil_count();\n' if counts else ''
    start += '  anvil_start();\n' if checked else ''
    # The stack for the arrays of the first function, if they are large.
    room = {f.name: '  anvil_call(%d, %d, %d);\n' % (arrays[f.name], *module.source.flat(f.span.start)) if arrays[f.name] >= LARGE else ''
            for f in starts}
    if tests:
        ordered = [next(f for f in starts if f.name == name) for name in tests]
        chosen = [slot.ty for f in ordered for slot in f.slots[:f.params]]
        parts += _taken(chosen, structs) if chosen else []
        cases = ''.join(f'  case {n}:\n{room[f.name]}' + (_cases(f, structs, opens) if f.params else f'  mend_{modules.in_c(f.name)}();\n')
                        + '  break;\n' for n, f in enumerate(ordered))
        parts.append(f'int main(int count, char **words) {{\n{start}  switch (count > 1 ? atoi(words[1]) : -1) {{\n{cases}'
                     f'  default:\n  return 2;\n  }}\n  return fflush(stdout) != 0 ? 1 : {PASSED};\n}}')
        return '\n\n'.join(parts) + '\n'
    main, start = starts[0], start + room['main']
    given, arguments = 'void', ''
    if main.params:
        parts.append(ARGUMENTS)
        given = 'int count, char **words'
        arguments = f'({_c_type(main.slots[0].ty)}){{anvil_arguments(count, words), count > 1 ? count - 1 : 0}}'
    parts.append(f'int main({given}) {{\n{start}  mend_main({arguments});\n  return fflush(stdout) != 0;\n}}')
    return '\n\n'.join(parts) + '\n'


def _foreign(externs, source, watched):
    """A function around each C function. Only these use the header."""
    lines = [f'#include "{header}"' for header in dict.fromkeys(e.header for e in externs)] + [FOREIGN]
    probes, floats = [], []
    for e in externs:
        own, called = modules.in_c(e.name), modules.plain(e.name)
        # Errors of the C compiler name the line of the declaration.
        name = _escaped(source.file(e.span.start).name, plain=True) if source.file(e.span.start).start else 'Mend source'
        line = f'#line {source.position(e.span.start)[0]} "{name}"'
        # An array of any length arrives as the address of its first element.
        plain = ['&' + any_length(target(ty)) if any_length(target(ty)) else ty for ty in e.params]
        params = ', '.join('const ' * (target(ty) is not None and not lent) + _declare(ty, f'a{n}')
                           for n, (ty, lent) in enumerate(zip(plain, e.lends))) or 'void'
        args = ', '.join(f'a{n}' + '->item' * (split_array(target(ty)) is not None) for n, ty in enumerate(plain))
        checks = (f'_Static_assert(!ANVIL_OPEN({called}, {args}), "{called} is declared without its parameters. '
                  f'If it has none, the header has to say {called}(void)"); ')
        if e.result == 'bool':
            checks += (f'_Static_assert(__builtin_types_compatible_p(__typeof__(({called})({args})), _Bool), '
                       f'"{called} does not give a C bool. Declare an i64 and compare it"); ')
        call = f'{"return " if e.result else "(void)"}({called})({args});'
        if e.name in watched:
            kept, back = (f'{TYPES[e.result]} result = ', ' return result;') if e.result else ('(void)', '')
            claims = ', '.join(str(effect in e.assumes).lower() for effect in TESTED)
            call = f'anvil_calls_{own}++; anvil_enter("{called}", {claims}); {kept}({called})({args}); anvil_leave();{back}'
            lines.append(f'static int64_t anvil_calls_{own};')
        lines += [line, f'static inline {TYPES.get(e.result, "void")} anvil_c_{own}({params}) {{ {checks}{call} }}']
        if any(ty != 'bool' for ty in e.params):
            names = [GIVEN[(ty, True) if ty in TYPES else (element_of(target(ty)), False)] for ty in e.params]
            # A number for a double has no address that fits.
            args = ['&' * (ty != 'f64') + name for ty, name in zip(e.params, names)]
            given = ''.join(f'{TYPES[ty]} {name} = 0; ' for (ty, _), name in GIVEN.items() if name in names)
            plain = ', '.join('true' if ty == 'bool' else arg for ty, arg in zip(e.params, args))
            probes += [line, f'static inline void anvil_i64_{own}(void) {{ {given}(void)({called})({plain}); }}']
            if 'f64' in e.params:
                floats += [line, f'static inline void anvil_f64_{own}(void) {{ {given}(void)({called})({", ".join(args)}); }}']
    lines += [BOOLS, *probes] if probes else []
    lines += [FLOAT_BOOLS, *floats] if floats else []
    return '\n'.join(lines + ['#line 1 "generated C"', '#pragma GCC diagnostic pop'])


def _report(externs):
    """Write to standard error which claims were tested. Also runs if a C function ends the program."""
    lines = ['static void anvil_report(void) {', '  if (anvil_callee) anvil_leave();', '  fflush(stdout);']
    for e, effect in ((e, effect) for e in externs for effect in e.assumes):
        held = f'anvil_held("{modules.plain(e.name)}", "{effect}", anvil_calls_{modules.in_c(e.name)});'
        untested = f'fputs("claims: {modules.plain(e.name)}: no {effect} cannot be tested%s\\n", stderr);'
        lines.append('  ' + (held if effect == 'io' else untested % '' if effect != 'alloc' else
                             f'if (anvil_counts) {held} else {untested % " on this system"}'))
    return '\n'.join(lines + ['}'])


def _signature(f, arrays):
    params = [_declare('&' + s.ty if is_composite(s.ty) else s.ty, f's{n}') for n, s in enumerate(f.slots[:f.params])]
    result = _c_type(f.result) if f.result and not in_place(f.result) else 'void'
    if in_place(f.result):
        params.append(_declare('&' + f.result, 'result'))
    apart = 'ANVIL_APART ' if arrays[f.name] >= LARGE else ''
    return f'static {apart}{result} mend_{modules.in_c(f.name)}({", ".join(params) or "void"})'


def _function(f, types, source, deep, arrays, structs, watched, unneeded, opens):
    lines = [_signature(f, arrays) + ' {']
    zero = {'bool': ' = false', 'str': ' = {0, 0}'}
    for n, slot in enumerate(f.slots[f.params:], f.params):
        start = '' if in_place(slot.ty) else ' = {0, 0}' if any_length(slot.ty) else zero.get(slot.ty, ' = 0')
        lines.append(f'  {_declare(slot.ty, f"s{n}")}{start};')
    lines += [f'  {_declare(ty, f"r{n}")};' for n, ty in types.items()]
    for n, block in enumerate(f.blocks):
        if n:
            lines.append(f'b{n}:;')
        for item in block.instructions:
            if item.op == 'call' and item.imm in deep:
                size = arrays[f.name] + arrays[item.imm]
                lines.append('  anvil_call(%d, %d, %d);' % (size, *source.flat(item.span.start)))
            if item.op == 'foreign' and item.imm in watched:
                lines.append('  anvil_at(%d, %d);' % source.flat(item.span.start))
            code = _instruction(item, f, types, source, structs, unneeded, opens)
            if code:
                lines.append(f'  {code};')
        end = block.terminator
        if end.kind == 'jump':
            lines.append(f'  goto b{end.targets[0]};')
        elif end.kind == 'branch':
            lines.append('  if (r%d) goto b%d; else goto b%d;' % (end.args[0], *end.targets))
        else:
            lines.append('  return r%d;' % end.args if end.args else '  return;')
    return '\n'.join(lines + ['}'])


def _instruction(item, f, types, source, structs, unneeded, opens):
    args = [f'r{a}' for a in item.args]
    if item.op == 'store':
        return f's{item.imm} = {args[0]}'
    if item.op == 'write':
        return f'*{args[0]} = {args[1]}'
    if item.op == 'fill':
        length, element = split_array(target(types[item.args[0]]))
        value = '*' * is_composite(element) + args[1]
        return f'for (size_t i = 0; i < {length}; i++) {args[0]}->item[i] = {value}'
    if item.op in ('copy', 'move'):
        return f'*{args[0]} = *{args[1]}'
    if item.op == 'expect':
        at = '%d, %d' % source.flat(item.span.start)
        if item.imm is None:
            return f'if (!{args[0]}) anvil_trap("expectation failed", {at})'
        return f'if (!{args[0]}) anvil_expect_{_printed(types[item.args[1]])}({args[1]}, "{INFIX[item.imm]}", {args[2]}, {at})'
    if item.op == 'free':
        value = f's{item.imm}'
        return _free(value if any_length(f.slots[item.imm].ty) else f'(&{value})' if item.imm >= f.params else value, f.slots[item.imm].ty, structs, opens)
    if item.op == 'drop':
        return _free(args[0], target(types[item.args[0]]), structs, opens)
    if item.op == 'standard':
        return f'*{args[0]} = (anvil_stream){{{item.imm}, {OPEN[item.imm]}}}'
    if item.op == 'open_file':
        return f'*{args[0]} = anvil_open_file({args[1]}, {_literal(item.imm == 1)})'
    if item.op == 'put':
        return f'{args[0]}->mend_{structs[target(types[item.args[0]])][item.imm].name} = {args[1]}'
    if item.op == 'empty':
        field = structs[target(types[item.args[0]])][item.imm]
        places = [('.'.join(filter(None, (f'mend_{field.name}', name))), ty) for name, ty in _owned(field.ty, structs)]
        return ';\n  '.join(f'{args[0]}->{name} = ({_c_type(ty)}){{0, 0}}' for name, ty in places)
    if item.op in ('new', 'clone'):
        element, made = any_length(item.ty), f'r{item.dst}'
        size, value = (args[0], '*' * is_composite(element) + args[1]) if item.op == 'new' else (args[0] + '.size', args[0] + '.item[i]')
        line, column = source.flat(item.span.start)
        return (f'{made} = ({_c_type(item.ty)}){{anvil_new({size}, sizeof *{made}.item, {line}, {column}), {size}}}; '
                f'for (int64_t i = 0; i < {made}.size; i++) {made}.item[i] = {value}')
    if item.op == 'const':
        value = _literal(item.imm)
    elif item.op == 'address':
        value = f's{item.imm}' if item.imm < f.params or any_length(f.slots[item.imm].ty) else f'&s{item.imm}'
    elif item.op == 'index':
        array = split_array(target(types[item.args[0]]))
        items, length = (args[0] + '->item', array[0]) if array else (args[0] + '.item', args[0] + '.size')
        if item.dst in unneeded:
            value = f'&{items}[{args[1]}]'
        else:
            value = '&%s[anvil_index(%s, %s, %d, %d)]' % (items, args[1], length, *source.flat(item.span.start))
    elif item.op == 'view':
        value = f'({_c_type(item.ty)}){{{args[0]}->item, {split_array(target(types[item.args[0]]))[0]}}}'
    elif item.op == 'bytes':
        value = f'({_c_type(item.ty)}){{(uint8_t *){args[0]}.data, (int64_t){args[0]}.size}}'
    elif item.op == 'length':
        value = args[0] + '.size'
    elif item.op == 'part':
        ty = target(types[item.args[0]])
        value = '&' * (not any_length(target(item.ty))) + f'{args[0]}->' + (f'item[{item.imm}]' if split_array(ty) else 'mend_' + structs[ty][item.imm].name)
    elif item.op == 'get':
        value = f'{args[0]}->mend_{structs[target(types[item.args[0]])][item.imm].name}'
    elif item.op == 'read':
        value = '*' + args[0]
    elif item.op == 'result':
        value = 'result'
    elif item.op in ('load', 'take'):
        value = f's{item.imm}'
    elif item.op == 'call':
        value = f'mend_{modules.in_c(item.imm)}({", ".join(args)})'
    elif item.op == 'foreign':
        args = [arg + '.item' * (any_length(target(types[a])) is not None) for arg, a in zip(args, item.args)]
        value = f'anvil_c_{modules.in_c(item.imm)}({", ".join(args)})'
    elif item.op == 'round':
        value = f'(double){args[0]}'
    elif item.op == 'fsqrt':
        value = f'sqrt({args[0]})'
    elif item.op == 'fneg':
        value = f'-{args[0]}'
    elif item.op in FRACTIONS:
        value = f'{args[0]} {SYMBOLS[item.op[1:]]} {args[1]}'
    elif item.op == 'widen':
        value = args[0]
    elif item.op == 'narrow' and item.dst in unneeded:
        value = f'(uint8_t){args[0]}'
    elif item.op == 'is_open':
        value = f'{args[0]}->open != 0'
    elif item.op == 'problem':
        value = f'anvil_problem({args[0]})'
    elif item.op == 'not':
        value = f'!{args[0]}'
    elif item.op in INFIX:
        value = f'{args[0]} {INFIX[item.op]} {args[1]}'
    elif item.op == 'stop':
        value = f'anvil_stop({args[0]})'
    elif item.op == 'print':
        value = f'anvil_print_{_printed(types[item.args[0]])}({args[0]})'
    elif item.dst in unneeded:
        value = f'-{args[0]}' if item.op == 'neg' else f'{args[0]} {SYMBOLS[item.op]} {args[1]}'
    else:
        value = f'anvil_{item.op}(%s, %d, %d)' % (', '.join(args), *source.flat(item.span.start))
    return value if item.dst is None else f'r{item.dst} = {value}'
