#include "input.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int64_t read_input(uint8_t *bytes, int64_t room) {
  ssize_t count;
  do count = read(0, bytes, (size_t)room);
  while (count < 0 && errno == EINTR);
  if (count < 0) {
    fflush(stdout);
    perror("wc");
    exit(1);
  }
  return count;
}
