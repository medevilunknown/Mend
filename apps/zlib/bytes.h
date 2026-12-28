#include <stdint.h>

/* zlib counts in unsigned long and changes a length of its caller. Mend has neither, so these translate the
 * lengths. The bytes go to zlib as they are. */

/* The Adler-32 checksum of size bytes, or -1. */
int64_t zlib_adler32(const uint8_t *from, int64_t size);

/* Compress or expand size bytes into to, which has space for room bytes. The result is the new size, or -1. */
int64_t zlib_compress(const uint8_t *from, int64_t size, uint8_t *to, int64_t room);
int64_t zlib_expand(const uint8_t *from, int64_t size, uint8_t *to, int64_t room);
