#include "arith.h"
static bool is_prime(int64_t n) {
  if (n < 2) return false;
  for (int64_t divisor = 2; MUL(divisor, divisor) <= n; divisor = ADD(divisor, 1))
    if (n % divisor == 0) return false;
  return true;
}
int main(void) {
  int64_t count = 0;
  for (int64_t n = 0; n < 1000000; n = ADD(n, 1))
    if (is_prime(n)) count = ADD(count, 1);
  printf("%" PRId64 "\n", count);
}
