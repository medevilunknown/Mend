#include "input.h"

#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

/* Some systems refuse to move more than 2 GB at once. */
#define MOST (1 << 30)

static void failed(void) {
  perror("summary");
  exit(1);
}

int64_t read_input(uint8_t *bytes, int64_t size) {
  ssize_t count;
  do count = read(0, bytes, (size_t)(size < MOST ? size : MOST));
  while (count < 0 && errno == EINTR);
  if (count < 0) failed();
  return count;
}

void write_output(const uint8_t *bytes, int64_t size) {
  while (size > 0) {
    ssize_t count = write(1, bytes, (size_t)(size < MOST ? size : MOST));
    if (count < 0 && errno == EINTR) continue;
    if (count < 0) failed();
    bytes += count;
    size -= count;
  }
}

void refuse(int64_t reason, int64_t line) {
  static const char *const reasons[] = {
      "more cells than the first line has",
      "text after a closing quote",
      "a quote that is never closed",
  };
  fprintf(stderr, "summary: line %" PRId64 ": %s\n", line, reasons[reason]);
  exit(1);
}
