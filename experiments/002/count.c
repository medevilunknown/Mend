// Preloaded library that counts heap allocations made between two calls.
#include <stddef.h>
static int counting;
static long count;
__attribute__((visibility("default"))) void count_start(void) { count = 0; counting = 1; }
__attribute__((visibility("default"))) long count_stop(void) { counting = 0; return count; }

#ifdef __APPLE__
#include <stdlib.h>
#define HOOK(name, params, args) \
  static void *my_##name params { count += counting; return name args; } \
  __attribute__((used, section("__DATA,__interpose"))) \
  static struct { const void *mine, *theirs; } hook_##name = { (const void *)my_##name, (const void *)name };
HOOK(malloc, (size_t n), (n))
HOOK(calloc, (size_t a, size_t b), (a, b))
HOOK(realloc, (void *p, size_t n), (p, n))
#else
void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t);
void *malloc(size_t n) { count += counting; return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { count += counting; return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { count += counting; return __libc_realloc(p, n); }
#endif
