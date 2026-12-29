#include "input.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int64_t read_from(int64_t file, uint8_t *bytes, int64_t room) {
  ssize_t count;
  do count = read((int)file, bytes, (size_t)room);
  while (count < 0 && errno == EINTR);
  if (count < 0) {
    fflush(stdout);
    perror("model");
    exit(1);
  }
  return count;
}
