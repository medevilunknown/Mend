// CHECKED stops on overflow and on an index outside an array, as Mend does.
// Otherwise both are undefined, as in ordinary C.
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef CHECKED
#define CHECK(name, builtin) \
  static inline int64_t name(int64_t a, int64_t b) { int64_t r; if (builtin(a, b, &r)) abort(); return r; }
CHECK(ADD, __builtin_add_overflow)
CHECK(SUB, __builtin_sub_overflow)
CHECK(MUL, __builtin_mul_overflow)
static inline int64_t AT(int64_t i, int64_t length) { if (i < 0 || i >= length) abort(); return i; }
#else
#define ADD(a, b) ((a) + (b))
#define SUB(a, b) ((a) - (b))
#define MUL(a, b) ((a) * (b))
#define AT(i, length) (i)
#endif
