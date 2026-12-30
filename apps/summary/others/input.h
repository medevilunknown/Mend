#include <stdint.h>

/* Read some bytes of standard input. The result is how many fit or came, and 0 at the end. */
int64_t read_input(uint8_t *bytes, int64_t size);

/* Write the first bytes to standard output. */
void write_output(const uint8_t *bytes, int64_t size);

/* Say what is wrong with a line of the input, and stop the program with status 1. */
void refuse(int64_t reason, int64_t line);
