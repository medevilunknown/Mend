#include "arith.h"
static int64_t fib(int64_t n) {
  if (n < 2) return n;
  return ADD(fib(SUB(n, 1)), fib(SUB(n, 2)));
}
int main(void) { printf("%" PRId64 "\n", fib(40)); }
