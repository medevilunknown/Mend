#include <stdint.h>

/* Read up to room bytes of standard input to bytes + from. The result is how many, and 0 at the end. */
int64_t read_input(uint8_t *bytes, int64_t from, int64_t room);

/* Write the first bytes to standard output. */
void write_output(const uint8_t *bytes, int64_t size);
