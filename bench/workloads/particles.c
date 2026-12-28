#include "arith.h"
struct particle { int64_t x, y, vx, vy; };
static void move_one(struct particle *p) {
  p->x = ADD(p->x, p->vx);
  p->y = ADD(p->y, p->vy);
  if (p->x < 0 || p->x >= 1000000) {
    p->vx = SUB(0, p->vx);
    p->x = ADD(p->x, p->vx);
  }
  if (p->y < 0 || p->y >= 1000000) {
    p->vy = SUB(0, p->vy);
    p->y = ADD(p->y, p->vy);
  }
}
static void move_all(struct particle particles[1000]) {
  for (int64_t i = 0; i < 1000; i = ADD(i, 1))
    move_one(&particles[AT(i, 1000)]);
}
int main(void) {
  struct particle particles[1000] = {{0}};
  for (int64_t i = 0; i < 1000; i = ADD(i, 1))
    particles[AT(i, 1000)] = (struct particle){MUL(i, 997), MUL(i, 499), SUB(MUL(i, 37) % 2001, 1000), SUB(MUL(i, 91) % 1501, 750)};
  for (int64_t step = 0; step < 100000; step = ADD(step, 1))
    move_all(particles);
  int64_t total = 0;
  for (int64_t i = 0; i < 1000; i = ADD(i, 1)) {
    struct particle *p = &particles[AT(i, 1000)];
    total = ADD(ADD(ADD(total, MUL(p->x, 3)), p->y), p->vx);
  }
  printf("%" PRId64 "\n", total);
}
