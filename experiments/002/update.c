// Position updates for a particle array. All but one of the contract functions
// look equally harmless from the outside.
#include <stdlib.h>
#include <string.h>

#ifdef CHECK_WITH_CLANG
#define NO_ALLOC __attribute__((nonallocating))
#else
#define NO_ALLOC
#endif

void vendor_wind(float *x, int n);   // allocates, but this file cannot know
void vendor_clamp(float *x, int n);  // does not allocate, also unknown here

static float *scratch(int n) {
  return malloc((size_t)n * sizeof(float));
}

static void smooth(float *x, int n) {
  float *copy = scratch(n);
  if (!copy) return;
  memcpy(copy, x, (size_t)n * sizeof(float));
  for (int i = 1; i < n; i++) x[i] = (copy[i - 1] + copy[i]) * 0.5f;
  free(copy);
}

static void step(float *x, int n) {
  for (int i = 0; i < n; i++) x[i] = x[i] * 2 + 1;
}

// Halve a range by recursion, to check that a cycle terminates.
static void split(float *x, int n) {
  if (n < 2) { step(x, n); return; }
  split(x, n / 2);
  split(x + n / 2, n - n / 2);
}

void update_in_place(float *x, int n) NO_ALLOC { step(x, n); }

void update_recursive(float *x, int n) NO_ALLOC { split(x, n); }

void update_direct(float *x, int n) NO_ALLOC {
  float *copy = malloc((size_t)n * sizeof(float));
  if (!copy) return;
  for (int i = 0; i < n; i++) copy[i] = x[i] * 2;
  for (int i = 0; i < n; i++) x[i] = copy[i] + 1;
  free(copy);
}

void update_smooth(float *x, int n) NO_ALLOC {
  step(x, n);
  smooth(x, n);
}

void update_wind(float *x, int n) NO_ALLOC {
  step(x, n);
  vendor_wind(x, n);
}

void update_clamp(float *x, int n) NO_ALLOC {
  step(x, n);
  vendor_clamp(x, n);
}

void update_callback(float *x, int n, void (*effect)(float *, int)) NO_ALLOC {
  effect(x, n);
}

// The buffer is never read, so an optimizer may remove the allocation.
void update_dead_buffer(float *x, int n) NO_ALLOC {
  float *unused = malloc((size_t)n * sizeof(float));
  free(unused);
  step(x, n);
}
