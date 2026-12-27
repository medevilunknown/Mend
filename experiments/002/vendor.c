// Stands in for a closed dependency, compiled separately.
#include <stdlib.h>

void vendor_wind(float *x, int n) {
  float *gust = calloc((size_t)n, sizeof(float));
  if (!gust) return;
  for (int i = 0; i < n; i++) gust[i] = x[i] * 0.1f;
  for (int i = 0; i < n; i++) x[i] += gust[n - 1 - i];
  free(gust);
}

void vendor_clamp(float *x, int n) {
  for (int i = 0; i < n; i++) if (x[i] > 100) x[i] = 100;
}
