#include "bytes.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

/* Some systems refuse to move more than 2 GB at once. */
#define MOST (1 << 30)

static void failed(void) {
  perror("sort");
  exit(1);
}

int64_t read_input(uint8_t *bytes, int64_t from, int64_t room) {
  ssize_t count;
  do count = read(0, bytes + from, (size_t)(room < MOST ? room : MOST));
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
