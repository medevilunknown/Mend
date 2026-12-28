#include "arith.h"
static int64_t sieve(int64_t limit) {
  bool composite[1000000] = {false};
  int64_t count = 0;
  for (int64_t n = 2; n < limit; n = ADD(n, 1))
    if (!composite[AT(n, 1000000)]) {
      count = ADD(count, 1);
      for (int64_t multiple = MUL(n, n); multiple < limit; multiple = ADD(multiple, n))
        composite[AT(multiple, 1000000)] = true;
    }
  return count;
}
int main(void) {
  int64_t total = 0;
  for (int64_t round = 0; round < 30; round = ADD(round, 1))
    total = ADD(total, sieve(SUB(1000000, MUL(round, 1000))));
  printf("%" PRId64 "\n", total);
}
