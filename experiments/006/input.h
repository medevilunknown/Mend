#include <stdint.h>

/* Read up to room bytes of an open file. The result is how many, and 0 at the end. */
int64_t read_from(int64_t file, uint8_t *bytes, int64_t room);
