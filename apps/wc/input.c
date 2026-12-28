#include "input.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int64_t read_input(int64_t *bytes, int64_t room) {
  static unsigned char block[65536];
  size_t most = room < (int64_t)sizeof block ? (size_t)room : sizeof block;
  ssize_t count;
  do count = read(0, block, most);
  while (count < 0 && errno == EINTR);
  if (count < 0) {
    fflush(stdout);
    perror("wc");
    exit(1);
  }
  for (ssize_t n = 0; n < count; n++) bytes[n] = block[n];
  return count;
}
