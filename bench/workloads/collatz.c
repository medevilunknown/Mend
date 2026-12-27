#include "arith.h"
static int64_t steps(int64_t n) {
  int64_t count = 0;
  while (n != 1) {
    n = n % 2 == 0 ? n / 2 : ADD(MUL(n, 3), 1);
    count = ADD(count, 1);
  }
  return count;
}
int main(void) {
  int64_t best = 0;
  for (int64_t n = 1; n < 1000000; n = ADD(n, 1)) {
    int64_t found = steps(n);
    if (found > best) best = found;
  }
  printf("%" PRId64 "\n", best);
}
