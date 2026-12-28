#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

static bool is_space(unsigned char byte) {
  return byte == 32 || (byte >= 9 && byte <= 13);
}

int main(void) {
  static unsigned char block[65536];
  int64_t lines = 0, words = 0, bytes = 0;
  bool in_word = false;
  ssize_t size;
  while ((size = read(0, block, sizeof block)) > 0) {
    for (ssize_t i = 0; i < size; i++) {
      if (block[i] == 10) lines++;
      bool space = is_space(block[i]);
      if (!space && !in_word) words++;
      in_word = !space;
    }
    bytes += size;
  }
  if (size < 0) {
    perror("wc");
    return 1;
  }
  printf("%" PRId64 "\n%" PRId64 "\n%" PRId64 "\n", lines, words, bytes);
}
