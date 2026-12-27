// Call each update once and print the allocations it really made.
#include <stdio.h>
void count_start(void);
long count_stop(void);
void vendor_wind(float *, int);
void vendor_clamp(float *, int);
#define EACH(F) F(update_in_place) F(update_recursive) F(update_direct) F(update_smooth) \
  F(update_wind) F(update_clamp) F(update_dead_buffer)
#define DECLARE(f) void f(float *, int);
EACH(DECLARE)
void update_callback(float *, int, void (*)(float *, int));
enum { N = 1024 };
static float x[N];
static void fill(void) { for (int i = 0; i < N; i++) x[i] = (float)i; }
int main(void) {
  long n;
#define RUN(f) fill(); count_start(); f(x, N); n = count_stop(); printf(#f " %ld\n", n);
  EACH(RUN)
  // The same callback function, with two targets.
  fill(); count_start(); update_callback(x, N, vendor_clamp); n = count_stop();
  printf("update_callback:clamp %ld\n", n);
  fill(); count_start(); update_callback(x, N, vendor_wind); n = count_stop();
  printf("update_callback:wind %ld\n", n);
  return 0;
}
