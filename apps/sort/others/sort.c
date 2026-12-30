/* The same steps as sort.mend. */
#include "../bytes.h"

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void *memory(void *old, int64_t count, size_t size) {
  void *made = realloc(old, (size_t)(count ? count : 1) * size);
  if (!made) {
    fputs("sort: not enough memory\n", stderr);
    exit(1);
  }
  return made;
}

static bool after(const uint8_t *bytes, const int64_t *start, int64_t a, int64_t b) {
  int64_t i = start[a], j = start[b], i_end = start[a + 1] - 1, j_end = start[b + 1] - 1;
  while (i < i_end && j < j_end) {
    if (bytes[i] != bytes[j]) return bytes[i] > bytes[j];
    i++;
    j++;
  }
  return i < i_end;
}

static int64_t smaller(int64_t a, int64_t b) { return a < b ? a : b; }

static void merge(const uint8_t *bytes, const int64_t *start, const int64_t *from, int64_t *to, int64_t lines, int64_t width) {
  for (int64_t low = 0; low < lines;) {
    int64_t middle = smaller(low + width, lines), high = smaller(middle + width, lines), a = low, b = middle;
    for (int64_t out = low; out < high; out++) {
      if (a < middle && (b == high || !after(bytes, start, from[a], from[b]))) to[out] = from[a++];
      else to[out] = from[b++];
    }
    low = high;
  }
}

int main(void) {
  int64_t room = 65536, used = 0, size, lines = 0, line = 0, to = 0;
  uint8_t *bytes = memory(NULL, room, 1);
  do {
    if (used == room) bytes = memory(bytes, room *= 2, 1);
    size = read_input(bytes, used, room - used);
    used += size;
  } while (size > 0);
  if (used && bytes[used - 1] != '\n') {
    if (used == room) bytes = memory(bytes, room *= 2, 1);
    bytes[used++] = '\n';
  }
  for (int64_t i = 0; i < used; i++) lines += bytes[i] == '\n';
  int64_t *start = memory(NULL, lines + 1, sizeof *start);
  start[0] = 0;
  for (int64_t i = 0; i < used; i++)
    if (bytes[i] == '\n') start[++line] = i + 1;
  int64_t *order = memory(NULL, lines, sizeof *order), *other = memory(NULL, lines, sizeof *other);
  for (int64_t i = 0; i < lines; i++) order[i] = i;
  for (int64_t width = 1; width < lines; width *= 2) {
    merge(bytes, start, order, other, lines, width);
    int64_t *old = order;
    order = other;
    other = old;
  }
  uint8_t *out = memory(NULL, used, 1);
  for (int64_t n = 0; n < lines; n++) {
    int64_t length = start[order[n] + 1] - start[order[n]];
    memcpy(out + to, bytes + start[order[n]], (size_t)length);
    to += length;
  }
  write_output(out, used);
  free(out);
  free(other);
  free(order);
  free(start);
  free(bytes);
  return 0;
}
